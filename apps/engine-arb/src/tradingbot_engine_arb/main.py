from __future__ import annotations

import asyncio
import signal
from time import perf_counter
from typing import cast

import structlog
from prometheus_client import start_http_server
from redis.asyncio import Redis
from redis.exceptions import ResponseError

from tradingbot_engine_arb.config import EngineArbConfig
from tradingbot_engine_arb.cooldown import CooldownGate
from tradingbot_engine_arb.cross_exchange import detect_cross_exchange
from tradingbot_engine_arb.fees import CcxtFeeLoader, FeeCache
from tradingbot_engine_arb.market_maker import MarketMakerState, generate_mm_quote
from tradingbot_engine_arb.observability import (
    ARB_OPPORTUNITIES_TOTAL,
    EVAL_LATENCY_MS,
    MAX_SPREAD_SEEN,
    configure_logging,
)
from tradingbot_engine_arb.orderbook_state import (
    MarketKey,
    OrderBookState,
    parse_depth_fields,
)
from tradingbot_engine_arb.publisher import ArbSignalPublisher
from tradingbot_engine_arb.repository import PositionRepository
from tradingbot_engine_arb.schemas import ArbSignal, ExchangeName
from tradingbot_engine_arb.signals import cross_to_signal, mm_quote_to_signal, triangular_to_signal
from tradingbot_engine_arb.triangular import detect_triangular

logger = structlog.get_logger(__name__)


class ArbEngine:
    def __init__(
        self,
        config: EngineArbConfig,
        state: OrderBookState,
        fees: FeeCache,
        positions: PositionRepository,
        cooldown: CooldownGate,
    ) -> None:
        self._config = config
        self._state = state
        self._fees = fees
        self._positions = positions
        self._cooldown = cooldown
        self._mm_state = MarketMakerState()

    async def evaluate(self, exchange: ExchangeName, symbol: str) -> list[ArbSignal]:
        signals: list[ArbSignal] = []
        threshold = self._config.thresholds.cross_threshold(symbol)
        cross = detect_cross_exchange(
            self._state.by_symbol(symbol),
            self._fees.mapping(),
            threshold_pct=threshold,
            min_notional_quote=self._config.thresholds.min_notional_quote,
        )
        for opportunity in cross:
            ARB_OPPORTUNITIES_TOTAL.labels(kind=opportunity.kind).inc()
            MAX_SPREAD_SEEN.labels(symbol=opportunity.symbol).set(opportunity.net_spread_pct)
            signal = cross_to_signal(opportunity)
            if self._cooldown.allow(signal.kind, signal.symbol):
                signals.append(signal)

        if exchange == self._config.monitor.triangular_exchange:
            triangular = detect_triangular(
                self._state.by_exchange(exchange),
                self._fees.mapping(),
                exchange=exchange,
                threshold_pct=self._config.thresholds.triangular_return_pct,
            )
            for triangular_opportunity in triangular[:1]:
                ARB_OPPORTUNITIES_TOTAL.labels(kind=triangular_opportunity.kind).inc()
                signal = triangular_to_signal(triangular_opportunity)
                if self._cooldown.allow(signal.kind, signal.symbol):
                    signals.append(signal)

        if self._should_quote_mm(exchange, symbol):
            book = self._state.get(exchange, symbol)
            if book is not None:
                inventory = await self._positions.live_inventory(exchange, symbol)
                quote = generate_mm_quote(
                    book,
                    self._config.market_maker,
                    inventory_qty=inventory,
                    state=self._mm_state,
                )
                if quote is not None:
                    signal = mm_quote_to_signal(quote)
                    if self._cooldown.allow(signal.kind, signal.symbol):
                        signals.append(signal)
        return signals

    def _should_quote_mm(self, exchange: ExchangeName, symbol: str) -> bool:
        mm = self._config.market_maker
        return mm.enabled and exchange == mm.exchange and symbol == mm.symbol.upper()


class DepthConsumer:
    def __init__(
        self,
        redis: Redis,
        config: EngineArbConfig,
        state: OrderBookState,
        engine: ArbEngine,
        publisher: ArbSignalPublisher,
    ) -> None:
        self._redis = redis
        self._config = config
        self._state = state
        self._engine = engine
        self._publisher = publisher

    async def ensure_group(self, stream: str) -> None:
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

    async def run_key(self, key: MarketKey, stop_event: asyncio.Event) -> None:
        await self.ensure_group(key.depth_stream)
        consumer_name = f"{self._config.consumer_name}-{key.exchange}-{key.symbol}"
        while not stop_event.is_set():
            try:
                messages = await self._redis.xreadgroup(
                    groupname=self._config.consumer_group,
                    consumername=consumer_name,
                    streams={key.depth_stream: ">"},
                    count=self._config.batch_count,
                    block=self._config.block_ms,
                )
                await self._handle_messages(key, messages)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.exception(
                    "arb_consumer_key_error",
                    exchange=key.exchange,
                    symbol=key.symbol,
                    error=str(exc),
                )
                await asyncio.sleep(1)

    async def _handle_messages(self, key: MarketKey, messages: object) -> None:
        parsed = cast(list[tuple[str, list[tuple[str, dict[str, str]]]]], messages)
        for _, entries in parsed:
            for message_id, fields in entries:
                start = perf_counter()
                snapshot = parse_depth_fields(key.exchange, key.symbol, fields)
                top = self._state.update_snapshot(snapshot)
                if top is not None and not await self._kill_switch_active():
                    signals = await self._engine.evaluate(key.exchange, key.symbol)
                    for arb_signal in signals:
                        await self._publisher.publish(arb_signal)
                        logger.info(
                            "arb_signal_emitted",
                            kind=arb_signal.kind,
                            symbol=arb_signal.symbol,
                            score=arb_signal.score,
                        )
                await self._redis.xack(key.depth_stream, self._config.consumer_group, message_id)
                EVAL_LATENCY_MS.labels(symbol=key.symbol).observe((perf_counter() - start) * 1000)

    async def _kill_switch_active(self) -> bool:
        value = await self._redis.get(self._config.kill_switch_key)
        return str(value).lower() in {"1", "true", "yes", "active"}


def build_market_keys(config: EngineArbConfig) -> list[MarketKey]:
    symbols = {symbol.replace("/", "").upper() for symbol in config.monitor.symbols}
    symbols.update(symbol.replace("/", "").upper() for symbol in config.monitor.triangular_symbols)
    if config.market_maker.enabled:
        symbols.add(config.market_maker.symbol.replace("/", "").upper())
    return [
        MarketKey(exchange=exchange, symbol=symbol)
        for exchange in config.monitor.exchanges
        for symbol in sorted(symbols)
    ]


async def preload_fees(config: EngineArbConfig, redis: Redis) -> FeeCache:
    loader = CcxtFeeLoader(redis, config.fee_cache_ttl_seconds)
    cache = FeeCache()
    symbols = sorted(
        {
            *(symbol.replace("/", "").upper() for symbol in config.monitor.symbols),
            *(symbol.replace("/", "").upper() for symbol in config.monitor.triangular_symbols),
            config.market_maker.symbol.replace("/", "").upper(),
        }
    )
    for exchange in config.monitor.exchanges:
        for fee in await loader.load_exchange(exchange, symbols):
            cache.set(fee)
    return cache


async def run() -> None:
    config = EngineArbConfig()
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
    publisher = ArbSignalPublisher.create(
        config.redis_url,
        config.database_url,
        config.signal_stream,
        config.signal_maxlen,
        config.signal_timeframe,
    )
    positions = PositionRepository(config.database_url)
    state = OrderBookState()
    fees = await preload_fees(config, redis)
    cooldown = CooldownGate(config.thresholds.cooldown_seconds)
    arb_engine = ArbEngine(config, state, fees, positions, cooldown)
    consumer = DepthConsumer(redis, config, state, arb_engine, publisher)
    keys = build_market_keys(config)
    tasks = [asyncio.create_task(consumer.run_key(key, stop_event)) for key in keys]
    logger.info("engine_arb_started", streams=[key.depth_stream for key in keys])
    try:
        await stop_event.wait()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await publisher.close()
        await redis.aclose()
        await positions.close()
        logger.info("engine_arb_stopped")


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
