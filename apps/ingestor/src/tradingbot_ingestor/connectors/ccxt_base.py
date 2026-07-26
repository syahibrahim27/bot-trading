from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from typing import Any, cast

from tradingbot_ingestor.connectors.base import ExchangeConnector
from tradingbot_ingestor.normalizer import (
    normalize_book_ticker,
    normalize_candle,
    normalize_depth,
    normalize_trade,
)
from tradingbot_ingestor.schemas import (
    ExchangeName,
    TimeframeName,
    UnifiedBookTicker,
    UnifiedCandle,
    UnifiedDepth,
    UnifiedTrade,
)

ExchangeFactory = Callable[[dict[str, Any]], Any]


class CcxtProConnector(ExchangeConnector):
    exchange: ExchangeName

    def __init__(self, testnet: bool, exchange_factory: ExchangeFactory) -> None:
        super().__init__(testnet=testnet)
        self._exchange_factory = exchange_factory
        self._client: Any | None = None

    async def connect(self) -> None:
        await super().connect()
        self._client = self._exchange_factory({"enableRateLimit": True})
        if self.testnet and hasattr(self._client, "set_sandbox_mode"):
            self._client.set_sandbox_mode(True)

    async def close(self) -> None:
        client = self._client
        if client is not None and hasattr(client, "close"):
            await client.close()
        self._client = None
        await super().close()

    @property
    def client(self) -> Any:
        if self._client is None:
            raise RuntimeError(f"{self.exchange} connector is not connected")
        return self._client

    async def subscribe_klines(
        self,
        symbol: str,
        timeframe: TimeframeName,
    ) -> AsyncIterator[UnifiedCandle]:
        while True:
            rows = await self.client.watch_ohlcv(symbol, timeframe)
            self.mark_message(f"candle:{timeframe}")
            for row in rows[-2:]:
                yield normalize_candle(self.exchange, symbol, timeframe, row)

    async def subscribe_trades(self, symbol: str) -> AsyncIterator[UnifiedTrade]:
        while True:
            rows = await self.client.watch_trades(symbol)
            self.mark_message("trade")
            for row in rows:
                yield normalize_trade(self.exchange, symbol, row)

    async def subscribe_orderbook(
        self,
        symbol: str,
        depth_level: int,
    ) -> AsyncIterator[UnifiedDepth]:
        while True:
            row = await self.client.watch_order_book(symbol, depth_level)
            self.mark_message("depth")
            yield normalize_depth(self.exchange, symbol, row, depth_level)

    async def subscribe_book_ticker(self, symbol: str) -> AsyncIterator[UnifiedBookTicker]:
        while True:
            if hasattr(self.client, "watch_bids_asks"):
                rows = await self.client.watch_bids_asks([symbol])
                raw = rows[symbol]
            else:
                raw = await self.client.watch_ticker(symbol)
            self.mark_message("book_ticker")
            yield normalize_book_ticker(self.exchange, symbol, raw)


def load_ccxt_pro_exchange(name: str) -> ExchangeFactory:
    try:
        import ccxt.pro as ccxtpro
    except ImportError as exc:  # pragma: no cover - depends on optional runtime package
        raise RuntimeError("ccxt.pro is required for realtime websocket ingestion") from exc

    factory = getattr(ccxtpro, name, None)
    if factory is None:  # pragma: no cover - defensive for runtime package drift
        raise RuntimeError(f"ccxt.pro exchange not found: {name}")
    return cast(ExchangeFactory, factory)
