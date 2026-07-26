from __future__ import annotations

import asyncio

import redis.asyncio as redis


async def main() -> None:
    client = redis.from_url("redis://localhost:6380/0", decode_responses=True)
    try:
        print("ping", await client.ping())
        streams = [
            "md:binance:XAUUSDT:candle:5m",
            "md:binance:XAUUSDT:candle:5m:live",
            "md:binance:XAUUSDT:depth",
            "md:binance:XAUUSDT:tick",
            "signal:ta",
            "signal:ml",
            "signal:final",
        ]
        for stream in streams:
            print(stream, await client.xlen(stream))
        for stream in (
            "md:binance:XAUUSDT:candle:5m:live",
            "md:binance:XAUUSDT:depth",
            "signal:ta",
        ):
            rows = await client.xrevrange(stream, count=1)
            print("latest", stream, rows)
    finally:
        await client.aclose()


if __name__ == "__main__":
    asyncio.run(main())
