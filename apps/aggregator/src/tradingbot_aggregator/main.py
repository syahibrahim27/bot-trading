from __future__ import annotations

import asyncio
import signal
from typing import cast

import structlog
from prometheus_client import start_http_server
from redis.asyncio import Redis
from redis.exceptions import ResponseError

from tradingbot_aggregator.aggregator import (
    FinalSignalPublisher,
    LastFinalState,
    SignalCache,
    aggregate_signals,
    parse_strategy_signal,
    side_allowed,
    symbol_allowed,
)
from tradingbot_aggregator.config import EngineConfig
from tradingbot_aggregator.executor import OrderExecutor
from tradingbot_aggregator.kill_switch import KillSwitch
from tradingbot_aggregator.live_executor import LiveExecutor
from tradingbot_aggregator.observability import (
    ORDERS_SUBMITTED_TOTAL,
    SIGNALS_AGGREGATED_TOTAL,
    SIGNALS_REJECTED_TOTAL,
    configure_logging,
)
from tradingbot_aggregator.paper_engine import PaperEngine
from tradingbot_aggregator.repository import RuntimeRepository
from tradingbot_aggregator.risk_manager import evaluate_risk

logger = structlog.get_logger(__name__)


class AggregatorService:
    def __init__(
        self,
        config: EngineConfig,
        redis: Redis,
        repository: RuntimeRepository,
        publisher: FinalSignalPublisher,
        executor: OrderExecutor,
        kill_switch: KillSwitch,
    ) -> None:
        self._config = config
        self._redis = redis
        self._repository = repository
        self._publisher = publisher
        self._executor = executor
        self._kill_switch = kill_switch
        self._cache = SignalCache(redis, config.aggregator)
        self._last_by_symbol: dict[str, LastFinalState] = {}

    async def ensure_groups(self) -> None:
        for stream in self._config.input_streams:
            try:
                await self._redis.xgroup_create(
                    stream,
                    self._config.consumer_group,
                    id="$",
                    mkstream=True,
                )
            except ResponseError as exc:
                if "BUSYGROUP" not in str(exc):
                    raise

    async def run(self, stop_event: asyncio.Event) -> None:
        await self.ensure_groups()
        while not stop_event.is_set():
            messages = await self._redis.xreadgroup(
                groupname=self._config.consumer_group,
                consumername=self._config.consumer_name,
                streams={stream: ">" for stream in self._config.input_streams},
                count=self._config.batch_count,
                block=self._config.block_ms,
            )
            await self._handle_messages(messages)

    async def _handle_messages(self, messages: object) -> None:
        parsed = cast(list[tuple[str, list[tuple[str, dict[str, str]]]]], messages)
        for stream, entries in parsed:
            for message_id, fields in entries:
                try:
                    await self._handle_signal(stream, fields)
                except Exception as exc:
                    logger.exception("aggregator_message_failed", stream=stream, error=str(exc))
                finally:
                    await self._redis.xack(stream, self._config.consumer_group, message_id)

    async def _handle_signal(self, stream: str, fields: dict[str, str]) -> None:
        strategy_signal = parse_strategy_signal(stream, fields)
        if not symbol_allowed(strategy_signal.symbol, self._config.symbols):
            logger.info(
                "signal_symbol_ignored",
                symbol=strategy_signal.symbol,
                allowed=self._config.symbols,
            )
            return
        await self._cache.store(strategy_signal)
        latest = await self._cache.load(strategy_signal.symbol)
        state = self._last_by_symbol.setdefault(strategy_signal.symbol, LastFinalState())
        final_signal = aggregate_signals(latest, self._config.aggregator, last_state=state)
        if final_signal is None:
            return
        if not side_allowed(final_signal.side, self._config.allowed_final_sides):
            SIGNALS_REJECTED_TOTAL.labels(reason="side_not_allowed").inc()
            logger.info(
                "final_signal_side_ignored",
                symbol=final_signal.symbol,
                side=final_signal.side,
                allowed=self._config.allowed_final_sides,
            )
            return
        await self._publisher.publish(final_signal)
        SIGNALS_AGGREGATED_TOTAL.inc()
        state.signal = final_signal

        mode = "paper" if self._config.dry_run else self._config.mode
        portfolio = await self._repository.portfolio(mode)
        market = await self._repository.market_snapshot(final_signal.symbol)
        if market is None:
            logger.warning("market_snapshot_missing", symbol=final_signal.symbol)
            return
        decision = evaluate_risk(
            final_signal,
            portfolio,
            market,
            self._config.risk,
            mode=mode,
            kill_switch_active=await self._kill_switch.active(),
        )
        if decision.rejection is not None:
            SIGNALS_REJECTED_TOTAL.labels(reason=decision.rejection.reason).inc()
            if decision.rejection.reason != "already_exposed":
                await self._repository.log_risk_rejection(decision.rejection)
            return
        if decision.plan is None:
            return
        await self._repository.audit_execution_plan(decision.plan)
        result = await self._executor.execute(decision.plan, market)
        await self._repository.record_execution_result(result, decision.plan)
        ORDERS_SUBMITTED_TOTAL.labels(
            exchange=self._config.exchange,
            side=decision.plan.side,
            mode=decision.plan.mode,
        ).inc()
        state.last_open_at_by_symbol = state.last_open_at_by_symbol or {}
        state.last_open_at_by_symbol[decision.plan.symbol] = final_signal.ts
        logger.info("execution_result", result=str(result))


async def reconciliation_loop(config: EngineConfig, stop_event: asyncio.Event) -> None:
    while not stop_event.is_set():
        logger.info("reconciliation_tick", mode=config.mode, dry_run=config.dry_run)
        await asyncio.sleep(config.reconciliation_seconds)


async def position_tracker_loop(
    config: EngineConfig,
    repository: RuntimeRepository,
    stop_event: asyncio.Event,
) -> None:
    mode = "paper" if config.dry_run else config.mode
    while not stop_event.is_set():
        try:
            closed = await repository.mark_to_market_and_exit(mode, config.paper.taker_fee)
            if closed:
                logger.info("paper_positions_closed_by_exit", count=closed)
        except Exception as exc:
            logger.warning("position_tracker_failed", error=str(exc))
        await asyncio.sleep(5)


async def run() -> None:
    config = EngineConfig()
    configure_logging(config.log_level)
    start_http_server(config.metrics_port)
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:  # pragma: no cover
            signal.signal(sig, lambda *_: stop_event.set())

    redis = Redis.from_url(config.redis_url, decode_responses=True)
    repository = RuntimeRepository(config.database_url, redis, config.risk, config.exchange)
    publisher = FinalSignalPublisher.create(
        config.redis_url,
        config.database_url,
        config.final_stream,
        config.signal_maxlen,
    )
    executor = OrderExecutor(
        PaperEngine(config.paper),
        LiveExecutor(config.exchange, config.risk),
        mode=config.mode,
        dry_run=config.dry_run,
    )
    service = AggregatorService(
        config,
        redis,
        repository,
        publisher,
        executor,
        KillSwitch(redis, config.kill_switch_key),
    )
    tasks = [
        asyncio.create_task(service.run(stop_event), name="aggregator-consumer"),
        asyncio.create_task(reconciliation_loop(config, stop_event), name="reconciliation"),
        asyncio.create_task(
            position_tracker_loop(config, repository, stop_event),
            name="position-tracker",
        ),
    ]
    logger.info("aggregator_started", mode=config.mode, dry_run=config.dry_run)
    try:
        await stop_event.wait()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await publisher.close()
        await repository.close()
        await redis.aclose()
        logger.info("aggregator_stopped")


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
