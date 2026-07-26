from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from tradingbot_engine_ml.features import FEATURE_COLUMNS
from tradingbot_engine_ml.registry import get_latest, next_version, register_model
from tradingbot_engine_ml.schemas import ModelMetadata


class PickleableEstimator:
    def predict_proba(self, rows: object) -> list[list[float]]:
        return [[0.1, 0.2, 0.7]]


def test_register_and_load_latest_model(tmp_path: Path) -> None:
    metadata = ModelMetadata(
        symbol="BTCUSDT",
        timeframe="5m",
        algo="xgb",
        version=next_version(tmp_path, "BTCUSDT", "5m", "xgb"),
        trained_at=datetime.now(tz=UTC),
        feature_list=FEATURE_COLUMNS,
        metrics={"f1": 0.5},
    )

    path = register_model(tmp_path, PickleableEstimator(), metadata)
    loaded = get_latest(tmp_path, "BTCUSDT", "5m", "xgb")

    assert path.name == "v1"
    assert loaded.metadata == metadata
    assert isinstance(loaded.estimator, PickleableEstimator)
