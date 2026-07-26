from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import numpy as np

from tradingbot_engine_sentiment.schemas import (
    ScoredItem,
    SentimentSignal,
    SignalSide,
    SymbolSentiment,
)


@dataclass
class SymbolWindow:
    items: deque[ScoredItem] = field(default_factory=deque)


class RollingSentimentAggregator:
    def __init__(self, window_seconds: int = 3600) -> None:
        self._window = timedelta(seconds=window_seconds)
        self._windows: dict[str, SymbolWindow] = {}

    def add(self, scored: ScoredItem, now: datetime | None = None) -> list[SymbolSentiment]:
        now = now or datetime.now(tz=UTC)
        snapshots: list[SymbolSentiment] = []
        for symbol in scored.symbols:
            window = self._windows.setdefault(symbol, SymbolWindow())
            window.items.append(scored)
            self._trim(window, now)
            snapshots.append(self.snapshot(symbol, now))
        return snapshots

    def snapshot(self, symbol: str, now: datetime | None = None) -> SymbolSentiment:
        now = now or datetime.now(tz=UTC)
        window = self._windows.setdefault(symbol, SymbolWindow())
        self._trim(window, now)
        if not window.items:
            return SymbolSentiment(
                ts=now,
                symbol=symbol,
                sentiment_score=0.0,
                confidence=0.0,
                item_count=0,
                sources={},
                top_items=[],
            )
        weights = np.array([item.confidence for item in window.items], dtype=float)
        scores = np.array([item.score for item in window.items], dtype=float)
        if weights.sum() <= 0:
            score = float(scores.mean())
        else:
            score = float(np.average(scores, weights=weights))
        confidence = float(np.clip(weights.mean() * min(len(weights) / 5, 1.0), 0.0, 1.0))
        sources = Counter(item.item.source for item in window.items)
        top_items = [item.item.url for item in list(window.items)[-5:]]
        return SymbolSentiment(
            ts=now,
            symbol=symbol,
            sentiment_score=float(np.clip(score, -1.0, 1.0)),
            confidence=confidence,
            item_count=len(window.items),
            sources={str(source): count for source, count in sources.items()},
            top_items=top_items,
        )

    def to_signal(
        self,
        snapshot: SymbolSentiment,
        *,
        min_items: int = 1,
        score_threshold: float = 0.05,
    ) -> SentimentSignal | None:
        if snapshot.item_count < min_items:
            return None
        if snapshot.sentiment_score > score_threshold:
            side: SignalSide = "buy"
        elif snapshot.sentiment_score < -score_threshold:
            side = "sell"
        else:
            side = "hold"
        reason = (
            f"rolling_1h score={snapshot.sentiment_score:.3f} "
            f"confidence={snapshot.confidence:.3f} items={snapshot.item_count}"
        )
        return SentimentSignal(
            ts=snapshot.ts,
            symbol=snapshot.symbol,
            sentiment_score=snapshot.sentiment_score,
            sentiment_conf=snapshot.confidence,
            side=side,
            item_count=snapshot.item_count,
            sources=snapshot.sources,
            top_items=snapshot.top_items,
            reason=reason,
        )

    def _trim(self, window: SymbolWindow, now: datetime) -> None:
        cutoff = now - self._window
        while window.items and window.items[0].item.ts < cutoff:
            window.items.popleft()
