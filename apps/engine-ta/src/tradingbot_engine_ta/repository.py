from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import datetime
from decimal import Decimal
from typing import cast

import pandas as pd
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from tradingbot_engine_ta.publisher import async_sqlalchemy_url
from tradingbot_engine_ta.schemas import Candle, ExchangeName, StrategySettings, TimeframeName


class CandleRepository:
    def __init__(self, database_url: str) -> None:
        self._engine: AsyncEngine = create_async_engine(
            async_sqlalchemy_url(database_url),
            pool_pre_ping=True,
        )
        self._session_factory = async_sessionmaker(self._engine, expire_on_commit=False)

    async def load_recent(
        self,
        exchange: ExchangeName,
        symbol: str,
        timeframe: TimeframeName,
        limit: int,
    ) -> list[Candle]:
        async with self._session_factory() as session:
            result = await session.execute(
                text(
                    """
                    SELECT exchange, symbol, timeframe, open_time, close_time,
                           open, high, low, close, volume, quote_volume, trades_count
                    FROM candles
                    WHERE exchange = :exchange AND symbol = :symbol AND timeframe = :timeframe
                    ORDER BY open_time DESC
                    LIMIT :limit
                    """
                ),
                {"exchange": exchange, "symbol": symbol, "timeframe": timeframe, "limit": limit},
            )
        rows = list(reversed(result.mappings().all()))
        return [
            Candle(
                exchange=cast(ExchangeName, row["exchange"]),
                symbol=str(row["symbol"]),
                timeframe=cast(TimeframeName, row["timeframe"]),
                open_time=cast(datetime, row["open_time"]),
                close_time=cast(datetime, row["close_time"]),
                open=cast(Decimal, row["open"]),
                high=cast(Decimal, row["high"]),
                low=cast(Decimal, row["low"]),
                close=cast(Decimal, row["close"]),
                volume=cast(Decimal, row["volume"]),
                quote_volume=cast(Decimal, row["quote_volume"]),
                trades_count=int(row["trades_count"]),
            )
            for row in rows
        ]

    async def load_range(
        self,
        exchange: ExchangeName,
        symbol: str,
        timeframe: TimeframeName,
        start: datetime,
        end: datetime,
    ) -> list[Candle]:
        async with self._session_factory() as session:
            result = await session.execute(
                text(
                    """
                    SELECT exchange, symbol, timeframe, open_time, close_time,
                           open, high, low, close, volume, quote_volume, trades_count
                    FROM candles
                    WHERE exchange = :exchange AND symbol = :symbol AND timeframe = :timeframe
                      AND open_time >= :start AND open_time < :end
                    ORDER BY open_time ASC
                    """
                ),
                {
                    "exchange": exchange,
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "start": start,
                    "end": end,
                },
            )
        return [
            Candle(
                exchange=cast(ExchangeName, row["exchange"]),
                symbol=str(row["symbol"]),
                timeframe=cast(TimeframeName, row["timeframe"]),
                open_time=cast(datetime, row["open_time"]),
                close_time=cast(datetime, row["close_time"]),
                open=cast(Decimal, row["open"]),
                high=cast(Decimal, row["high"]),
                low=cast(Decimal, row["low"]),
                close=cast(Decimal, row["close"]),
                volume=cast(Decimal, row["volume"]),
                quote_volume=cast(Decimal, row["quote_volume"]),
                trades_count=int(row["trades_count"]),
            )
            for row in result.mappings().all()
        ]

    async def load_strategy_settings(self) -> StrategySettings | None:
        async with self._session_factory() as session:
            result = await session.execute(
                text(
                    """
                    SELECT weights, threshold_buy, threshold_sell
                    FROM strategy_config
                    WHERE name = 'default' AND enabled = true
                    LIMIT 1
                    """
                )
            )
        row = result.mappings().first()
        if row is None:
            return None
        raw_weights = row["weights"]
        weights = raw_weights if isinstance(raw_weights, dict) else json.loads(str(raw_weights))
        return StrategySettings.model_validate(
            {
                "weights": weights,
                "threshold_buy": float(row["threshold_buy"]),
                "threshold_sell": float(row["threshold_sell"]),
            }
        )

    async def close(self) -> None:
        await self._engine.dispose()


def candles_to_frame(candles: Iterable[Candle]) -> pd.DataFrame:
    rows = {
        pd.Timestamp(candle.open_time): {
            "open": float(candle.open),
            "high": float(candle.high),
            "low": float(candle.low),
            "close": float(candle.close),
            "volume": float(candle.volume),
            "quote_volume": float(candle.quote_volume),
            "trades_count": float(candle.trades_count),
        }
        for candle in candles
    }
    return pd.DataFrame.from_dict(rows, orient="index").sort_index()
