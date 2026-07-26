from __future__ import annotations

import pandas as pd

from tradingbot_engine_ta.patterns import detect_candlestick_patterns, detect_ema_cross


def test_candlestick_pattern_snapshot() -> None:
    frame = pd.DataFrame(
        [
            {"open": 10, "high": 11, "low": 8, "close": 9},
            {"open": 8.8, "high": 12, "low": 8.5, "close": 11.2},
        ]
    )

    assert [pattern.model_dump() for pattern in detect_candlestick_patterns(frame)] == [
        {"name": "bullish_engulfing", "direction": "buy", "strength": 1.0}
    ]


def test_ema_cross_snapshot() -> None:
    frame = pd.DataFrame(
        [
            {"ema_20": 9, "ema_50": 10, "ema_200": 20},
            {"ema_20": 11, "ema_50": 10, "ema_200": 20},
        ]
    )

    assert [pattern.name for pattern in detect_ema_cross(frame)] == ["ema20_cross_above_ema50"]
