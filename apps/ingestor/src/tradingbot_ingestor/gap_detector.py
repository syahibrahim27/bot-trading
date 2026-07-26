from __future__ import annotations

from datetime import datetime
from typing import Protocol, cast

import asyncpg

from tradingbot_ingestor.normalizer import timeframe_delta
from tradingbot_ingestor.observability import GAP_DETECTED_TOTAL
from tradingbot_ingestor.schemas import ExchangeName, TimeframeName, UnifiedCandle


class CandleStateReader(Protocol):
    async def previous_candle_open_time(
        self,
        exchange: ExchangeName,
        symbol: str,
        timeframe: TimeframeName,
        before_open_time: datetime,
    ) -> datetime | None:
        raise NotImplementedError


class TimescaleCandleStateReader:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def previous_candle_open_time(
        self,
        exchange: ExchangeName,
        symbol: str,
        timeframe: TimeframeName,
        before_open_time: datetime,
    ) -> datetime | None:
        async with self._pool.acquire() as connection:
            value = await connection.fetchval(
                """
                SELECT open_time
                FROM candles
                WHERE exchange = $1
                  AND symbol = $2
                  AND timeframe = $3
                  AND open_time < $4
                ORDER BY open_time DESC
                LIMIT 1
                """,
                exchange,
                symbol,
                timeframe,
                before_open_time,
            )
        return cast(datetime | None, value)


class GapDetector:
    def __init__(self, reader: CandleStateReader) -> None:
        self._reader = reader

    async def missing_ranges(self, candle: UnifiedCandle) -> list[tuple[datetime, datetime]]:
        if not candle.is_closed:
            return []
        previous_open = await self._reader.previous_candle_open_time(
            candle.exchange,
            candle.symbol,
            candle.timeframe,
            candle.open_time,
        )
        if previous_open is None:
            return []
        expected_open = previous_open + timeframe_delta(candle.timeframe)
        if expected_open >= candle.open_time:
            return []
        GAP_DETECTED_TOTAL.labels(
            exchange=candle.exchange,
            symbol=candle.symbol,
            timeframe=candle.timeframe,
        ).inc()
        return [(expected_open, candle.open_time)]
