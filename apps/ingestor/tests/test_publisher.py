from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from tradingbot_ingestor.config import BatchConfig, StreamRetentionConfig
from tradingbot_ingestor.publisher import (
    MarketDataPublisher,
    _json_default,
    _strip_prisma_query_params,
)
from tradingbot_ingestor.schemas import UnifiedCandle, UnifiedDepth, UnifiedTrade


class FakeRedis:
    def __init__(self) -> None:
        self.entries: list[tuple[str, dict[str, str], int | None, bool]] = []
        self.closed = False

    async def xadd(
        self,
        name: str,
        fields: dict[str, str],
        maxlen: int | None = None,
        approximate: bool = True,
    ) -> str:
        self.entries.append((name, fields, maxlen, approximate))
        return "1-0"

    async def aclose(self) -> None:
        self.closed = True


class FakeWriter:
    def __init__(self) -> None:
        self.candles: list[UnifiedCandle] = []
        self.trades: list[UnifiedTrade] = []
        self.depth: list[UnifiedDepth] = []
        self.closed = False

    async def insert_candles(self, rows: list[UnifiedCandle]) -> int:
        self.candles.extend(rows)
        return len(rows)

    async def insert_trades(self, rows: list[UnifiedTrade]) -> int:
        self.trades.extend(rows)
        return len(rows)

    async def insert_depth(self, rows: list[UnifiedDepth]) -> int:
        self.depth.extend(rows)
        return len(rows)

    async def close(self) -> None:
        self.closed = True


def closed_candle(is_closed: bool = True) -> UnifiedCandle:
    open_time = datetime(2024, 1, 1, tzinfo=UTC)
    return UnifiedCandle(
        exchange="binance",
        symbol="BTCUSDT",
        timeframe="1m",
        open_time=open_time,
        close_time=open_time,
        o=Decimal("1"),
        h=Decimal("2"),
        l=Decimal("1"),
        c=Decimal("2"),
        v=Decimal("3"),
        quote_v=Decimal("6"),
        trades_count=7,
        is_closed=is_closed,
    )


async def test_closed_and_partial_candle_streams() -> None:
    redis = FakeRedis()
    writer = FakeWriter()
    publisher = MarketDataPublisher(
        redis,  # type: ignore[arg-type]
        writer,
        BatchConfig(candle_size=1),
        StreamRetentionConfig(candle_maxlen=10, live_candle_maxlen=5),
    )

    await publisher.publish_candle(closed_candle(True))
    await publisher.publish_candle(closed_candle(False))

    assert redis.entries[0][0] == "md:binance:BTCUSDT:candle:1m"
    assert redis.entries[0][2] == 10
    assert redis.entries[1][0] == "md:binance:BTCUSDT:candle:1m:live"
    assert redis.entries[1][2] == 5
    assert len(writer.candles) == 1


async def test_trade_and_depth_are_published_and_buffered() -> None:
    redis = FakeRedis()
    writer = FakeWriter()
    publisher = MarketDataPublisher(
        redis,  # type: ignore[arg-type]
        writer,
        BatchConfig(trade_size=1, depth_size=1),
        StreamRetentionConfig(tick_maxlen=50, depth_maxlen=3),
    )
    ts = datetime(2024, 1, 1, tzinfo=UTC)

    await publisher.publish_trade(
        UnifiedTrade(
            exchange="binance",
            symbol="BTCUSDT",
            ts=ts,
            price=Decimal("42000"),
            qty=Decimal("0.1"),
            side="buy",
            trade_id=1,
        )
    )
    await publisher.publish_depth(
        UnifiedDepth(
            exchange="binance",
            symbol="BTCUSDT",
            ts=ts,
            bids=[(Decimal("1"), Decimal("2"))],
            asks=[(Decimal("3"), Decimal("4"))],
            depth_level=1,
        )
    )

    streams = [entry[0] for entry in redis.entries]
    assert streams == ["md:binance:BTCUSDT:tick", "md:binance:BTCUSDT:depth"]
    assert len(writer.trades) == 1
    assert len(writer.depth) == 1


async def test_flush_close_and_helpers() -> None:
    redis = FakeRedis()
    writer = FakeWriter()
    publisher = MarketDataPublisher(
        redis,  # type: ignore[arg-type]
        writer,
        BatchConfig(candle_size=10, trade_size=10, depth_size=10, flush_interval_ms=60_000),
        StreamRetentionConfig(),
    )

    assert (
        _strip_prisma_query_params(
            "postgresql://trader:trader@localhost:5432/trading_bot?schema=public&sslmode=disable"
        )
        == "postgresql://trader:trader@localhost:5432/trading_bot?sslmode=disable"
    )
    assert _json_default(Decimal("1.23")) == "1.23"
    assert _json_default(datetime(2024, 1, 1, tzinfo=UTC)) == "2024-01-01T00:00:00+00:00"

    publisher.start()
    await publisher.publish_candle(closed_candle(True))
    assert writer.candles == []

    await publisher.flush()
    assert len(writer.candles) == 1

    await publisher.close()
    assert redis.closed is True
    assert writer.closed is True
