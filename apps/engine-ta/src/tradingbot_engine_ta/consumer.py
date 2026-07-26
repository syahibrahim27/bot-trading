from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime
from decimal import Decimal
from time import perf_counter
from typing import cast

import structlog
from redis.asyncio import Redis
from redis.exceptions import ResponseError

from tradingbot_engine_ta.observability import EVAL_LATENCY_MS
from tradingbot_engine_ta.schemas import Candle, ExchangeName, TimeframeName
from tradingbot_engine_ta.state import MarketKey, RollingWindowStore
from tradingbot_engine_ta.strategy import evaluate

logger = structlog.get_logger(__name__)

SignalHandler = Callable[["TASignal"], Awaitable[None]]


def parse_candle_fields(
    exchange: ExchangeName,
    symbol: str,
    timeframe: TimeframeName,
    fields: dict[str, str],
) -> Candle:
    return Candle(
        exchange=exchange,
        symbol=symbol,
        timeframe=timeframe,
        open_time=datetime.fromisoformat(fields["open_time"]),
        close_time=datetime.fromisoformat(fields["close_time"]),
        open=Decimal(fields["open"]),
        high=Decimal(fields["high"]),
        low=Decimal(fields["low"]),
        close=Decimal(fields["close"]),
        volume=Decimal(fields["volume"]),
        quote_volume=Decimal(fields.get("quote_volume", "0")),
        trades_count=int(fields.get("trades_count", "0")),
    )


class CandleConsumer:
    def __init__(
        self,
        redis: Redis,
        group: str,
        consumer_name: str,
        store: RollingWindowStore,
        settings_provider: Callable[[], StrategySettings],
        signal_handler: SignalHandler,
        block_ms: int,
        count: int,
    ) -> None:
        self._redis = redis
        self._group = group
        self._consumer_name = consumer_name
        self._store = store
        self._settings_provider = settings_provider
        self._signal_handler = signal_handler
        self._block_ms = block_ms
        self._count = count

    async def ensure_group(self, stream: str) -> None:
        try:
            await self._redis.xgroup_create(stream, self._group, id="$", mkstream=True)
        except ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    async def run_key(self, key: MarketKey, stop_event: asyncio.Event) -> None:
        await self.ensure_group(key.redis_stream)
        while not stop_event.is_set():
            try:
                messages = await self._redis.xreadgroup(
                    groupname=self._group,
                    consumername=f"{self._consumer_name}-{key.symbol}-{key.timeframe}",
                    streams={key.redis_stream: ">"},
                    count=self._count,
                    block=self._block_ms,
                )
                await self._handle_messages(key, messages)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.exception(
                    "consumer_key_error",
                    exchange=key.exchange,
                    symbol=key.symbol,
                    timeframe=key.timeframe,
                    error=str(exc),
                )
                await asyncio.sleep(1)

    async def _handle_messages(self, key: MarketKey, messages: object) -> None:
        parsed = cast(list[tuple[str, list[tuple[str, dict[str, str]]]]], messages)
        for _, entries in parsed:
            for message_id, fields in entries:
                start = perf_counter()
                candle = parse_candle_fields(key.exchange, key.symbol, key.timeframe, fields)
                frame = self._store.append(key, candle)
                signal = evaluate(
                    frame,
                    exchange=key.exchange,
                    symbol=key.symbol,
                    timeframe=key.timeframe,
                    settings=self._settings_provider(),
                )
                await self._signal_handler(signal)
                await self._redis.xack(key.redis_stream, self._group, message_id)
                EVAL_LATENCY_MS.labels(symbol=key.symbol, timeframe=key.timeframe).observe(
                    (perf_counter() - start) * 1000
                )


from tradingbot_engine_ta.schemas import StrategySettings, TASignal  # noqa: E402
