from __future__ import annotations

import argparse
import asyncio
import json
import os
from datetime import datetime
from decimal import Decimal
from typing import Any

import asyncpg
from redis.asyncio import Redis


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Replay SOLUSDT candles from DB into Redis.")
    parser.add_argument("--symbol", default="SOLUSDT")
    parser.add_argument("--exchange", default="binance")
    parser.add_argument("--timeframe", default="5m")
    parser.add_argument("--limit", type=int, default=250)
    parser.add_argument("--delay-ms", type=int, default=250)
    parser.add_argument("--spread-bps", type=float, default=3.0)
    return parser.parse_args()


def database_url() -> str:
    return os.getenv(
        "DATABASE_URL",
        "postgresql://trader:trader@localhost:55432/trading_bot",
    ).replace("?schema=public", "")


def redis_url() -> str:
    return os.getenv("REDIS_URL", "redis://localhost:6380/0")


async def load_candles(args: argparse.Namespace) -> list[asyncpg.Record]:
    connection = await asyncpg.connect(database_url())
    try:
        return await connection.fetch(
            """
            SELECT exchange, symbol, timeframe, open_time, close_time,
                   open, high, low, close, volume, quote_volume, trades_count
            FROM (
                SELECT exchange, symbol, timeframe, open_time, close_time,
                       open, high, low, close, volume, quote_volume, trades_count
                FROM candles
                WHERE exchange = $1 AND symbol = $2 AND timeframe = $3
                ORDER BY open_time DESC
                LIMIT $4
            ) recent
            ORDER BY open_time ASC
            """,
            args.exchange,
            args.symbol,
            args.timeframe,
            args.limit,
        )
    finally:
        await connection.close()


def decimal_str(value: Any) -> str:
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)


def iso(value: datetime) -> str:
    return value.isoformat()


async def publish_depth(redis: Redis, args: argparse.Namespace, close: Decimal) -> None:
    spread = Decimal(str(args.spread_bps)) / Decimal("10000")
    bid = close * (Decimal("1") - spread / Decimal("2"))
    ask = close * (Decimal("1") + spread / Decimal("2"))
    await redis.xadd(
        f"md:{args.exchange}:{args.symbol}:depth",
        {
            "bids": json.dumps([[float(bid), 100.0]]),
            "asks": json.dumps([[float(ask), 100.0]]),
        },
        maxlen=1000,
        approximate=True,
    )
    await redis.set(f"cache:ta:{args.symbol}:atr14", decimal_str(close * Decimal("0.01")))


async def publish_candle(redis: Redis, args: argparse.Namespace, row: asyncpg.Record) -> None:
    await redis.xadd(
        f"md:{args.exchange}:{args.symbol}:candle:{args.timeframe}",
        {
            "open_time": iso(row["open_time"]),
            "close_time": iso(row["close_time"]),
            "open": decimal_str(row["open"]),
            "high": decimal_str(row["high"]),
            "low": decimal_str(row["low"]),
            "close": decimal_str(row["close"]),
            "volume": decimal_str(row["volume"]),
            "quote_volume": decimal_str(row["quote_volume"]),
            "trades_count": str(row["trades_count"]),
        },
        maxlen=10000,
        approximate=True,
    )


async def main() -> None:
    args = parse_args()
    rows = await load_candles(args)
    redis = Redis.from_url(redis_url(), decode_responses=True)
    try:
        for index, row in enumerate(rows, start=1):
            await publish_depth(redis, args, row["close"])
            await publish_candle(redis, args, row)
            if index % 25 == 0 or index == len(rows):
                print(f"replayed {index}/{len(rows)} {args.symbol} {args.timeframe}")
            await asyncio.sleep(args.delay_ms / 1000)
    finally:
        await redis.aclose()


if __name__ == "__main__":
    asyncio.run(main())
