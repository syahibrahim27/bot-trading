from __future__ import annotations

import asyncio
import signal

import structlog
from prometheus_client import start_http_server
from redis.asyncio import Redis

from tradingbot_engine_ta.config import EngineConfig
from tradingbot_engine_ta.consumer import CandleConsumer
from tradingbot_engine_ta.observability import configure_logging
from tradingbot_engine_ta.publisher import SignalPublisher
from tradingbot_engine_ta.repository import CandleRepository
from tradingbot_engine_ta.schemas import StrategySettings
from tradingbot_engine_ta.state import MarketKey, RollingWindowStore

logger = structlog.get_logger(__name__)


class SettingsCache:
    def __init__(self, initial: StrategySettings) -> None:
        self._settings = initial

    def get(self) -> StrategySettings:
        return self._settings

    def set(self, settings: StrategySettings) -> None:
        self._settings = settings


def merge_hot_settings(current: StrategySettings, hot: StrategySettings) -> StrategySettings:
    return current.model_copy(
        update={
            "weights": hot.weights,
            "threshold_buy": hot.threshold_buy,
            "threshold_sell": hot.threshold_sell,
            "min_confidence": hot.min_confidence,
        }
    )


async def reload_strategy_config(
    repository: CandleRepository,
    cache: SettingsCache,
    interval_seconds: float,
    stop_event: asyncio.Event,
) -> None:
    while not stop_event.is_set():
        try:
            settings = await repository.load_strategy_settings()
            if settings is not None:
                cache.set(merge_hot_settings(cache.get(), settings))
                logger.info("strategy_config_reloaded")
        except Exception as exc:
            logger.warning("strategy_config_reload_failed", error=str(exc))
        await asyncio.sleep(interval_seconds)


def build_market_keys(config: EngineConfig) -> list[MarketKey]:
    return [
        MarketKey(config.subscription.exchange, symbol.replace("/", "").upper(), timeframe)
        for symbol in config.subscription.symbols
        for timeframe in config.subscription.timeframes
    ]


async def bootstrap_state(
    repository: CandleRepository,
    store: RollingWindowStore,
    keys: list[MarketKey],
    limit: int,
) -> None:
    for key in keys:
        candles = await repository.load_recent(key.exchange, key.symbol, key.timeframe, limit)
        store.load(key, candles)
        logger.info(
            "state_bootstrapped",
            exchange=key.exchange,
            symbol=key.symbol,
            timeframe=key.timeframe,
            rows=len(candles),
        )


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

    repository = CandleRepository(config.database_url)
    publisher = SignalPublisher.create(
        config.redis_url,
        config.database_url,
        config.signal_stream,
        config.signal_maxlen,
    )
    redis = Redis.from_url(config.redis_url, decode_responses=True)
    store = RollingWindowStore(config.rolling_window)
    settings_cache = SettingsCache(config.strategy)
    keys = build_market_keys(config)
    await bootstrap_state(repository, store, keys, config.rolling_window)

    consumer = CandleConsumer(
        redis,
        config.consumer_group,
        config.consumer_name,
        store,
        settings_cache.get,
        publisher.publish,
        config.block_ms,
        config.batch_count,
    )
    tasks = [
        asyncio.create_task(consumer.run_key(key, stop_event), name=f"consumer:{key.redis_stream}")
        for key in keys
    ]
    if config.hot_reload_enabled:
        tasks.append(
            asyncio.create_task(
                reload_strategy_config(
                    repository,
                    settings_cache,
                    config.config_reload_seconds,
                    stop_event,
                )
            )
        )
    logger.info("engine_ta_started", streams=[key.redis_stream for key in keys])
    try:
        await stop_event.wait()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await publisher.close()
        await redis.aclose()
        await repository.close()
        logger.info("engine_ta_stopped")


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
