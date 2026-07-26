from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime
from time import monotonic
from typing import Any

import structlog

from tradingbot_ingestor.config import RateLimitConfig
from tradingbot_ingestor.normalizer import normalize_candle
from tradingbot_ingestor.observability import BACKFILL_ROWS_TOTAL
from tradingbot_ingestor.publisher import DbWriter
from tradingbot_ingestor.schemas import ExchangeName, TimeframeName, UnifiedCandle

logger = structlog.get_logger(__name__)


class TokenBucket:
    def __init__(self, rate_per_second: float, burst: int) -> None:
        self._rate = rate_per_second
        self._capacity = float(burst)
        self._tokens = float(burst)
        self._updated_at = monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            while True:
                now = monotonic()
                elapsed = now - self._updated_at
                self._tokens = min(self._capacity, self._tokens + elapsed * self._rate)
                self._updated_at = now
                if self._tokens >= 1:
                    self._tokens -= 1
                    return
                sleep_for = (1 - self._tokens) / self._rate
                await asyncio.sleep(sleep_for)


class CcxtRestClient:
    def __init__(self, exchange: ExchangeName, testnet: bool) -> None:
        try:
            import ccxt.async_support as ccxt_async
        except ImportError as exc:  # pragma: no cover - runtime dependency
            raise RuntimeError("ccxt is required for REST backfill") from exc
        factory = getattr(ccxt_async, exchange)
        self._client = factory({"enableRateLimit": True})
        if testnet and hasattr(self._client, "set_sandbox_mode"):
            self._client.set_sandbox_mode(True)

    async def fetch_ohlcv(
        self,
        symbol: str,
        timeframe: TimeframeName,
        since_ms: int,
        limit: int,
    ) -> list[list[Any]]:
        rows = await self._client.fetch_ohlcv(symbol, timeframe, since_ms, limit)
        return list(rows)

    async def close(self) -> None:
        await self._client.close()


RestClientFactory = Callable[[ExchangeName, bool], CcxtRestClient]


class BackfillService:
    def __init__(
        self,
        db_writer: DbWriter,
        rate_limit: RateLimitConfig,
        rest_client_factory: RestClientFactory = CcxtRestClient,
    ) -> None:
        self._db_writer = db_writer
        self._rate_limit = rate_limit
        self._rest_client_factory = rest_client_factory
        self._buckets = {
            "binance": TokenBucket(rate_limit.binance_per_second, rate_limit.burst),
            "bybit": TokenBucket(rate_limit.bybit_per_second, rate_limit.burst),
            "okx": TokenBucket(rate_limit.okx_per_second, rate_limit.burst),
        }

    async def backfill_range(
        self,
        exchange: ExchangeName,
        symbol: str,
        timeframe: TimeframeName,
        start: datetime,
        end: datetime,
        *,
        testnet: bool,
    ) -> int:
        client = self._rest_client_factory(exchange, testnet)
        try:
            await self._buckets[exchange].acquire()
            since_ms = int(start.timestamp() * 1000)
            rows = await client.fetch_ohlcv(symbol, timeframe, since_ms, limit=1_000)
            candles: list[UnifiedCandle] = []
            for row in rows:
                candle = normalize_candle(exchange, symbol, timeframe, row, now=end)
                if start <= candle.open_time < end:
                    candles.append(candle)
            inserted = await self._db_writer.insert_candles(candles)
            BACKFILL_ROWS_TOTAL.labels(
                exchange=exchange,
                symbol=symbol,
                timeframe=timeframe,
            ).inc(inserted)
            logger.warning(
                "backfill_complete",
                exchange=exchange,
                symbol=symbol,
                timeframe=timeframe,
                rows=inserted,
            )
            return inserted
        finally:
            await client.close()
