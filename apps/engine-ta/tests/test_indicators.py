from __future__ import annotations

import numpy as np
import pandas as pd

from tradingbot_engine_ta.indicators import bollinger, compute_indicators, ema, macd, rsi, sma


def sample_frame(rows: int = 260) -> pd.DataFrame:
    index = pd.date_range("2024-01-01", periods=rows, freq="min", tz="UTC")
    close = pd.Series(np.linspace(100, 150, rows) + np.sin(np.arange(rows) / 3), index=index)
    return pd.DataFrame(
        {
            "open": close - 0.5,
            "high": close + 1.0,
            "low": close - 1.0,
            "close": close,
            "volume": np.linspace(10, 20, rows),
            "quote_volume": np.linspace(1000, 2000, rows),
        },
        index=index,
    )


def test_moving_average_indicators_match_pandas_reference() -> None:
    frame = sample_frame()
    close = frame["close"]

    pd.testing.assert_series_equal(
        ema(close, 20),
        close.ewm(span=20, adjust=False, min_periods=20).mean(),
    )
    pd.testing.assert_series_equal(sma(close, 50), close.rolling(50, min_periods=50).mean())


def test_rsi_macd_bollinger_reference_formulas() -> None:
    frame = sample_frame()
    close = frame["close"]
    delta = close.diff()
    gains = delta.clip(lower=0)
    losses = -delta.clip(upper=0)
    expected_rsi = 100 - (
        100
        / (
            1
            + gains.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
            / losses.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean().replace(0, np.nan)
        )
    )
    pd.testing.assert_series_equal(rsi(close, 14), expected_rsi)

    result = macd(close)
    expected_macd = ema(close, 12) - ema(close, 26)
    pd.testing.assert_series_equal(result["macd"], expected_macd, check_names=False)

    bb = bollinger(close)
    expected_mid = close.rolling(20, min_periods=20).mean()
    pd.testing.assert_series_equal(bb["bb_mid"], expected_mid, check_names=False)


def test_compute_indicators_has_default_columns() -> None:
    result = compute_indicators(sample_frame())

    for column in (
        "rsi_14",
        "macd_hist",
        "ema_200",
        "sma_200",
        "atr_14",
        "vwap",
        "adx",
        "stoch_k",
        "obv",
    ):
        assert column in result.columns
    assert result["ema_200"].notna().any()
