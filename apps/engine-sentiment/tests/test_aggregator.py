from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from tradingbot_engine_sentiment.aggregator import RollingSentimentAggregator
from tradingbot_engine_sentiment.schemas import NormalizedItem, ScoredItem


def scored(symbol: str, score: float, confidence: float, ts: datetime) -> ScoredItem:
    return ScoredItem(
        item=NormalizedItem(
            id=f"{symbol}:{ts.isoformat()}",
            source="reddit",
            ts=ts,
            title="Bitcoin rally",
            url=f"https://example.com/{ts.timestamp()}",
        ),
        symbols=[symbol],
        label="bullish" if score > 0 else "bearish",
        score=score,
        confidence=confidence,
        rationale="fixture",
    )


def test_rolling_sentiment_weighted_average_and_signal() -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    aggregator = RollingSentimentAggregator(window_seconds=3600)

    aggregator.add(scored("BTCUSDT", 0.8, 0.9, now), now=now)
    snapshot = aggregator.add(scored("BTCUSDT", -0.2, 0.1, now), now=now)[0]
    signal = aggregator.to_signal(snapshot, min_items=1, score_threshold=0.05)

    assert snapshot.sentiment_score == pytest.approx(0.7)
    assert snapshot.item_count == 2
    assert signal is not None
    assert signal.side == "buy"


def test_rolling_window_drops_old_items() -> None:
    now = datetime(2026, 1, 1, 1, tzinfo=UTC)
    aggregator = RollingSentimentAggregator(window_seconds=3600)
    aggregator.add(scored("BTCUSDT", 1.0, 1.0, now - timedelta(hours=2)), now=now)

    snapshot = aggregator.snapshot("BTCUSDT", now=now)

    assert snapshot.item_count == 0
    assert snapshot.sentiment_score == 0
