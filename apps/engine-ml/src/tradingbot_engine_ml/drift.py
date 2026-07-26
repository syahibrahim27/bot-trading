from __future__ import annotations

import numpy as np
import pandas as pd

from tradingbot_engine_ml.schemas import DriftReport


def population_stability_index(
    expected: pd.Series,
    actual: pd.Series,
    *,
    buckets: int = 10,
    epsilon: float = 1e-6,
) -> float:
    expected_clean = expected.replace([np.inf, -np.inf], np.nan).dropna().astype(float)
    actual_clean = actual.replace([np.inf, -np.inf], np.nan).dropna().astype(float)
    if expected_clean.empty or actual_clean.empty:
        return 0.0
    quantiles = np.linspace(0, 1, buckets + 1)
    breakpoints = np.unique(expected_clean.quantile(quantiles).to_numpy())
    if len(breakpoints) < 3:
        return 0.0
    expected_counts, _ = np.histogram(expected_clean, bins=breakpoints)
    actual_counts, _ = np.histogram(actual_clean, bins=breakpoints)
    expected_pct = expected_counts / max(expected_counts.sum(), 1)
    actual_pct = actual_counts / max(actual_counts.sum(), 1)
    expected_pct = np.clip(expected_pct, epsilon, None)
    actual_pct = np.clip(actual_pct, epsilon, None)
    return float(np.sum((actual_pct - expected_pct) * np.log(actual_pct / expected_pct)))


def psi_report(
    expected: pd.DataFrame,
    actual: pd.DataFrame,
    *,
    threshold: float = 0.25,
) -> DriftReport:
    common = [column for column in expected.columns if column in actual.columns]
    values = {
        column: population_stability_index(expected[column], actual[column])
        for column in common
    }
    max_psi = max(values.values(), default=0.0)
    return DriftReport(feature_psi=values, max_psi=max_psi, drifted=max_psi >= threshold)
