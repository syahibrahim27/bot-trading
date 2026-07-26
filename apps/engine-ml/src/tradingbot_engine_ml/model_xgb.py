from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, precision_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.utils.class_weight import compute_sample_weight

from tradingbot_engine_ml.features import FEATURE_COLUMNS

CLASS_TO_LABEL = {-1: "sell", 0: "hold", 1: "buy"}
LABEL_TO_INDEX = {-1: 0, 0: 1, 1: 2}
INDEX_TO_LABEL = {0: -1, 1: 0, 2: 1}


@dataclass(frozen=True)
class TrainingResult:
    estimator: Any
    metrics: dict[str, float]
    feature_list: list[str]


def _xgb_classifier(params: dict[str, Any] | None = None, seed: int = 42) -> Any:
    from xgboost import XGBClassifier

    defaults: dict[str, Any] = {
        "objective": "multi:softprob",
        "num_class": 3,
        "max_depth": 4,
        "learning_rate": 0.05,
        "n_estimators": 200,
        "subsample": 0.85,
        "colsample_bytree": 0.85,
        "eval_metric": "mlogloss",
        "random_state": seed,
        "n_jobs": 2,
    }
    if params:
        defaults.update(params)
    return XGBClassifier(**defaults)


def encoded_labels(y: pd.Series) -> pd.Series:
    return y.map(LABEL_TO_INDEX).astype(int)


def train_xgb(
    x: pd.DataFrame,
    y: pd.Series,
    *,
    seed: int = 42,
    params: dict[str, Any] | None = None,
) -> TrainingResult:
    x = x[FEATURE_COLUMNS].astype(float)
    y_encoded = encoded_labels(y)
    sample_weight = compute_sample_weight(class_weight="balanced", y=y_encoded)
    estimator = _xgb_classifier(params, seed)
    estimator.fit(x, y_encoded, sample_weight=sample_weight)
    probabilities = estimator.predict_proba(x)
    predicted = pd.Series(np.argmax(probabilities, axis=1), index=y.index).map(INDEX_TO_LABEL)
    metrics = {
        "f1_macro_train": float(f1_score(y, predicted, average="macro")),
        "precision_action_train": float(
            precision_score(y, predicted, labels=[-1, 1], average="macro", zero_division=0)
        ),
    }
    return TrainingResult(estimator=estimator, metrics=metrics, feature_list=FEATURE_COLUMNS)


def tune_xgb(
    x: pd.DataFrame,
    y: pd.Series,
    *,
    trials: int = 50,
    seed: int = 42,
) -> dict[str, Any]:
    import optuna

    x = x[FEATURE_COLUMNS].astype(float)
    y_encoded = encoded_labels(y)
    splitter = TimeSeriesSplit(n_splits=5)

    def objective(trial: optuna.Trial) -> float:
        params = {
            "max_depth": trial.suggest_int("max_depth", 2, 7),
            "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.2, log=True),
            "n_estimators": trial.suggest_int("n_estimators", 100, 500),
            "subsample": trial.suggest_float("subsample", 0.6, 1.0),
            "colsample_bytree": trial.suggest_float("colsample_bytree", 0.6, 1.0),
        }
        scores: list[float] = []
        for train_idx, test_idx in splitter.split(x):
            estimator = _xgb_classifier(params, seed)
            estimator.fit(x.iloc[train_idx], y_encoded.iloc[train_idx])
            pred = estimator.predict(x.iloc[test_idx])
            decoded = pd.Series(pred).map(INDEX_TO_LABEL)
            scores.append(float(f1_score(y.iloc[test_idx], decoded, average="macro")))
        return float(np.mean(scores))

    study = optuna.create_study(direction="maximize")
    study.optimize(objective, n_trials=trials)
    return dict(study.best_params)


def predict_proba(estimator: Any, features: pd.DataFrame) -> dict[str, float]:
    probabilities = estimator.predict_proba(features[FEATURE_COLUMNS].tail(1).astype(float))[0]
    return {
        "sell": float(probabilities[LABEL_TO_INDEX[-1]]),
        "hold": float(probabilities[LABEL_TO_INDEX[0]]),
        "buy": float(probabilities[LABEL_TO_INDEX[1]]),
    }
