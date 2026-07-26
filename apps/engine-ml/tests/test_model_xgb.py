from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from tradingbot_engine_ml.features import FEATURE_COLUMNS
from tradingbot_engine_ml.model_xgb import encoded_labels, predict_proba, train_xgb


def test_encoded_labels_maps_triple_barrier_classes() -> None:
    labels = pd.Series([-1, 0, 1])

    assert encoded_labels(labels).tolist() == [0, 1, 2]


def test_train_xgb_and_predict_proba_smoke() -> None:
    rows = 45
    rng = np.random.default_rng(42)
    x = pd.DataFrame(rng.normal(size=(rows, len(FEATURE_COLUMNS))), columns=FEATURE_COLUMNS)
    y = pd.Series([-1, 0, 1] * 15)

    result = train_xgb(
        x,
        y,
        params={
            "n_estimators": 2,
            "max_depth": 2,
            "learning_rate": 0.1,
            "n_jobs": 1,
        },
    )
    probabilities = predict_proba(result.estimator, x)

    assert result.feature_list == FEATURE_COLUMNS
    assert set(probabilities) == {"sell", "hold", "buy"}
    assert sum(probabilities.values()) == pytest.approx(1.0)
