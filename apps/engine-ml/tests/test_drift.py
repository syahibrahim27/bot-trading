from __future__ import annotations

import pandas as pd

from tradingbot_engine_ml.drift import population_stability_index, psi_report


def test_population_stability_index_detects_distribution_shift() -> None:
    expected = pd.Series([0.0, 0.1, 0.2, 0.3, 0.4] * 20)
    actual = pd.Series([1.0, 1.1, 1.2, 1.3, 1.4] * 20)

    assert population_stability_index(expected, actual) > 0


def test_psi_report_marks_drift() -> None:
    expected = pd.DataFrame({"a": [0.0, 0.1, 0.2, 0.3, 0.4] * 20})
    actual = pd.DataFrame({"a": [1.0, 1.1, 1.2, 1.3, 1.4] * 20})

    report = psi_report(expected, actual, threshold=0.01)

    assert report.drifted is True
    assert report.max_psi == report.feature_psi["a"]
