from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from tradingbot_ingestor.gap_detector import GapDetector
from tradingbot_ingestor.schemas import ExchangeName, TimeframeName, UnifiedCandle


class FakeReader:
    def __init__(self, previous: datetime | None) -> None:
        self.previous = previous

    async def previous_candle_open_time(
        self,
        exchange: ExchangeName,
        symbol: str,
        timeframe: TimeframeName,
        before_open_time: datetime,
    ) -> datetime | None:
        return self.previous


def candle(open_time: datetime, closed: bool = True) -> UnifiedCandle:
    return UnifiedCandle(
        exchange="binance",
        symbol="BTCUSDT",
        timeframe="1m",
        open_time=open_time,
        close_time=open_time,
        o=Decimal("1"),
        h=Decimal("1"),
        l=Decimal("1"),
        c=Decimal("1"),
        v=Decimal("1"),
        is_closed=closed,
    )


async def test_gap_detector_returns_missing_range() -> None:
    detector = GapDetector(FakeReader(datetime(2024, 1, 1, 0, 0, tzinfo=UTC)))
    result = await detector.missing_ranges(candle(datetime(2024, 1, 1, 0, 3, tzinfo=UTC)))

    assert result == [
        (
            datetime(2024, 1, 1, 0, 1, tzinfo=UTC),
            datetime(2024, 1, 1, 0, 3, tzinfo=UTC),
        )
    ]


async def test_gap_detector_ignores_contiguous_or_partial() -> None:
    detector = GapDetector(FakeReader(datetime(2024, 1, 1, 0, 0, tzinfo=UTC)))

    assert await detector.missing_ranges(candle(datetime(2024, 1, 1, 0, 1, tzinfo=UTC))) == []
    assert await detector.missing_ranges(
        candle(datetime(2024, 1, 1, 0, 3, tzinfo=UTC), closed=False)
    ) == []
