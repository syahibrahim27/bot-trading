from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib

from tradingbot_engine_ml.schemas import ModelMetadata, TimeframeName


@dataclass(frozen=True)
class RegisteredModel:
    estimator: Any
    metadata: ModelMetadata
    path: Path

    @property
    def is_stale(self) -> bool:
        age_days = (datetime.now(tz=UTC) - self.metadata.trained_at).days
        return age_days > 14


def model_dir(root: Path, symbol: str, timeframe: TimeframeName, algo: str) -> Path:
    return root / f"{symbol}_{timeframe}_{algo}"


def next_version(root: Path, symbol: str, timeframe: TimeframeName, algo: str) -> int:
    directory = model_dir(root, symbol, timeframe, algo)
    versions = [
        int(path.name.removeprefix("v"))
        for path in directory.glob("v*")
        if path.name.removeprefix("v").isdigit()
    ]
    return max(versions, default=0) + 1


def register_model(
    root: Path,
    estimator: Any,
    metadata: ModelMetadata,
) -> Path:
    directory = (
        model_dir(root, metadata.symbol, metadata.timeframe, metadata.algo)
        / f"v{metadata.version}"
    )
    directory.mkdir(parents=True, exist_ok=True)
    joblib.dump(estimator, directory / "model.joblib")
    (directory / "metadata.json").write_text(
        metadata.model_dump_json(indent=2),
        encoding="utf-8",
    )
    return directory


def get_latest(root: Path, symbol: str, timeframe: TimeframeName, algo: str) -> RegisteredModel:
    directory = model_dir(root, symbol, timeframe, algo)
    candidates = sorted(
        [path for path in directory.glob("v*") if (path / "model.joblib").exists()],
        key=lambda path: (
            int(path.name.removeprefix("v"))
            if path.name.removeprefix("v").isdigit()
            else -1
        ),
    )
    if not candidates:
        raise FileNotFoundError(f"no registered model for {symbol} {timeframe} {algo}")
    latest = candidates[-1]
    metadata = ModelMetadata.model_validate_json((latest / "metadata.json").read_text("utf-8"))
    estimator = joblib.load(latest / "model.joblib")
    return RegisteredModel(estimator=estimator, metadata=metadata, path=latest)
