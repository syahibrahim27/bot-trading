from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime
from time import perf_counter
from typing import cast

import structlog
from redis.asyncio import Redis
from redis.exceptions import ResponseError

from tradingbot_engine_ml.inference import InferenceEngine
from tradingbot_engine_ml.observability import INFERENCE_LATENCY_MS
from tradingbot_engine_ml.schemas import CandleRow, MLPrediction
from tradingbot_engine_ml.state import MarketKey, RollingWindowStore

logger = structlog.get_logger(__name__)

PredictionHandler = Callable[[MLPrediction], Awaitable[None]]


def parse_candle_fields(fields: dict[str, str]) -> CandleRow:
    return CandleRow(
        ts=datetime.fromisoformat(fields["open_time"]),
        open=float(fields["open"]),
        high=float(fields["high"]),
        low=float(fields["low"]),
        close=float(fields["close"]),
        volume=float(fields["volume"]),
        quote_volume=float(fields.get("quote_volume", "0")),
        trades_count=int(fields.get("trades_count", "0")),
    )


class CandleConsumer:
    def __init__(
        self,
        redis: Redis,
        group: str,
        consumer_name: str,
        store: RollingWindowStore,
        inference: InferenceEngine,
        prediction_handler: PredictionHandler,
        block_ms: int,
        count: int,
    ) -> None:
        self._redis = redis
        self._group = group
        self._consumer_name = consumer_name
        self._store = store
        self._inference = inference
        self._prediction_handler = prediction_handler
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
                    "ml_consumer_key_error",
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
                try:
                    candle = parse_candle_fields(fields)
                    frame = self._store.append(key, candle)
                    prediction = self._inference.predict(
                        frame,
                        exchange=key.exchange,
                        symbol=key.symbol,
                        timeframe=key.timeframe,
                    )
                    await self._prediction_handler(prediction)
                    await self._redis.xack(key.redis_stream, self._group, message_id)
                    INFERENCE_LATENCY_MS.labels(
                        symbol=key.symbol,
                        timeframe=key.timeframe,
                    ).observe((perf_counter() - start) * 1000)
                except Exception as exc:
                    logger.exception(
                        "ml_message_failed",
                        stream=key.redis_stream,
                        message_id=message_id,
                        error=str(exc),
                    )
