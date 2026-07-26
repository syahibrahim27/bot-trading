from __future__ import annotations

import asyncio
import json
from collections.abc import Iterable
from datetime import datetime
from decimal import Decimal
from time import perf_counter
from typing import Protocol, TypeAlias, cast
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import asyncpg
from redis.asyncio import Redis
from tradingbot_db.redis_keys import candle_stream, depth_stream, tick_stream

from tradingbot_ingestor.config import BatchConfig, StreamRetentionConfig
from tradingbot_ingestor.observability import DB_INSERT_LATENCY_MS
from tradingbot_ingestor.schemas import UnifiedCandle, UnifiedDepth, UnifiedTrade

StreamValue: TypeAlias = bytes | bytearray | memoryview | str | int | float
StreamFields: TypeAlias = dict[StreamValue, StreamValue]


class DbWriter(Protocol):  # pragma: no cover
    async def insert_candles(self, rows: list[UnifiedCandle]) -> int:
        raise NotImplementedError

    async def insert_trades(self, rows: list[UnifiedTrade]) -> int:
        raise NotImplementedError

    async def insert_depth(self, rows: list[UnifiedDepth]) -> int:
        raise NotImplementedError

    async def close(self) -> None:
        raise NotImplementedError


def _strip_prisma_query_params(database_url: str) -> str:
    parts = urlsplit(database_url)
    query = urlencode(
        [(key, value) for key, value in parse_qsl(parts.query) if key not in {"schema"}]
    )
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, parts.fragment))


def _json_default(value: object) -> str:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"unsupported JSON value: {type(value)!r}")


def _decimal_string(value: Decimal) -> str:
    return format(value, "f")


class TimescaleWriter:  # pragma: no cover
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    @classmethod
    async def create(
        cls,
        database_url: str,
        min_size: int = 1,
        max_size: int = 10,
    ) -> TimescaleWriter:
        pool = await asyncpg.create_pool(
            dsn=_strip_prisma_query_params(database_url),
            min_size=min_size,
            max_size=max_size,
        )
        if pool is None:
            raise RuntimeError("failed to create asyncpg pool")
        return cls(pool)

    async def insert_candles(self, rows: list[UnifiedCandle]) -> int:
        if not rows:
            return 0
        values = [
            (
                row.exchange,
                row.symbol,
                row.timeframe,
                row.open_time,
                row.close_time,
                row.o,
                row.h,
                row.l,
                row.c,
                row.v,
                row.quote_v,
                row.trades_count,
            )
            for row in rows
        ]
        query = """
            INSERT INTO candles (
                exchange, symbol, timeframe, open_time, close_time,
                open, high, low, close, volume, quote_volume, trades_count
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)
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
        start = perf_counter()
        async with self._pool.acquire() as connection:
            async with connection.transaction():
                await connection.executemany(query, values)
        DB_INSERT_LATENCY_MS.labels(table="candles").observe((perf_counter() - start) * 1000)
        return len(rows)

    async def insert_trades(self, rows: list[UnifiedTrade]) -> int:
        if not rows:
            return 0
        values = [
            (
                row.exchange,
                row.symbol,
                row.ts,
                row.price,
                row.qty,
                row.side,
                row.trade_id,
            )
            for row in rows
        ]
        query = """
            INSERT INTO ticks (exchange, symbol, ts, price, qty, side, trade_id)
            VALUES ($1, $2, $3, $4, $5, $6, $7)
            ON CONFLICT (exchange, symbol, ts, trade_id) DO NOTHING
        """
        start = perf_counter()
        async with self._pool.acquire() as connection:
            async with connection.transaction():
                await connection.executemany(query, values)
        DB_INSERT_LATENCY_MS.labels(table="ticks").observe((perf_counter() - start) * 1000)
        return len(rows)

    async def insert_depth(self, rows: list[UnifiedDepth]) -> int:
        if not rows:
            return 0
        values = [
            (
                row.exchange,
                row.symbol,
                row.ts,
                json.dumps(row.bids, default=_json_default),
                json.dumps(row.asks, default=_json_default),
                row.depth_level,
            )
            for row in rows
        ]
        query = """
            INSERT INTO orderbook_snapshots (exchange, symbol, ts, bids, asks, depth_level)
            VALUES ($1, $2, $3, $4::jsonb, $5::jsonb, $6)
            ON CONFLICT (exchange, symbol, ts, depth_level) DO NOTHING
        """
        start = perf_counter()
        async with self._pool.acquire() as connection:
            async with connection.transaction():
                await connection.executemany(query, values)
        DB_INSERT_LATENCY_MS.labels(table="orderbook_snapshots").observe(
            (perf_counter() - start) * 1000
        )
        return len(rows)

    async def close(self) -> None:
        await self._pool.close()


class MarketDataPublisher:
    def __init__(
        self,
        redis: Redis,
        db_writer: DbWriter,
        batch: BatchConfig,
        retention: StreamRetentionConfig,
    ) -> None:
        self._redis = redis
        self._db_writer = db_writer
        self._batch = batch
        self._retention = retention
        self._candles: list[UnifiedCandle] = []
        self._trades: list[UnifiedTrade] = []
        self._depth: list[UnifiedDepth] = []
        self._lock = asyncio.Lock()
        self._flush_task: asyncio.Task[None] | None = None
        self._stopping = asyncio.Event()

    def start(self) -> None:
        self._flush_task = asyncio.create_task(self._periodic_flush())

    async def close(self) -> None:
        self._stopping.set()
        if self._flush_task is not None:
            self._flush_task.cancel()
            try:
                await self._flush_task
            except asyncio.CancelledError:
                pass
        await self.flush()
        await self._db_writer.close()
        await self._redis.aclose()

    async def publish_candle(self, candle: UnifiedCandle) -> None:
        fields = {
            "open_time": candle.open_time.isoformat(),
            "close_time": candle.close_time.isoformat(),
            "open": _decimal_string(candle.o),
            "high": _decimal_string(candle.h),
            "low": _decimal_string(candle.l),
            "close": _decimal_string(candle.c),
            "volume": _decimal_string(candle.v),
            "quote_volume": _decimal_string(candle.quote_v),
            "trades_count": str(candle.trades_count),
        }
        stream = candle_stream(candle.exchange, candle.symbol, candle.timeframe)
        if candle.is_closed:
            await self._redis.xadd(
                stream,
                cast(StreamFields, fields),
                maxlen=self._retention.candle_maxlen,
                approximate=True,
            )
            await self._add_candle(candle)
        else:
            await self._redis.xadd(
                f"{stream}:live",
                cast(StreamFields, fields),
                maxlen=self._retention.live_candle_maxlen,
                approximate=True,
            )

    async def publish_trade(self, trade: UnifiedTrade) -> None:
        await self._redis.xadd(
            tick_stream(trade.exchange, trade.symbol),
            {
                "ts": trade.ts.isoformat(),
                "price": _decimal_string(trade.price),
                "qty": _decimal_string(trade.qty),
                "side": trade.side,
                "trade_id": str(trade.trade_id),
            },
            maxlen=self._retention.tick_maxlen,
            approximate=True,
        )
        await self._add_trade(trade)

    async def publish_depth(self, depth: UnifiedDepth) -> None:
        await self._redis.xadd(
            depth_stream(depth.exchange, depth.symbol),
            {
                "ts": depth.ts.isoformat(),
                "bids": json.dumps(depth.bids, default=_json_default),
                "asks": json.dumps(depth.asks, default=_json_default),
                "depth_level": str(depth.depth_level),
            },
            maxlen=self._retention.depth_maxlen,
            approximate=True,
        )
        await self._add_depth(depth)

    async def flush(self) -> None:
        async with self._lock:
            candles, trades, depth = self._candles, self._trades, self._depth
            self._candles, self._trades, self._depth = [], [], []
        await self._flush_rows(candles, trades, depth)

    async def _add_candle(self, row: UnifiedCandle) -> None:
        async with self._lock:
            self._candles.append(row)
            should_flush = len(self._candles) >= self._batch.candle_size
        if should_flush:
            await self.flush()

    async def _add_trade(self, row: UnifiedTrade) -> None:
        async with self._lock:
            self._trades.append(row)
            should_flush = len(self._trades) >= self._batch.trade_size
        if should_flush:
            await self.flush()

    async def _add_depth(self, row: UnifiedDepth) -> None:
        async with self._lock:
            self._depth.append(row)
            should_flush = len(self._depth) >= self._batch.depth_size
        if should_flush:
            await self.flush()

    async def _periodic_flush(self) -> None:
        interval = self._batch.flush_interval_ms / 1000
        while not self._stopping.is_set():
            await asyncio.sleep(interval)
            await self.flush()

    async def _flush_rows(
        self,
        candles: Iterable[UnifiedCandle],
        trades: Iterable[UnifiedTrade],
        depth: Iterable[UnifiedDepth],
    ) -> None:
        await self._db_writer.insert_candles(list(candles))
        await self._db_writer.insert_trades(list(trades))
        await self._db_writer.insert_depth(list(depth))
