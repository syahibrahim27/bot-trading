from __future__ import annotations

import numpy as np
import pandas as pd

from tradingbot_engine_ml.features import validate_ohlcv


def atr(df: pd.DataFrame, length: int = 14) -> pd.Series:
    previous_close = df["close"].shift(1)
    true_range = pd.concat(
        [
            df["high"] - df["low"],
            (df["high"] - previous_close).abs(),
            (df["low"] - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return true_range.ewm(alpha=1 / length, min_periods=length, adjust=False).mean()


def triple_barrier_labels(
    ohlcv: pd.DataFrame,
    *,
    horizon: int = 12,
    take_profit_atr: float = 2.0,
    stop_loss_atr: float = 1.0,
    low_vol_quantile: float = 0.10,
) -> pd.Series:
    df = validate_ohlcv(ohlcv)
    atr_value = atr(df, 14)
    low_vol_threshold = atr_value.quantile(low_vol_quantile)
    labels = pd.Series(index=df.index, dtype="float64")
    for idx in range(len(df) - horizon):
        current_atr = atr_value.iloc[idx]
        if np.isnan(current_atr) or current_atr < low_vol_threshold:
            continue
        close = float(df["close"].iloc[idx])
        upper = close + take_profit_atr * float(current_atr)
        lower = close - stop_loss_atr * float(current_atr)
        outcome = 0
        future = df.iloc[idx + 1 : idx + horizon + 1]
        for _, row in future.iterrows():
            hit_tp = float(row["high"]) >= upper
            hit_sl = float(row["low"]) <= lower
            if hit_tp and hit_sl:
                outcome = 0
                break
            if hit_tp:
                outcome = 1
                break
            if hit_sl:
                outcome = -1
                break
        labels.iloc[idx] = outcome
    return labels
