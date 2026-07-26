from __future__ import annotations

import pandas as pd

from tradingbot_engine_ml.labels import triple_barrier_labels


def test_triple_barrier_labels_take_profit_and_stop_loss() -> None:
    index = pd.date_range("2026-01-01", periods=40, freq="5min", tz="UTC")
    candles = pd.DataFrame(
        {
            "open": [100.0] * 40,
            "high": [101.0] * 40,
            "low": [99.0] * 40,
            "close": [100.0] * 40,
            "volume": [1000.0] * 40,
        },
        index=index,
    )
    candles.iloc[16, candles.columns.get_loc("high")] = 110.0
    candles.iloc[20, candles.columns.get_loc("low")] = 90.0

    labels = triple_barrier_labels(
        candles,
        horizon=5,
        take_profit_atr=1.0,
        stop_loss_atr=1.0,
        low_vol_quantile=0.0,
    )

    assert labels.iloc[14] == 1
    assert labels.iloc[18] == -1
