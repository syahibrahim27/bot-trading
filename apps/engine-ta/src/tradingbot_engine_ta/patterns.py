from __future__ import annotations

import pandas as pd

from tradingbot_engine_ta.schemas import PatternResult


def _body(row: pd.Series) -> float:
    return abs(float(row["close"]) - float(row["open"]))


def _range(row: pd.Series) -> float:
    return max(float(row["high"]) - float(row["low"]), 1e-12)


def _direction(row: pd.Series) -> int:
    return 1 if float(row["close"]) > float(row["open"]) else -1


def _local_extrema(series: pd.Series, lookback: int, mode: str) -> list[int]:
    values = series.tail(lookback).reset_index(drop=True)
    extrema: list[int] = []
    for idx in range(1, len(values) - 1):
        current = float(values.iloc[idx])
        is_local_min = (
            mode == "min"
            and current < float(values.iloc[idx - 1])
            and current < float(values.iloc[idx + 1])
        )
        is_local_max = (
            mode == "max"
            and current > float(values.iloc[idx - 1])
            and current > float(values.iloc[idx + 1])
        )
        if is_local_min:
            extrema.append(idx)
        if is_local_max:
            extrema.append(idx)
    return extrema


def detect_candlestick_patterns(df: pd.DataFrame) -> list[PatternResult]:
    if len(df) < 2:
        return []
    previous = df.iloc[-2]
    current = df.iloc[-1]
    patterns: list[PatternResult] = []
    body = _body(current)
    candle_range = _range(current)
    upper_wick = float(current["high"]) - max(float(current["open"]), float(current["close"]))
    lower_wick = min(float(current["open"]), float(current["close"])) - float(current["low"])

    if body / candle_range <= 0.1:
        patterns.append(PatternResult(name="doji", direction="hold", strength=0.4))
    if lower_wick >= body * 2 and upper_wick <= body and _direction(current) > 0:
        patterns.append(PatternResult(name="hammer", direction="buy", strength=0.8))
    if upper_wick >= body * 2 and lower_wick <= body and _direction(current) < 0:
        patterns.append(PatternResult(name="shooting_star", direction="sell", strength=0.8))

    previous_bearish = float(previous["close"]) < float(previous["open"])
    previous_bullish = float(previous["close"]) > float(previous["open"])
    current_bullish = float(current["close"]) > float(current["open"])
    current_bearish = float(current["close"]) < float(current["open"])
    if (
        previous_bearish
        and current_bullish
        and float(current["open"]) <= float(previous["close"])
        and float(current["close"]) >= float(previous["open"])
    ):
        patterns.append(PatternResult(name="bullish_engulfing", direction="buy", strength=1.0))
    if (
        previous_bullish
        and current_bearish
        and float(current["open"]) >= float(previous["close"])
        and float(current["close"]) <= float(previous["open"])
    ):
        patterns.append(PatternResult(name="bearish_engulfing", direction="sell", strength=1.0))
    return patterns


def detect_divergence(df: pd.DataFrame, lookback: int = 14) -> list[PatternResult]:
    if len(df) < lookback or "rsi_14" not in df.columns:
        return []
    window = df.tail(lookback).reset_index(drop=True)
    low_points = _local_extrema(window["close"], lookback, "min")
    high_points = _local_extrema(window["close"], lookback, "max")
    patterns: list[PatternResult] = []

    if len(low_points) >= 2:
        first, second = low_points[-2], low_points[-1]
        price_lower_low = float(window.loc[second, "close"]) < float(window.loc[first, "close"])
        rsi_higher_low = float(window.loc[second, "rsi_14"]) > float(window.loc[first, "rsi_14"])
        if price_lower_low and rsi_higher_low:
            patterns.append(
                PatternResult(name="bullish_rsi_divergence", direction="buy", strength=1.0)
            )

    if len(high_points) >= 2:
        first, second = high_points[-2], high_points[-1]
        price_higher_high = float(window.loc[second, "close"]) > float(window.loc[first, "close"])
        rsi_lower_high = float(window.loc[second, "rsi_14"]) < float(window.loc[first, "rsi_14"])
        if price_higher_high and rsi_lower_high:
            patterns.append(
                PatternResult(name="bearish_rsi_divergence", direction="sell", strength=1.0)
            )
    return patterns


def detect_ema_cross(df: pd.DataFrame) -> list[PatternResult]:
    required = {"ema_20", "ema_50", "ema_200"}
    if len(df) < 2 or not required.issubset(df.columns):
        return []
    previous = df.iloc[-2]
    current = df.iloc[-1]
    patterns: list[PatternResult] = []
    ema20_above_50 = float(current["ema_20"]) > float(current["ema_50"])
    ema20_below_50 = float(current["ema_20"]) < float(current["ema_50"])
    ema20_was_above_50 = float(previous["ema_20"]) >= float(previous["ema_50"])
    ema20_was_below_50 = float(previous["ema_20"]) <= float(previous["ema_50"])
    ema50_above_200 = float(current["ema_50"]) > float(current["ema_200"])
    ema50_below_200 = float(current["ema_50"]) < float(current["ema_200"])
    ema50_was_above_200 = float(previous["ema_50"]) >= float(previous["ema_200"])
    ema50_was_below_200 = float(previous["ema_50"]) <= float(previous["ema_200"])

    if ema20_was_below_50 and ema20_above_50:
        patterns.append(
            PatternResult(name="ema20_cross_above_ema50", direction="buy", strength=0.8)
        )
    if ema20_was_above_50 and ema20_below_50:
        patterns.append(
            PatternResult(name="ema20_cross_below_ema50", direction="sell", strength=0.8)
        )
    if ema50_was_below_200 and ema50_above_200:
        patterns.append(PatternResult(name="golden_cross_50_200", direction="buy", strength=1.0))
    if ema50_was_above_200 and ema50_below_200:
        patterns.append(PatternResult(name="death_cross_50_200", direction="sell", strength=1.0))
    return patterns


def detect_patterns(df: pd.DataFrame, divergence_lookback: int = 14) -> list[PatternResult]:
    return [
        *detect_candlestick_patterns(df),
        *detect_divergence(df, divergence_lookback),
        *detect_ema_cross(df),
    ]
