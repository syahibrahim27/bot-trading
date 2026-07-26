from __future__ import annotations

import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import pandas as pd

from tradingbot_backtester.config import TAFilterParams
from tradingbot_backtester.schemas import SignalSide, StrategySignal


def _install_sibling_paths() -> None:
    root = Path(__file__).resolve().parents[3]
    for relative in ("engine-ta/src", "engine-ml/src", "aggregator/src"):
        path = str(root / relative)
        if path not in sys.path:
            sys.path.append(path)


_install_sibling_paths()


class EngineAdapter:
    def __init__(
        self,
        *,
        exchange: str,
        timeframe: str,
        ml_model: object | None = None,
        ta_filter: TAFilterParams | None = None,
    ) -> None:
        self.exchange = exchange
        self.timeframe = timeframe
        self.ml_model = ml_model
        self.ta_filter = ta_filter or TAFilterParams()
        self.use_external_engines = os.getenv("BACKTESTER_USE_EXTERNAL_ENGINES", "0") in {
            "1",
            "true",
            "yes",
        }
        self._ta_evaluator: Callable[..., Any] | None | bool = None
        self._ml_evaluator: Callable[..., Any] | None | bool = None

    def evaluate_ta(self, frame: pd.DataFrame, symbol: str) -> StrategySignal:
        if not self.use_external_engines:
            return self._fallback_ta(frame, symbol)
        evaluator = self._load_ta_evaluator()
        if evaluator is not None:
            try:
                signal = evaluator(
                    frame,
                    exchange=self.exchange,
                    symbol=symbol,
                    timeframe=self.timeframe,
                )
                return StrategySignal(
                    ts=signal.ts,
                    strategy="ta",
                    symbol=symbol,
                    score=signal.ta_signal,
                    confidence=signal.ta_conf,
                    side=signal.side,
                )
            except Exception:
                self._ta_evaluator = False
        return self._fallback_ta(frame, symbol)

    def _load_ta_evaluator(self) -> Callable[..., Any] | None:
        if self._ta_evaluator is False:
            return None
        if callable(self._ta_evaluator):
            return self._ta_evaluator
        try:
            from tradingbot_engine_ta.strategy import evaluate
        except Exception:
            self._ta_evaluator = False
            return None
        evaluator = cast(Callable[..., Any], evaluate)
        self._ta_evaluator = evaluator
        return evaluator

    def evaluate_ml(self, frame: pd.DataFrame, symbol: str) -> StrategySignal:
        if self.ml_model is None or not self.use_external_engines:
            return StrategySignal(
                ts=pd.Timestamp(frame.index[-1]).to_pydatetime(),
                strategy="ml",
                symbol=symbol,
                score=0.0,
                confidence=0.0,
                side="hold",
            )
        evaluator = self._load_ml_evaluator()
        if evaluator is not None:
            try:
                prediction = evaluator(
                    frame,
                    exchange=self.exchange,
                    symbol=symbol,
                    timeframe=self.timeframe,
                    model=self.ml_model,
                    confidence_threshold=0.55,
                    model_freshness_days=30,
                )
                return StrategySignal(
                    ts=prediction.ts,
                    strategy="ml",
                    symbol=symbol,
                    score=prediction.ml_signal,
                    confidence=prediction.ml_conf,
                    side=prediction.predicted_class,
                )
            except Exception:
                self._ml_evaluator = False
        return StrategySignal(
            ts=pd.Timestamp(frame.index[-1]).to_pydatetime(),
            strategy="ml",
            symbol=symbol,
            score=0.0,
            confidence=0.0,
            side="hold",
        )

    def _load_ml_evaluator(self) -> Callable[..., Any] | None:
        if self._ml_evaluator is False:
            return None
        if callable(self._ml_evaluator):
            return self._ml_evaluator
        try:
            from tradingbot_engine_ml.inference import evaluate_window
        except Exception:
            self._ml_evaluator = False
            return None
        evaluator = cast(Callable[..., Any], evaluate_window)
        self._ml_evaluator = evaluator
        return evaluator

    def empty_signal(self, frame: pd.DataFrame, symbol: str, strategy: str) -> StrategySignal:
        return StrategySignal(
            ts=pd.Timestamp(frame.index[-1]).to_pydatetime(),
            strategy=strategy,  # type: ignore[arg-type]
            symbol=symbol,
            score=0.0,
            confidence=0.0,
            side="hold",
        )

    def _fallback_ta(self, frame: pd.DataFrame, symbol: str) -> StrategySignal:
        if os.getenv("BACKTESTER_TA_FALLBACK_MODE", "fast_ma") == "composite":
            return self._composite_ta(frame, symbol)
        return self._fast_ma_ta(frame, symbol)

    def _fast_ma_ta(self, frame: pd.DataFrame, symbol: str) -> StrategySignal:
        close = frame["close"].astype(float)
        fast = close.rolling(5, min_periods=1).mean().iloc[-1]
        slow = close.rolling(20, min_periods=1).mean().iloc[-1]
        score = clamp_score(float((fast - slow) / max(close.iloc[-1], 1e-12)) * 25.0)
        side: SignalSide = "buy" if score >= 0.2 else "sell" if score <= -0.2 else "hold"
        signal = StrategySignal(
            ts=pd.Timestamp(frame.index[-1]).to_pydatetime(),
            strategy="ta",
            symbol=symbol,
            score=score,
            confidence=min(abs(score), 1.0),
            side=side,
        )
        return self._apply_ta_filter(signal, close)

    def _composite_ta(self, frame: pd.DataFrame, symbol: str) -> StrategySignal:
        close = frame["close"].astype(float)
        if len(close) < 50:
            return StrategySignal(
                ts=pd.Timestamp(frame.index[-1]).to_pydatetime(),
                strategy="ta",
                symbol=symbol,
                score=0.0,
                confidence=0.0,
                side="hold",
            )

        ema20 = close.ewm(span=20, adjust=False).mean()
        ema50 = close.ewm(span=50, adjust=False).mean()
        ema200 = close.ewm(span=200, adjust=False).mean()
        macd = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
        macd_signal = macd.ewm(span=9, adjust=False).mean()
        macd_hist = macd - macd_signal
        rsi = relative_strength_index(close)

        last_close = float(close.iloc[-1])
        trend = trend_score(
            last_close=last_close,
            ema20=float(ema20.iloc[-1]),
            ema50=float(ema50.iloc[-1]),
            ema200=float(ema200.iloc[-1]),
        )
        momentum = momentum_score(float(rsi.iloc[-1]))
        macd_component = macd_score(float(macd_hist.iloc[-1]), float(macd_hist.iloc[-2]))
        breakout = bollinger_breakout_score(close)

        components = {
            "trend": trend,
            "momentum": momentum,
            "macd": macd_component,
            "breakout": breakout,
        }
        weights = {"trend": 0.40, "momentum": 0.25, "macd": 0.25, "breakout": 0.10}
        score = clamp_score(sum(components[name] * weights[name] for name in components))
        agreement = sum(1 for value in components.values() if value * score > 0) / len(components)
        confidence = min(abs(score) * max(agreement, 0.25), 1.0)
        side: SignalSide = "buy" if score >= 0.2 else "sell" if score <= -0.2 else "hold"
        return StrategySignal(
            ts=pd.Timestamp(frame.index[-1]).to_pydatetime(),
            strategy="ta",
            symbol=symbol,
            score=score,
            confidence=confidence,
            side=side,
        )

    def _apply_ta_filter(self, signal: StrategySignal, close: pd.Series) -> StrategySignal:
        if signal.side == "hold" or self.ta_filter.mode == "none":
            return signal
        if self.ta_filter.mode == "long_only" and signal.side == "sell":
            return hold_signal(signal)
        if self.ta_filter.mode not in {"ema200", "ema200_long_only"}:
            return signal
        if len(close) < self.ta_filter.min_history:
            return hold_signal(signal)
        ema = float(close.ewm(span=self.ta_filter.ema_period, adjust=False).mean().iloc[-1])
        last = float(close.iloc[-1])
        if signal.side == "buy" and last <= ema:
            return hold_signal(signal)
        if signal.side == "sell" and (last >= ema or self.ta_filter.mode == "ema200_long_only"):
            return hold_signal(signal)
        return signal


def clamp_score(value: float) -> float:
    return max(-1.0, min(1.0, value))


def hold_signal(signal: StrategySignal) -> StrategySignal:
    return StrategySignal(
        ts=signal.ts,
        strategy=signal.strategy,
        symbol=signal.symbol,
        score=0.0,
        confidence=0.0,
        side="hold",
    )


def trend_score(*, last_close: float, ema20: float, ema50: float, ema200: float) -> float:
    if last_close > ema200 and ema20 > ema50:
        return 1.0
    if last_close < ema200 and ema20 < ema50:
        return -1.0
    return 0.0


def momentum_score(rsi: float) -> float:
    if 30 <= rsi <= 40:
        return 0.7
    if 60 <= rsi <= 70:
        return -0.7
    if rsi > 70:
        return 0.3
    if rsi < 30:
        return -0.3
    return clamp_score((rsi - 50.0) / 50.0)


def macd_score(hist: float, previous_hist: float) -> float:
    sign = 1.0 if hist > 0 else -1.0 if hist < 0 else 0.0
    slope = 1.0 if hist > previous_hist else -1.0 if hist < previous_hist else 0.0
    return clamp_score(sign * 0.6 + slope * 0.4)


def bollinger_breakout_score(close: pd.Series) -> float:
    if len(close) < 22:
        return 0.0
    mid = close.rolling(20, min_periods=20).mean()
    std = close.rolling(20, min_periods=20).std(ddof=0)
    upper = mid + std * 2.0
    lower = mid - std * 2.0
    bandwidth = (upper - lower) / mid.replace(0.0, pd.NA)
    if pd.isna(bandwidth.iloc[-1]) or float(bandwidth.iloc[-1]) >= 0.04:
        return 0.0
    previous_close = float(close.iloc[-2])
    last_close = float(close.iloc[-1])
    if previous_close <= float(upper.iloc[-2]) and last_close > float(upper.iloc[-1]):
        return 0.5
    if previous_close >= float(lower.iloc[-2]) and last_close < float(lower.iloc[-1]):
        return -0.5
    return 0.0


def relative_strength_index(close: pd.Series, length: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0.0).rolling(length, min_periods=1).mean()
    loss = (-delta.clip(upper=0.0)).rolling(length, min_periods=1).mean()
    rs = gain / loss.replace(0.0, pd.NA)
    return (100.0 - (100.0 / (1.0 + rs))).fillna(50.0)


def signals_from_replay(payloads: list[dict[str, Any]]) -> list[StrategySignal]:
    return [StrategySignal.model_validate(payload) for payload in payloads]
