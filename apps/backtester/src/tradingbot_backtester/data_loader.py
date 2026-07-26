from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any

import pandas as pd
from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from tradingbot_backtester.schemas import Candle, StrategySignal, Timeframe


def create_engine(database_url: str) -> AsyncEngine:
    url = database_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return create_async_engine(url, pool_pre_ping=True)


class CandleDataLoader:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def load_candles(
        self,
        *,
        exchange: str,
        symbols: Sequence[str],
        timeframe: Timeframe,
        start: datetime,
        end: datetime,
    ) -> dict[str, pd.DataFrame]:
        statement = (
            text(
                """
                SELECT exchange, symbol, timeframe, open_time AS ts, open, high, low, close,
                       volume, quote_volume
                FROM candles
                WHERE exchange = :exchange
                  AND symbol IN :symbols
                  AND timeframe = :timeframe
                  AND open_time >= :start
                  AND open_time <= :end
                ORDER BY open_time ASC
                """
            )
            .bindparams(bindparam("symbols", expanding=True))
        )
        async with self._engine.connect() as connection:
            result = await connection.execute(
                statement,
                {
                    "exchange": exchange,
                    "symbols": list(symbols),
                    "timeframe": timeframe,
                    "start": start,
                    "end": end,
                },
            )
            rows = [dict(row._mapping) for row in result]
        return frames_from_candle_rows(rows)

    async def load_signals(
        self,
        *,
        symbols: Sequence[str],
        timeframe: Timeframe,
        start: datetime,
        end: datetime,
        strategies: Sequence[str],
    ) -> dict[tuple[str, datetime], list[StrategySignal]]:
        statement = (
            text(
                """
                SELECT ts, strategy, symbol, side, score, confidence
                FROM signals
                WHERE symbol IN :symbols
                  AND timeframe = :timeframe
                  AND strategy IN :strategies
                  AND ts >= :start
                  AND ts <= :end
                ORDER BY ts ASC
                """
            )
            .bindparams(
                bindparam("symbols", expanding=True),
                bindparam("strategies", expanding=True),
            )
        )
        async with self._engine.connect() as connection:
            result = await connection.execute(
                statement,
                {
                    "symbols": list(symbols),
                    "timeframe": timeframe,
                    "strategies": list(strategies),
                    "start": start,
                    "end": end,
                },
            )
            rows = [dict(row._mapping) for row in result]
        signals: dict[tuple[str, datetime], list[StrategySignal]] = {}
        for row in rows:
            signal = StrategySignal(
                ts=row["ts"],
                strategy=row["strategy"],
                symbol=row["symbol"],
                score=float(row["score"]),
                confidence=float(row["confidence"]),
                side=row["side"],
            )
            signals.setdefault((signal.symbol, signal.ts), []).append(signal)
        return signals

    async def close(self) -> None:
        await self._engine.dispose()


def frames_from_candle_rows(rows: Sequence[dict[str, Any]]) -> dict[str, pd.DataFrame]:
    candles = [Candle.model_validate(row) for row in rows]
    grouped: dict[str, list[dict[str, object]]] = {}
    for candle in candles:
        grouped.setdefault(candle.symbol, []).append(
            {
                "ts": candle.ts,
                "exchange": candle.exchange,
                "symbol": candle.symbol,
                "timeframe": candle.timeframe,
                "open": candle.open,
                "high": candle.high,
                "low": candle.low,
                "close": candle.close,
                "volume": candle.volume,
                "quote_volume": candle.quote_volume,
            }
        )
    frames: dict[str, pd.DataFrame] = {}
    for symbol, payload in grouped.items():
        frame = pd.DataFrame(payload).sort_values("ts")
        frame = frame.set_index(pd.DatetimeIndex(frame["ts"], name="ts"))
        frames[symbol] = frame
    return frames
