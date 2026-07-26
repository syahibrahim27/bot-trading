from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import cast

from sqlalchemy import text

from tradingbot_backtester.data_loader import create_engine
from tradingbot_backtester.schemas import Timeframe, ensure_utc, normalize_symbol

TIMEFRAME_MS: dict[str, int] = {
    "1m": 60_000,
    "5m": 5 * 60_000,
    "15m": 15 * 60_000,
    "1h": 60 * 60_000,
}


@dataclass(frozen=True)
class CandleRow:
    exchange: str
    symbol: str
    timeframe: str
    open_time: datetime
    close_time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal
    quote_volume: Decimal
    trades_count: int


def ms(value: datetime) -> int:
    return int(ensure_utc(value).timestamp() * 1000)


def dt_from_ms(value: int) -> datetime:
    return datetime.fromtimestamp(value / 1000, tz=UTC)


def fetch_binance_klines(
    *,
    symbol: str,
    timeframe: Timeframe,
    start: datetime,
    end: datetime,
    limit: int = 1000,
) -> list[CandleRow]:
    rows: list[CandleRow] = []
    cursor = ms(start)
    end_ms = ms(end)
    interval_ms = TIMEFRAME_MS[timeframe]
    normalized_symbol = normalize_symbol(symbol)

    while cursor < end_ms:
        query = urllib.parse.urlencode(
            {
                "symbol": normalized_symbol,
                "interval": timeframe,
                "startTime": cursor,
                "endTime": end_ms,
                "limit": limit,
            }
        )
        base_url = os.getenv("BINANCE_REST_BASE", "https://data-api.binance.vision")
        klines_path = os.getenv("BINANCE_KLINES_PATH", "/api/v3/klines")
        url = f"{base_url.rstrip('/')}/{klines_path.strip('/')}?{query}"
        with urllib.request.urlopen(url, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
        if not isinstance(payload, list) or len(payload) == 0:
            break
        raw_rows = cast(list[list[object]], payload)
        batch = [_binance_row_to_candle(normalized_symbol, timeframe, item) for item in raw_rows]
        rows.extend(row for row in batch if row.open_time < end)
        next_cursor = int(str(raw_rows[-1][0])) + interval_ms
        if next_cursor <= cursor:
            break
        cursor = next_cursor
    return rows


def synthetic_candles(
    *,
    symbol: str,
    timeframe: Timeframe,
    start: datetime,
    count: int,
    exchange: str = "binance",
) -> list[CandleRow]:
    interval = timedelta(milliseconds=TIMEFRAME_MS[timeframe])
    base = Decimal("60000")
    rows: list[CandleRow] = []
    for index in range(count):
        open_time = ensure_utc(start) + interval * index
        trend = Decimal(index) * Decimal("8")
        wave = Decimal((index % 12) - 6) * Decimal("18")
        open_price = base + trend + wave
        close = open_price + Decimal("35") if index % 5 != 0 else open_price - Decimal("70")
        high = max(open_price, close) + Decimal("90")
        low = min(open_price, close) - Decimal("90")
        volume = Decimal("12.5") + Decimal(index % 7)
        rows.append(
            CandleRow(
                exchange=exchange,
                symbol=normalize_symbol(symbol),
                timeframe=timeframe,
                open_time=open_time,
                close_time=open_time + interval,
                open=open_price,
                high=high,
                low=low,
                close=close,
                volume=volume,
                quote_volume=volume * close,
                trades_count=100 + index,
            )
        )
    return rows


async def insert_candles(database_url: str, rows: Iterable[CandleRow]) -> int:
    values = list(rows)
    if not values:
        return 0
    engine = create_engine(database_url)
    statement = text(
        """
        INSERT INTO candles (
            exchange, symbol, timeframe, open_time, close_time,
            open, high, low, close, volume, quote_volume, trades_count
        )
        VALUES (
            :exchange, :symbol, :timeframe, :open_time, :close_time,
            :open, :high, :low, :close, :volume, :quote_volume, :trades_count
        )
        ON CONFLICT (exchange, symbol, timeframe, open_time) DO UPDATE SET
            close_time = EXCLUDED.close_time,
            open = EXCLUDED.open,
            high = EXCLUDED.high,
            low = EXCLUDED.low,
            close = EXCLUDED.close,
            volume = EXCLUDED.volume,
            quote_volume = EXCLUDED.quote_volume,
            trades_count = EXCLUDED.trades_count
        """
    )
    try:
        async with engine.begin() as connection:
            await connection.execute(statement, [_row_params(row) for row in values])
    finally:
        await engine.dispose()
    return len(values)


def _binance_row_to_candle(symbol: str, timeframe: Timeframe, item: list[object]) -> CandleRow:
    return CandleRow(
        exchange="binance",
        symbol=symbol,
        timeframe=timeframe,
        open_time=dt_from_ms(int(str(item[0]))),
        close_time=dt_from_ms(int(str(item[6])) + 1),
        open=Decimal(str(item[1])),
        high=Decimal(str(item[2])),
        low=Decimal(str(item[3])),
        close=Decimal(str(item[4])),
        volume=Decimal(str(item[5])),
        quote_volume=Decimal(str(item[7])),
        trades_count=int(str(item[8])),
    )


def _row_params(row: CandleRow) -> dict[str, object]:
    return {
        "exchange": row.exchange,
        "symbol": row.symbol,
        "timeframe": row.timeframe,
        "open_time": row.open_time,
        "close_time": row.close_time,
        "open": row.open,
        "high": row.high,
        "low": row.low,
        "close": row.close,
        "volume": row.volume,
        "quote_volume": row.quote_volume,
        "trades_count": row.trades_count,
    }
