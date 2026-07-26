from __future__ import annotations

from math import isnan

import pandas as pd

from tradingbot_engine_ta.indicators import compute_indicators
from tradingbot_engine_ta.patterns import detect_patterns
from tradingbot_engine_ta.schemas import PatternResult, SignalSide, StrategySettings, TASignal


def clamp(value: float, low: float = -1.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def safe_float(value: object) -> float | None:
    try:
        result = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if isnan(result):
        return None
    return result


def _score_trend(row: pd.Series) -> float:
    close = safe_float(row.get("close"))
    ema20 = safe_float(row.get("ema_20"))
    ema50 = safe_float(row.get("ema_50"))
    ema200 = safe_float(row.get("ema_200"))
    if close is None or ema20 is None or ema50 is None or ema200 is None:
        return 0.0
    if close > ema200 and ema20 > ema50:
        return 1.0
    if close < ema200 and ema20 < ema50:
        return -1.0
    return 0.0


def _score_momentum(row: pd.Series) -> float:
    rsi = safe_float(row.get("rsi_14"))
    if rsi is None:
        return 0.0
    if 30 <= rsi <= 40:
        return 0.7
    if 60 <= rsi <= 70:
        return -0.7
    if rsi > 70:
        return 0.3
    if rsi < 30:
        return -0.3
    if rsi >= 50:
        return clamp((rsi - 50) / 50)
    return clamp((rsi - 50) / 50)


def _score_macd(row: pd.Series) -> float:
    hist = safe_float(row.get("macd_hist"))
    slope = safe_float(row.get("macd_hist_slope"))
    if hist is None or slope is None:
        return 0.0
    return clamp((1 if hist > 0 else -1) * 0.6 + (1 if slope > 0 else -1) * 0.4)


def _score_volatility(row: pd.Series, previous_row: pd.Series | None) -> float:
    close = safe_float(row.get("close"))
    upper = safe_float(row.get("bb_upper"))
    lower = safe_float(row.get("bb_lower"))
    bandwidth = safe_float(row.get("bb_bandwidth"))
    if close is None or upper is None or lower is None or bandwidth is None:
        return 0.0
    squeeze = bandwidth < 0.04
    previous_close = safe_float(previous_row.get("close")) if previous_row is not None else None
    if squeeze and previous_close is not None and previous_close <= upper and upper < close:
        return 0.5
    if squeeze and previous_close is not None and previous_close >= lower and lower > close:
        return -0.5
    return 0.0


def _score_patterns(pattern_names: list[str], direction: SignalSide) -> float:
    if direction == "buy":
        return 0.2 if pattern_names else 0.0
    if direction == "sell":
        return -0.2 if pattern_names else 0.0
    return 0.0


def _score_divergence(pattern_names: list[str]) -> float:
    if "bullish_rsi_divergence" in pattern_names:
        return 0.3
    if "bearish_rsi_divergence" in pattern_names:
        return -0.3
    return 0.0


def _component_scores(
    row: pd.Series,
    previous: pd.Series | None,
    pattern_names: list[str],
    pattern_direction: SignalSide,
) -> dict[str, float]:
    return {
        "trend": _score_trend(row),
        "momentum": _score_momentum(row),
        "macd": _score_macd(row),
        "volatility": _score_volatility(row, previous),
        "pattern": _score_patterns(pattern_names, pattern_direction),
        "divergence": _score_divergence(pattern_names),
    }


def _weighted_score(components: dict[str, float], settings: StrategySettings) -> float:
    weights = settings.weights.normalized()
    return clamp(sum(components[key] * getattr(weights, key) for key in components))


def _confidence(
    signal: float,
    components: dict[str, float],
    settings: StrategySettings,
) -> float:
    agreement = sum(1 for value in components.values() if value * signal > 0) / len(components)
    return clamp(abs(signal) * max(agreement, settings.min_confidence), 0, 1)


def _side(signal: float, settings: StrategySettings) -> SignalSide:
    if signal >= settings.threshold_buy:
        return "buy"
    if signal <= settings.threshold_sell:
        return "sell"
    return "hold"


def _evaluate_fast_ma(
    df: pd.DataFrame,
    *,
    exchange: str,
    symbol: str,
    timeframe: str,
    settings: StrategySettings,
) -> TASignal:
    close = df["close"].astype(float)
    fast = close.rolling(5, min_periods=1).mean()
    slow = close.rolling(20, min_periods=1).mean()
    score = clamp(float((fast.iloc[-1] - slow.iloc[-1]) / max(close.iloc[-1], 1e-12)) * 25.0)
    ema_filter = (
        close.ewm(span=settings.filter_ema_period, adjust=False).mean()
        if settings.filter_mode in {"ema200", "ema200_long_only"}
        else None
    )
    side = _side(score, settings)
    if _blocked_by_filter(side, close, ema_filter, settings):
        score = 0.0
        side = "hold"
    ts = pd.Timestamp(df.index[-1]).to_pydatetime()
    indicators = {
        "fast_ma_5": float(fast.iloc[-1]),
        "slow_ma_20": float(slow.iloc[-1]),
        "ema_filter": float(ema_filter.iloc[-1]) if ema_filter is not None else None,
        "close": float(close.iloc[-1]),
    }
    return TASignal(
        ts=ts,
        exchange=exchange,  # type: ignore[arg-type]
        symbol=symbol,
        timeframe=timeframe,  # type: ignore[arg-type]
        ta_signal=score,
        ta_conf=min(abs(score), 1.0),
        side=side,
        indicators=indicators,
        patterns=[],
        reason=(
            f"profile=fast_ma; fast_ma_5={fast.iloc[-1]:.3f}; "
            f"slow_ma_20={slow.iloc[-1]:.3f}; filter={settings.filter_mode}"
        ),
    )


def _blocked_by_filter(
    side: SignalSide,
    close: pd.Series,
    ema_filter: pd.Series | None,
    settings: StrategySettings,
) -> bool:
    if side == "hold" or settings.filter_mode == "none":
        return False
    if settings.filter_mode == "long_only":
        return side == "sell"
    if settings.filter_mode not in {"ema200", "ema200_long_only"}:
        return False
    if len(close) < settings.filter_min_history or ema_filter is None:
        return True
    last_close = float(close.iloc[-1])
    ema = float(ema_filter.iloc[-1])
    if side == "buy" and last_close <= ema:
        return True
    return side == "sell" and (last_close >= ema or settings.filter_mode == "ema200_long_only")


def _direction_confirmed(
    side: SignalSide,
    current_score: float,
    previous_score: float | None,
    settings: StrategySettings,
) -> bool:
    if side == "buy":
        return previous_score is not None and previous_score >= settings.threshold_buy * 0.75
    if side == "sell":
        return previous_score is not None and previous_score <= settings.threshold_sell * 0.75
    return False


def _smart_aggressive_blocks(
    row: pd.Series,
    side: SignalSide,
    df: pd.DataFrame,
    settings: StrategySettings,
) -> list[str]:
    close = safe_float(row.get("close"))
    ema20 = safe_float(row.get("ema_20"))
    ema50 = safe_float(row.get("ema_50"))
    rsi = safe_float(row.get("rsi_14"))
    macd_hist = safe_float(row.get("macd_hist"))
    macd_slope = safe_float(row.get("macd_hist_slope"))
    atr_value = safe_float(row.get("atr_14"))
    adx_value = safe_float(row.get("adx"))
    bb_bandwidth = safe_float(row.get("bb_bandwidth"))
    volume = safe_float(row.get("volume"))
    volume_ma20 = safe_float(df["volume"].tail(20).mean()) if "volume" in df else None
    blocks: list[str] = []
    if close is None or ema20 is None or ema50 is None or atr_value is None:
        return ["missing_core_indicators"]
    atr_distance = abs(close - ema20) / max(atr_value, 1e-12)
    if atr_distance > settings.max_ema20_atr_distance:
        blocks.append("overextended_from_ema20")
    if adx_value is not None and adx_value < settings.min_adx:
        blocks.append("weak_trend_adx")
    if bb_bandwidth is not None and bb_bandwidth < settings.min_bb_bandwidth:
        blocks.append("compressed_range")
    if close > 0 and atr_value / close < settings.min_atr_pct:
        blocks.append("low_atr_regime")
    if volume is not None and volume_ma20 is not None and volume < volume_ma20 * 0.55:
        blocks.append("low_volume")
    macd_ok_buy = (macd_hist is not None and macd_hist > 0) or (
        macd_slope is not None and macd_slope > 0
    )
    macd_ok_sell = (macd_hist is not None and macd_hist < 0) or (
        macd_slope is not None and macd_slope < 0
    )
    if side == "buy":
        if close < ema50:
            blocks.append("below_ema50")
        if rsi is not None and not 38 <= rsi <= 68:
            blocks.append("rsi_not_buy_zone")
        if not macd_ok_buy:
            blocks.append("macd_not_confirming_buy")
    elif side == "sell":
        if close > ema50:
            blocks.append("above_ema50")
        if rsi is not None and not 32 <= rsi <= 62:
            blocks.append("rsi_not_sell_zone")
        if not macd_ok_sell:
            blocks.append("macd_not_confirming_sell")
    return blocks


def _indicator_values(row: pd.Series) -> dict[str, float | None]:
    return {
        key: safe_float(row.get(key))
        for key in (
            "rsi_14",
            "macd",
            "macd_signal",
            "macd_hist",
            "ema_20",
            "ema_50",
            "ema_200",
            "sma_50",
            "sma_200",
            "bb_lower",
            "bb_mid",
            "bb_upper",
            "bb_bandwidth",
            "atr_14",
            "vwap",
            "adx",
            "stoch_k",
            "stoch_d",
            "obv",
        )
    }


def _pattern_direction(patterns: list[PatternResult]) -> SignalSide:
    buy_patterns = [pattern for pattern in patterns if pattern.direction == "buy"]
    sell_patterns = [pattern for pattern in patterns if pattern.direction == "sell"]
    if len(buy_patterns) > len(sell_patterns):
        return "buy"
    if len(sell_patterns) > len(buy_patterns):
        return "sell"
    return "hold"


def _evaluate_smart_aggressive(
    df: pd.DataFrame,
    *,
    exchange: str,
    symbol: str,
    timeframe: str,
    settings: StrategySettings,
) -> TASignal:
    enriched = compute_indicators(df)
    row = enriched.iloc[-1]
    previous = enriched.iloc[-2] if len(enriched) >= 2 else None
    before_previous = enriched.iloc[-3] if len(enriched) >= 3 else None
    patterns = detect_patterns(enriched)
    pattern_names = [pattern.name for pattern in patterns]
    components = _component_scores(row, previous, pattern_names, _pattern_direction(patterns))
    raw_score = _weighted_score(components, settings)
    side = _side(raw_score, settings)
    previous_score = (
        _weighted_score(_component_scores(previous, before_previous, [], "hold"), settings)
        if previous is not None
        else None
    )
    blocks = _smart_aggressive_blocks(row, side, enriched, settings) if side != "hold" else []
    if side != "hold" and not _direction_confirmed(side, raw_score, previous_score, settings):
        blocks.append("needs_2_candle_confirmation")
    signal = raw_score
    if blocks:
        signal = 0.0
        side = "hold"
    confidence = _confidence(signal, components, settings)
    reason_parts = [f"{name}={value:.3f}" for name, value in components.items()]
    reason_parts.append(f"raw={raw_score:.3f}")
    if previous_score is not None:
        reason_parts.append(f"prev={previous_score:.3f}")
    if blocks:
        reason_parts.append(f"blocked={','.join(blocks)}")
    ts = pd.Timestamp(row.name).to_pydatetime() if not isinstance(row.name, int) else df.index[-1]
    return TASignal(
        ts=ts,
        exchange=exchange,  # type: ignore[arg-type]
        symbol=symbol,
        timeframe=timeframe,  # type: ignore[arg-type]
        ta_signal=signal,
        ta_conf=confidence,
        side=side,
        indicators=_indicator_values(row),
        patterns=pattern_names,
        reason="; ".join(reason_parts),
    )


def evaluate(
    df: pd.DataFrame,
    *,
    exchange: str,
    symbol: str,
    timeframe: str,
    settings: StrategySettings | None = None,
) -> TASignal:
    if df.empty:
        raise ValueError("cannot evaluate empty dataframe")
    settings = settings or StrategySettings()
    if settings.profile == "fast_ma":
        return _evaluate_fast_ma(
            df,
            exchange=exchange,
            symbol=symbol,
            timeframe=timeframe,
            settings=settings,
        )
    if settings.profile == "smart_aggressive":
        return _evaluate_smart_aggressive(
            df,
            exchange=exchange,
            symbol=symbol,
            timeframe=timeframe,
            settings=settings,
        )
    enriched = compute_indicators(df)
    row = enriched.iloc[-1]
    previous = enriched.iloc[-2] if len(enriched) >= 2 else None
    patterns = detect_patterns(enriched)
    pattern_names = [pattern.name for pattern in patterns]
    components = _component_scores(row, previous, pattern_names, _pattern_direction(patterns))
    signal = _weighted_score(components, settings)
    confidence = _confidence(signal, components, settings)
    side = _side(signal, settings)
    reason = "; ".join(f"{name}={value:.3f}" for name, value in components.items())
    ts = pd.Timestamp(row.name).to_pydatetime() if not isinstance(row.name, int) else df.index[-1]
    return TASignal(
        ts=ts,
        exchange=exchange,  # type: ignore[arg-type]
        symbol=symbol,
        timeframe=timeframe,  # type: ignore[arg-type]
        ta_signal=signal,
        ta_conf=confidence,
        side=side,
        indicators=_indicator_values(row),
        patterns=pattern_names,
        reason=reason,
    )


def backtest(df: pd.DataFrame, settings: StrategySettings | None = None) -> pd.DataFrame:
    equity = 1.0
    rows: list[dict[str, object]] = []
    for idx in range(220, len(df)):
        window = df.iloc[: idx + 1]
        signal = evaluate(
            window,
            exchange="binance",
            symbol="BTCUSDT",
            timeframe="1m",
            settings=settings,
        )
        next_return = 0.0
        if idx + 1 < len(df):
            close_now = float(df.iloc[idx]["close"])
            close_next = float(df.iloc[idx + 1]["close"])
            next_return = (close_next - close_now) / close_now
        position = signal.ta_signal
        equity *= 1 + position * next_return
        rows.append(
            {
                "ts": signal.ts,
                "ta_signal": signal.ta_signal,
                "side": signal.side,
                "equity": equity,
            }
        )
    return pd.DataFrame(rows)
