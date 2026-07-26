from __future__ import annotations

import numpy as np
import pandas as pd

from tradingbot_engine_ml.features import FEATURE_COLUMNS, build_features
from tradingbot_engine_ml.inference import feature_matrix_for_inference


def make_ohlcv(rows: int = 320) -> pd.DataFrame:
    index = pd.date_range("2026-01-01", periods=rows, freq="5min", tz="UTC")
    trend = np.linspace(100, 120, rows)
    wave = np.sin(np.arange(rows) / 8) * 2
    close = trend + wave
    open_ = close + np.cos(np.arange(rows) / 9) * 0.5
    high = np.maximum(open_, close) + 1
    low = np.minimum(open_, close) - 1
    volume = 1000 + np.arange(rows) * 2
    return pd.DataFrame(
        {
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "volume": volume,
            "quote_volume": volume * close,
            "trades_count": 100 + np.arange(rows),
        },
        index=index,
    )


def test_feature_builder_has_expected_columns() -> None:
    features = build_features(make_ohlcv())

    assert list(features.columns) == FEATURE_COLUMNS
    assert len(FEATURE_COLUMNS) >= 40


def test_inference_feature_matrix_matches_training_feature_order() -> None:
    candles = make_ohlcv()
    training_features = build_features(candles)[FEATURE_COLUMNS]
    inference_features = feature_matrix_for_inference(candles)

    assert list(inference_features.columns) == list(training_features.columns)
    assert inference_features.tail(1).isna().sum().sum() == 0
