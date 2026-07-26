from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import datetime
from decimal import Decimal
from typing import Any, cast
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import pandas as pd
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from tradingbot_engine_ml.schemas import CandleRow, ExchangeName, TimeframeName


def strip_prisma_query_params(database_url: str) -> str:
    parts = urlsplit(database_url)
    query = urlencode(
        [(key, value) for key, value in parse_qsl(parts.query) if key not in {"schema"}]
    )
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, parts.fragment))


def async_sqlalchemy_url(database_url: str) -> str:
    stripped = strip_prisma_query_params(database_url)
    if stripped.startswith("postgresql://"):
        return stripped.replace("postgresql://", "postgresql+asyncpg://", 1)
    return stripped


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
    ) -> list[CandleRow]:
        async with self._session_factory() as session:
            result = await session.execute(
                text(
                    """
                    SELECT open_time, open, high, low, close, volume, quote_volume, trades_count
                    FROM candles
                    WHERE exchange = :exchange AND symbol = :symbol AND timeframe = :timeframe
                    ORDER BY open_time DESC
                    LIMIT :limit
                    """
                ),
                {"exchange": exchange, "symbol": symbol, "timeframe": timeframe, "limit": limit},
            )
        rows = list(reversed(result.mappings().all()))
        return [_row_to_candle(row) for row in rows]

    async def load_range(
        self,
        exchange: ExchangeName,
        symbol: str,
        timeframe: TimeframeName,
        start: datetime,
        end: datetime,
    ) -> list[CandleRow]:
        async with self._session_factory() as session:
            result = await session.execute(
                text(
                    """
                    SELECT open_time, open, high, low, close, volume, quote_volume, trades_count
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
        return [_row_to_candle(row) for row in result.mappings().all()]

    async def load_ml_strategy_config(self) -> dict[str, Any] | None:
        async with self._session_factory() as session:
            result = await session.execute(
                text(
                    """
                    SELECT weights, threshold_buy, threshold_sell, risk_params
                    FROM strategy_config
                    WHERE name IN ('ml', 'default') AND enabled = true
                    ORDER BY CASE WHEN name = 'ml' THEN 0 ELSE 1 END
                    LIMIT 1
                    """
                )
            )
        row = result.mappings().first()
        if row is None:
            return None
        return {
            "weights": _json_value(row["weights"]),
            "threshold_buy": float(row["threshold_buy"]),
            "threshold_sell": float(row["threshold_sell"]),
            "risk_params": _json_value(row["risk_params"]),
        }

    async def close(self) -> None:
        await self._engine.dispose()


def _json_value(value: object) -> Any:
    if isinstance(value, str):
        return json.loads(value)
    return value


def _row_to_candle(row: Any) -> CandleRow:
    return CandleRow(
        ts=cast(datetime, row["open_time"]),
        open=float(cast(Decimal, row["open"])),
        high=float(cast(Decimal, row["high"])),
        low=float(cast(Decimal, row["low"])),
        close=float(cast(Decimal, row["close"])),
        volume=float(cast(Decimal, row["volume"])),
        quote_volume=float(cast(Decimal, row["quote_volume"])),
        trades_count=int(row["trades_count"]),
    )


def candles_to_frame(candles: Iterable[CandleRow]) -> pd.DataFrame:
    rows = {
        pd.Timestamp(candle.ts): {
            "open": candle.open,
            "high": candle.high,
            "low": candle.low,
            "close": candle.close,
            "volume": candle.volume,
            "quote_volume": candle.quote_volume,
            "trades_count": float(candle.trades_count),
        }
        for candle in candles
    }
    return pd.DataFrame.from_dict(rows, orient="index").sort_index()
