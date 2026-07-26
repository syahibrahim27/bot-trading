from __future__ import annotations

import asyncio
import json

import aiohttp


async def check(stream: str) -> None:
    url = f"wss://fstream.binance.com/ws/{stream}"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.ws_connect(url, heartbeat=10) as websocket:
                message = await asyncio.wait_for(websocket.receive(), timeout=15)
                if message.type != aiohttp.WSMsgType.TEXT:
                    print(stream, "non_text", message.type)
                    return
                data = json.loads(message.data)
                print(stream, data.get("e"), data.get("s") or data.get("k", {}).get("s"), list(data)[:8])
    except Exception as exc:
        print(stream, type(exc).__name__, str(exc))


async def main() -> None:
    for stream in [
        "xauusdt@trade",
        "xauusdt@kline_5m",
        "xauusdt@depth20@1000ms",
        "xauusdt@depth20@500ms",
        "xauusdt@bookTicker",
    ]:
        await check(stream)


if __name__ == "__main__":
    asyncio.run(main())
