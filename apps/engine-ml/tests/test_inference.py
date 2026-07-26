from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from numpy.typing import NDArray

from tradingbot_engine_ml.features import FEATURE_COLUMNS
from tradingbot_engine_ml.inference import evaluate_window
from tradingbot_engine_ml.registry import RegisteredModel
from tradingbot_engine_ml.schemas import ModelMetadata


class BuyEstimator:
    def predict_proba(self, rows: Any) -> NDArray[np.float64]:
        return np.array([[0.05, 0.10, 0.85]])


def make_frame(rows: int = 320) -> pd.DataFrame:
    index = pd.date_range("2026-01-01", periods=rows, freq="5min", tz="UTC")
    close = np.linspace(100, 130, rows)
    return pd.DataFrame(
        {
            "open": close - 0.2,
            "high": close + 1,
            "low": close - 1,
            "close": close,
            "volume": np.linspace(1000, 2000, rows),
            "quote_volume": np.linspace(100_000, 260_000, rows),
            "trades_count": np.arange(rows) + 100,
        },
        index=index,
    )


def test_evaluate_window_returns_ml_prediction() -> None:
    model = RegisteredModel(
        estimator=BuyEstimator(),
        metadata=ModelMetadata(
            symbol="BTCUSDT",
            timeframe="5m",
            algo="xgb",
            version=1,
            trained_at=datetime.now(tz=UTC),
            feature_list=FEATURE_COLUMNS,
            metrics={},
        ),
        path=Path("model"),
    )

    prediction = evaluate_window(
        make_frame(),
        exchange="binance",
        symbol="BTCUSDT",
        timeframe="5m",
        model=model,
        confidence_threshold=0.6,
        model_freshness_days=14,
    )

    assert prediction.predicted_class == "buy"
    assert prediction.ml_signal == pytest.approx(0.8)
    assert prediction.ml_conf > 0.8
    assert prediction.model_version == "v1"
