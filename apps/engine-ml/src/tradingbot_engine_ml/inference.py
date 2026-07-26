from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, cast

import numpy as np
import pandas as pd

from tradingbot_engine_ml.config import EngineMLConfig
from tradingbot_engine_ml.features import FEATURE_COLUMNS, build_features
from tradingbot_engine_ml.model_xgb import predict_proba
from tradingbot_engine_ml.registry import RegisteredModel, get_latest
from tradingbot_engine_ml.schemas import ExchangeName, MLPrediction, PredictedClass, TimeframeName


def feature_matrix_for_inference(ohlcv: pd.DataFrame) -> pd.DataFrame:
    features = build_features(ohlcv)
    return features[FEATURE_COLUMNS].replace([np.inf, -np.inf], np.nan).ffill().fillna(0.0)


def model_freshness_factor(model: RegisteredModel, max_age_days: int) -> float:
    age_seconds = (datetime.now(tz=UTC) - model.metadata.trained_at).total_seconds()
    age_days = max(age_seconds / 86_400, 0.0)
    if max_age_days <= 0:
        return 1.0
    return float(np.clip(1.0 - (age_days / (max_age_days * 2)), 0.25, 1.0))


def choose_class(probabilities: dict[str, float], confidence_threshold: float) -> PredictedClass:
    buy_prob = probabilities.get("buy", 0.0)
    sell_prob = probabilities.get("sell", 0.0)
    hold_prob = probabilities.get("hold", 0.0)
    action, action_prob = ("buy", buy_prob) if buy_prob >= sell_prob else ("sell", sell_prob)
    if action_prob < confidence_threshold or hold_prob >= action_prob:
        return "hold"
    return cast(PredictedClass, action)


def evaluate_window(
    ohlcv: pd.DataFrame,
    *,
    exchange: ExchangeName,
    symbol: str,
    timeframe: TimeframeName,
    model: RegisteredModel,
    confidence_threshold: float,
    model_freshness_days: int,
) -> MLPrediction:
    if ohlcv.empty:
        raise ValueError("cannot evaluate an empty candle window")
    features = feature_matrix_for_inference(ohlcv)
    if features.empty:
        raise ValueError("feature matrix is empty")
    missing = [column for column in model.metadata.feature_list if column not in features.columns]
    if missing:
        raise ValueError(f"model feature columns are missing: {missing}")
    model_features = features[model.metadata.feature_list]
    probabilities = predict_proba(model.estimator, model_features)
    signal = float(np.clip(probabilities["buy"] - probabilities["sell"], -1.0, 1.0))
    predicted_class = choose_class(probabilities, confidence_threshold)
    freshness = model_freshness_factor(model, model_freshness_days)
    confidence = float(np.clip(max(probabilities.values()) * freshness, 0.0, 1.0))
    feature_values = {
        column: _json_float(value)
        for column, value in model_features.tail(1).iloc[0].to_dict().items()
    }
    reason = (
        f"{predicted_class} p_buy={probabilities['buy']:.3f} "
        f"p_sell={probabilities['sell']:.3f} p_hold={probabilities['hold']:.3f} "
        f"freshness={freshness:.2f}"
    )
    return MLPrediction(
        ts=pd.Timestamp(ohlcv.index[-1]).to_pydatetime(),
        exchange=exchange,
        symbol=symbol,
        timeframe=timeframe,
        ml_signal=signal,
        ml_conf=confidence,
        predicted_class=predicted_class,
        predicted_return=None,
        probabilities=probabilities,
        features=feature_values,
        model_version=f"v{model.metadata.version}",
        reason=reason,
    )


class InferenceEngine:
    def __init__(self, config: EngineMLConfig) -> None:
        self._config = config
        self._model: RegisteredModel | None = None

    @property
    def model(self) -> RegisteredModel:
        if self._model is None:
            self.reload_model()
        if self._model is None:
            raise RuntimeError("model is not loaded")
        return self._model

    def reload_model(self) -> RegisteredModel:
        self._model = get_latest(
            self._config.model_root,
            self._config.symbol,
            self._config.timeframe,
            self._config.algo,
        )
        return self._model

    def predict(
        self,
        ohlcv: pd.DataFrame,
        *,
        exchange: ExchangeName | None = None,
        symbol: str | None = None,
        timeframe: TimeframeName | None = None,
    ) -> MLPrediction:
        return evaluate_window(
            ohlcv,
            exchange=exchange or self._config.exchange,
            symbol=symbol or self._config.symbol,
            timeframe=timeframe or self._config.timeframe,
            model=self.model,
            confidence_threshold=self._config.confidence_threshold,
            model_freshness_days=self._config.model_freshness_days,
        )


def _json_float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not np.isfinite(number):
        return None
    return number
