from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass
from time import monotonic

from tradingbot_ingestor.schemas import (
    ExchangeName,
    TimeframeName,
    UnifiedBookTicker,
    UnifiedCandle,
    UnifiedDepth,
    UnifiedTrade,
)


@dataclass(frozen=True)
class StreamIdentity:
    exchange: ExchangeName
    symbol: str
    stream: str
    timeframe: TimeframeName | None = None

    @property
    def label(self) -> str:
        if self.timeframe is None:
            return f"{self.exchange}:{self.symbol}:{self.stream}"
        return f"{self.exchange}:{self.symbol}:{self.stream}:{self.timeframe}"


class ExchangeConnector(ABC):
    exchange: ExchangeName

    def __init__(self, testnet: bool) -> None:
        self.testnet = testnet
        self.connected = False
        self.last_message_monotonic: dict[str, float] = {}

    async def __aenter__(self) -> ExchangeConnector:
        await self.connect()
        return self

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:
        await self.close()

    async def connect(self) -> None:
        self.connected = True

    @abstractmethod
    async def close(self) -> None:
        self.connected = False

    @abstractmethod
    def subscribe_klines(
        self, symbol: str, timeframe: TimeframeName
    ) -> AsyncIterator[UnifiedCandle]:
        raise NotImplementedError

    @abstractmethod
    def subscribe_trades(self, symbol: str) -> AsyncIterator[UnifiedTrade]:
        raise NotImplementedError

    @abstractmethod
    def subscribe_orderbook(self, symbol: str, depth_level: int) -> AsyncIterator[UnifiedDepth]:
        raise NotImplementedError

    @abstractmethod
    def subscribe_book_ticker(self, symbol: str) -> AsyncIterator[UnifiedBookTicker]:
        raise NotImplementedError

    def mark_message(self, stream: str) -> None:
        self.last_message_monotonic[stream] = monotonic()

    def healthy(self, stale_after_seconds: float) -> bool:
        if not self.connected:
            return False
        if not self.last_message_monotonic:
            return True
        return all(
            monotonic() - last_seen <= stale_after_seconds
            for last_seen in self.last_message_monotonic.values()
        )
