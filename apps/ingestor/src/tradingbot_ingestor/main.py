from __future__ import annotations

import asyncio
import signal
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime
from time import monotonic
from typing import TypeVar

import asyncpg
import structlog
from redis.asyncio import Redis
from tenacity import AsyncRetrying, RetryCallState, retry_if_exception_type, wait_random_exponential

from tradingbot_ingestor.backfill import BackfillService
from tradingbot_ingestor.config import ExchangeConfig, IngestorConfig
from tradingbot_ingestor.connectors import (
    BinanceConnector,
    BybitConnector,
    ExchangeConnector,
    OkxConnector,
)
from tradingbot_ingestor.connectors.base import StreamIdentity
from tradingbot_ingestor.gap_detector import GapDetector, TimescaleCandleStateReader
from tradingbot_ingestor.health import HealthRegistry, start_health_server
from tradingbot_ingestor.observability import (
    LAG_MS,
    MSG_RECEIVED_TOTAL,
    RECONNECT_TOTAL,
    configure_logging,
)
from tradingbot_ingestor.publisher import (
    MarketDataPublisher,
    TimescaleWriter,
    _strip_prisma_query_params,
)
from tradingbot_ingestor.schemas import (
    ExchangeName,
    TimeframeName,
    UnifiedBookTicker,
    UnifiedCandle,
    UnifiedDepth,
    UnifiedTrade,
)

logger = structlog.get_logger(__name__)
T = TypeVar("T", UnifiedCandle, UnifiedTrade, UnifiedDepth, UnifiedBookTicker)


class HeartbeatTimeoutError(RuntimeError):
    pass


ConnectorFactory = Callable[[bool], ExchangeConnector]
CONNECTORS: dict[ExchangeName, ConnectorFactory] = {
    "binance": BinanceConnector,
    "bybit": BybitConnector,
    "okx": OkxConnector,
}


def ccxt_symbol(symbol: str) -> str:
    normalized = symbol.upper()
    if "/" in normalized:
        return normalized
    for quote in ("USDT", "USDC", "BUSD", "BTC", "ETH"):
        if normalized.endswith(quote) and len(normalized) > len(quote):
            return f"{normalized[: -len(quote)]}/{quote}"
    return normalized


def lag_ms_from_event(event: object) -> float:
    ts = getattr(event, "ts", None) or getattr(event, "open_time", None)
    if isinstance(ts, datetime):
        return max(0.0, (datetime.now(tz=UTC) - ts).total_seconds() * 1000)
    return 0.0


def before_sleep(identity: StreamIdentity) -> Callable[[RetryCallState], None]:
    def _callback(state: RetryCallState) -> None:
        RECONNECT_TOTAL.labels(exchange=identity.exchange, stream=identity.stream).inc()
        logger.warning(
            "stream_reconnect",
            exchange=identity.exchange,
            symbol=identity.symbol,
            stream=identity.stream,
            timeframe=identity.timeframe,
            attempt=state.attempt_number,
            error=str(state.outcome.exception()) if state.outcome else None,
        )

    return _callback


async def consume_stream(
    identity: StreamIdentity,
    connector_factory: Callable[[], ExchangeConnector],
    iterator_factory: Callable[[ExchangeConnector], AsyncIterator[T]],
    handler: Callable[[T], Awaitable[None]],
    watchdog_seconds: float,
    stop_event: asyncio.Event,
    active_connectors: dict[str, ExchangeConnector],
) -> None:
    async for attempt in AsyncRetrying(
        wait=wait_random_exponential(multiplier=1, max=60),
        retry=retry_if_exception_type(Exception),
        before_sleep=before_sleep(identity),
    ):
        with attempt:
            if stop_event.is_set():
                return
            connector = connector_factory()
            active_connectors[identity.label] = connector
            connected_at = monotonic()
            try:
                async with connector:
                    iterator = iterator_factory(connector)
                    while not stop_event.is_set():
                        try:
                            event = await asyncio.wait_for(
                                anext(iterator),
                                timeout=watchdog_seconds,
                            )
                        except TimeoutError as exc:
                            raise HeartbeatTimeoutError(identity.label) from exc
                        MSG_RECEIVED_TOTAL.labels(
                            exchange=identity.exchange,
                            stream=identity.stream,
                        ).inc()
                        LAG_MS.labels(exchange=identity.exchange, stream=identity.stream).observe(
                            lag_ms_from_event(event)
                        )
                        await handler(event)
                        if monotonic() - connected_at > 60:
                            connected_at = monotonic()
            finally:
                active_connectors.pop(identity.label, None)


async def create_db_pool(database_url: str) -> asyncpg.Pool:
    pool = await asyncpg.create_pool(
        _strip_prisma_query_params(database_url),
        min_size=1,
        max_size=10,
    )
    if pool is None:
        raise RuntimeError("failed to create asyncpg pool")
    return pool


async def run() -> None:
    config = IngestorConfig.load()
    configure_logging(config.log_level)
    stop_event = asyncio.Event()
    active_connectors: dict[str, ExchangeConnector] = {}

    redis = Redis.from_url(str(config.redis_url), decode_responses=True)
    db_pool = await create_db_pool(config.database_url)
    writer = TimescaleWriter(db_pool)
    publisher = MarketDataPublisher(redis, writer, config.batch, config.retention)
    publisher.start()
    gap_detector = GapDetector(TimescaleCandleStateReader(db_pool))
    backfill = BackfillService(writer, config.rate_limit)

    async def db_ping() -> bool:
        try:
            async with db_pool.acquire() as connection:
                return bool(await connection.fetchval("SELECT TRUE"))
        except Exception:
            return False

    exchange_checks: dict[str, Callable[[], bool]] = {}
    for exchange in config.exchanges:
        if not exchange.enabled:
            continue

        def exchange_is_healthy(name: str = exchange.name) -> bool:
            return any(
                key.startswith(f"{name}:") and connector.healthy(120)
                for key, connector in active_connectors.items()
            )

        exchange_checks[exchange.name] = exchange_is_healthy

    health_registry = HealthRegistry(
        redis=redis,
        db_ping=db_ping,
        exchange_checks=exchange_checks,
    )
    health_runner = await start_health_server(health_registry, config.metrics_port)

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:  # pragma: no cover - Windows event loop fallback
            signal.signal(sig, lambda *_: stop_event.set())

    tasks = build_tasks(
        config,
        publisher,
        gap_detector,
        backfill,
        stop_event,
        active_connectors,
    )
    logger.info("ingestor_started", tasks=len(tasks), metrics_port=config.metrics_port)
    try:
        await stop_event.wait()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await health_runner.cleanup()
        await publisher.close()
        logger.info("ingestor_stopped")


def build_tasks(
    config: IngestorConfig,
    publisher: MarketDataPublisher,
    gap_detector: GapDetector,
    backfill: BackfillService,
    stop_event: asyncio.Event,
    active_connectors: dict[str, ExchangeConnector],
) -> list[asyncio.Task[None]]:
    tasks: list[asyncio.Task[None]] = []
    for exchange in config.exchanges:
        if not exchange.enabled:
            continue
        for symbol in exchange.subscription.symbols:
            tasks.extend(
                build_symbol_tasks(
                    config,
                    exchange,
                    symbol,
                    publisher,
                    gap_detector,
                    backfill,
                    stop_event,
                    active_connectors,
                )
            )
    return tasks


def build_symbol_tasks(
    config: IngestorConfig,
    exchange: ExchangeConfig,
    symbol: str,
    publisher: MarketDataPublisher,
    gap_detector: GapDetector,
    backfill: BackfillService,
    stop_event: asyncio.Event,
    active_connectors: dict[str, ExchangeConnector],
) -> list[asyncio.Task[None]]:
    tasks: list[asyncio.Task[None]] = []
    factory = CONNECTORS[exchange.name]
    exchange_symbol = ccxt_symbol(symbol)

    def make_connector() -> ExchangeConnector:
        return factory(exchange.testnet)

    for timeframe in exchange.subscription.timeframes:
        identity = StreamIdentity(exchange.name, symbol, "candle", timeframe)

        def subscribe_klines(
            connector: ExchangeConnector,
            selected_timeframe: TimeframeName = timeframe,
        ) -> AsyncIterator[UnifiedCandle]:
            return connector.subscribe_klines(exchange_symbol, selected_timeframe)

        async def handle_candle(
            candle: UnifiedCandle,
            *,
            exchange_config: ExchangeConfig = exchange,
        ) -> None:
            if config.backfill_enabled and candle.is_closed:
                for start, end in await gap_detector.missing_ranges(candle):
                    await backfill.backfill_range(
                        candle.exchange,
                        exchange_symbol,
                        candle.timeframe,
                        start,
                        end,
                        testnet=exchange_config.testnet,
                    )
            await publisher.publish_candle(candle)

        tasks.append(
            asyncio.create_task(
                consume_stream(
                    identity,
                    make_connector,
                    subscribe_klines,
                    handle_candle,
                    config.watchdog.candle_seconds,
                    stop_event,
                    active_connectors,
                )
            )
        )

    if exchange.subscription.trades:
        identity = StreamIdentity(exchange.name, symbol, "trade")

        def subscribe_trades(connector: ExchangeConnector) -> AsyncIterator[UnifiedTrade]:
            return connector.subscribe_trades(exchange_symbol)

        tasks.append(
            asyncio.create_task(
                consume_stream(
                    identity,
                    make_connector,
                    subscribe_trades,
                    publisher.publish_trade,
                    config.watchdog.trade_seconds,
                    stop_event,
                    active_connectors,
                )
            )
        )

    if exchange.subscription.depth:
        identity = StreamIdentity(exchange.name, symbol, "depth")
        depth_level = exchange.subscription.depth_level

        def subscribe_depth(connector: ExchangeConnector) -> AsyncIterator[UnifiedDepth]:
            return connector.subscribe_orderbook(exchange_symbol, depth_level)

        tasks.append(
            asyncio.create_task(
                consume_stream(
                    identity,
                    make_connector,
                    subscribe_depth,
                    publisher.publish_depth,
                    config.watchdog.depth_seconds,
                    stop_event,
                    active_connectors,
                )
            )
        )

    if exchange.subscription.book_ticker:
        identity = StreamIdentity(exchange.name, symbol, "book_ticker")

        def subscribe_book_ticker(
            connector: ExchangeConnector,
        ) -> AsyncIterator[UnifiedBookTicker]:
            return connector.subscribe_book_ticker(exchange_symbol)

        async def observe_book_ticker(_: UnifiedBookTicker) -> None:
            return None

        tasks.append(
            asyncio.create_task(
                consume_stream(
                    identity,
                    make_connector,
                    subscribe_book_ticker,
                    observe_book_ticker,
                    config.watchdog.book_ticker_seconds,
                    stop_event,
                    active_connectors,
                )
            )
        )

    return tasks


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
