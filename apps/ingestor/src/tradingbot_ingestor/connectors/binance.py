from __future__ import annotations

import json
import os
import socket
import urllib.parse
import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import aiohttp

from tradingbot_ingestor.connectors.base import ExchangeConnector
from tradingbot_ingestor.schemas import (
    TimeframeName,
    UnifiedBookTicker,
    UnifiedCandle,
    UnifiedDepth,
    UnifiedTrade,
)

BINANCE_SPOT_WS_BASE = os.getenv(
    "INGESTOR_BINANCE_WS_BASE",
    "wss://data-stream.binance.vision/ws",
)
BINANCE_FUTURES_WS_BASE = os.getenv(
    "INGESTOR_BINANCE_FUTURES_WS_BASE",
    "wss://fstream.binance.com/ws",
)
BINANCE_FUTURES_REST_BASE = os.getenv(
    "INGESTOR_BINANCE_FUTURES_REST_BASE",
    "https://fapi.binance.com",
)
BINANCE_FUTURES_SYMBOLS = {
    symbol.strip().replace("/", "").replace(":", "").upper()
    for symbol in os.getenv("INGESTOR_BINANCE_FUTURES_SYMBOLS", "XAUUSDT,XAUTUSDT").split(",")
    if symbol.strip()
}


def _stream_symbol(symbol: str) -> str:
    return symbol.replace("/", "").replace(":", "").lower()


def _is_futures_symbol(symbol: str) -> bool:
    return symbol.replace("/", "").replace(":", "").upper() in BINANCE_FUTURES_SYMBOLS


def _event_time(value: object | None) -> datetime:
    if value is None:
        return datetime.now(tz=UTC)
    return datetime.fromtimestamp(int(str(value)) / 1000, tz=UTC)


def parse_kline(payload: dict[str, Any], timeframe: TimeframeName) -> UnifiedCandle:
    kline = payload["k"]
    return UnifiedCandle(
        exchange="binance",
        symbol=str(kline["s"]),
        timeframe=timeframe,
        open_time=_event_time(kline["t"]),
        close_time=_event_time(kline["T"]),
        o=Decimal(str(kline["o"])),
        h=Decimal(str(kline["h"])),
        l=Decimal(str(kline["l"])),
        c=Decimal(str(kline["c"])),
        v=Decimal(str(kline["v"])),
        quote_v=Decimal(str(kline.get("q", "0"))),
        trades_count=int(kline.get("n", 0)),
        is_closed=bool(kline.get("x", False)),
    )


def parse_rest_kline(
    row: list[Any],
    symbol: str,
    timeframe: TimeframeName,
    *,
    is_closed: bool,
) -> UnifiedCandle:
    return UnifiedCandle(
        exchange="binance",
        symbol=symbol,
        timeframe=timeframe,
        open_time=_event_time(row[0]),
        close_time=_event_time(row[6]),
        o=Decimal(str(row[1])),
        h=Decimal(str(row[2])),
        l=Decimal(str(row[3])),
        c=Decimal(str(row[4])),
        v=Decimal(str(row[5])),
        quote_v=Decimal(str(row[7])),
        trades_count=int(str(row[8])),
        is_closed=is_closed,
    )


def parse_trade(payload: dict[str, Any]) -> UnifiedTrade:
    buyer_is_maker = bool(payload.get("m", False))
    return UnifiedTrade(
        exchange="binance",
        symbol=str(payload["s"]),
        ts=_event_time(payload.get("T") or payload.get("E")),
        price=Decimal(str(payload["p"])),
        qty=Decimal(str(payload["q"])),
        side="sell" if buyer_is_maker else "buy",
        trade_id=int(payload["t"]),
    )


def parse_depth(payload: dict[str, Any], symbol: str, depth_level: int) -> UnifiedDepth:
    bids = payload.get("bids") or payload.get("b") or []
    asks = payload.get("asks") or payload.get("a") or []
    return UnifiedDepth(
        exchange="binance",
        symbol=symbol,
        ts=_event_time(payload.get("E")),
        bids=[(Decimal(str(price)), Decimal(str(qty))) for price, qty, *_ in bids],
        asks=[(Decimal(str(price)), Decimal(str(qty))) for price, qty, *_ in asks],
        depth_level=depth_level,
    )


def parse_book_ticker(payload: dict[str, Any]) -> UnifiedBookTicker:
    return UnifiedBookTicker(
        exchange="binance",
        symbol=str(payload["s"]),
        ts=_event_time(payload.get("E")),
        bid_price=Decimal(str(payload["b"])),
        bid_qty=Decimal(str(payload["B"])),
        ask_price=Decimal(str(payload["a"])),
        ask_qty=Decimal(str(payload["A"])),
    )


class BinanceConnector(ExchangeConnector):
    exchange = "binance"

    def __init__(self, testnet: bool) -> None:
        super().__init__(testnet=testnet)
        self._sessions: set[aiohttp.ClientSession] = set()
        self._websockets: set[aiohttp.ClientWebSocketResponse] = set()

    async def close(self) -> None:
        for websocket in list(self._websockets):
            await websocket.close()
        for session in list(self._sessions):
            await session.close()
        self._websockets.clear()
        self._sessions.clear()
        await super().close()

    async def _messages(
        self,
        stream: str,
        *,
        futures: bool = False,
    ) -> AsyncIterator[dict[str, Any]]:
        connector = aiohttp.TCPConnector(
            family=socket.AF_INET,
            resolver=aiohttp.ThreadedResolver(),
            ttl_dns_cache=300,
        )
        timeout = aiohttp.ClientTimeout(total=None, connect=30, sock_connect=30)
        session = aiohttp.ClientSession(connector=connector, timeout=timeout)
        self._sessions.add(session)
        base_url = BINANCE_FUTURES_WS_BASE if futures else BINANCE_SPOT_WS_BASE
        websocket = await session.ws_connect(f"{base_url}/{stream}", heartbeat=30)
        self._websockets.add(websocket)
        try:
            async for message in websocket:
                if message.type == aiohttp.WSMsgType.TEXT:
                    payload = json.loads(message.data)
                    if isinstance(payload, dict):
                        yield payload
                elif message.type in {
                    aiohttp.WSMsgType.CLOSED,
                    aiohttp.WSMsgType.CLOSE,
                    aiohttp.WSMsgType.CLOSING,
                    aiohttp.WSMsgType.ERROR,
                }:
                    break
        finally:
            self._websockets.discard(websocket)
            self._sessions.discard(session)
            await websocket.close()
            await session.close()

    async def _poll_futures_klines(
        self,
        symbol: str,
        timeframe: TimeframeName,
    ) -> AsyncIterator[UnifiedCandle]:
        normalized_symbol = symbol.replace("/", "").replace(":", "").upper()
        connector = aiohttp.TCPConnector(
            family=socket.AF_INET,
            resolver=aiohttp.ThreadedResolver(),
            ttl_dns_cache=300,
        )
        timeout = aiohttp.ClientTimeout(total=20, connect=10, sock_connect=10)
        session = aiohttp.ClientSession(connector=connector, timeout=timeout)
        self._sessions.add(session)
        last_closed_open_ms = 0
        try:
            while True:
                query = urllib.parse.urlencode(
                    {"symbol": normalized_symbol, "interval": timeframe, "limit": 2}
                )
                url = f"{BINANCE_FUTURES_REST_BASE.rstrip('/')}/fapi/v1/klines?{query}"
                async with session.get(url) as response:
                    response.raise_for_status()
                    payload = await response.json()
                now_ms = int(datetime.now(tz=UTC).timestamp() * 1000)
                if isinstance(payload, list):
                    for row in payload:
                        if not isinstance(row, list) or len(row) < 9:
                            continue
                        open_ms = int(str(row[0]))
                        close_ms = int(str(row[6]))
                        is_closed = close_ms <= now_ms
                        if is_closed:
                            if open_ms <= last_closed_open_ms:
                                continue
                            last_closed_open_ms = open_ms
                        yield parse_rest_kline(
                            row,
                            normalized_symbol,
                            timeframe,
                            is_closed=is_closed,
                        )
                await asyncio.sleep(5)
        finally:
            self._sessions.discard(session)
            await session.close()

    async def subscribe_klines(
        self,
        symbol: str,
        timeframe: TimeframeName,
    ) -> AsyncIterator[UnifiedCandle]:
        if _is_futures_symbol(symbol):
            async for candle in self._poll_futures_klines(symbol, timeframe):
                self.mark_message(f"candle:{timeframe}")
                yield candle
            return
        stream = f"{_stream_symbol(symbol)}@kline_{timeframe}"
        async for payload in self._messages(stream, futures=_is_futures_symbol(symbol)):
            self.mark_message(f"candle:{timeframe}")
            yield parse_kline(payload, timeframe)

    async def subscribe_trades(self, symbol: str) -> AsyncIterator[UnifiedTrade]:
        stream = f"{_stream_symbol(symbol)}@trade"
        async for payload in self._messages(stream, futures=_is_futures_symbol(symbol)):
            self.mark_message("trade")
            yield parse_trade(payload)

    async def subscribe_orderbook(
        self,
        symbol: str,
        depth_level: int,
    ) -> AsyncIterator[UnifiedDepth]:
        depth = min(max(depth_level, 5), 20)
        stream = f"{_stream_symbol(symbol)}@depth{depth}@1000ms"
        async for payload in self._messages(stream, futures=_is_futures_symbol(symbol)):
            self.mark_message("depth")
            yield parse_depth(payload, symbol, depth)

    async def subscribe_book_ticker(self, symbol: str) -> AsyncIterator[UnifiedBookTicker]:
        stream = f"{_stream_symbol(symbol)}@bookTicker"
        async for payload in self._messages(stream, futures=_is_futures_symbol(symbol)):
            self.mark_message("book_ticker")
            yield parse_book_ticker(payload)
