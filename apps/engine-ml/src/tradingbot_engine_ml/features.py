from __future__ import annotations

from math import pi

import numpy as np
import pandas as pd

FEATURE_COLUMNS: list[str] = [
    "ret_1",
    "ret_5",
    "ret_15",
    "ret_60",
    "rsi_14",
    "macd_line",
    "macd_signal",
    "macd_hist",
    "ema20_close_ratio",
    "ema50_close_ratio",
    "ema200_close_ratio",
    "sma50_close_ratio",
    "sma200_close_ratio",
    "bb_pct_b",
    "atr14_close_ratio",
    "adx_14",
    "obv_diff",
    "rolling_std_ret_5",
    "rolling_std_ret_15",
    "rolling_std_ret_60",
    "parkinson_vol",
    "garman_klass_vol",
    "vol_zscore_60",
    "vol_delta",
    "orderbook_imbalance_top5",
    "spread_bps",
    "depth_ratio",
    "funding_rate",
    "funding_rate_8h_ma",
    "hour_sin",
    "hour_cos",
    "day_sin",
    "day_cos",
    "btc_ret_5",
    "high_low_range_pct",
    "candle_body_pct",
    "upper_wick_pct",
    "lower_wick_pct",
    "close_position",
    "volume_ret_1",
    "quote_volume_ret_1",
    "trade_count_zscore_60",
]


def validate_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    required = ["open", "high", "low", "close", "volume"]
    missing = [column for column in required if column not in df.columns]
    if missing:
        raise ValueError(f"missing OHLCV columns: {missing}")
    result = df.copy()
    if not isinstance(result.index, pd.DatetimeIndex):
        if "ts" not in result.columns:
            raise ValueError("DataFrame needs a DatetimeIndex or ts column")
        result.index = pd.to_datetime(result["ts"], utc=True)
    for column in set([*required, "quote_volume", "trades_count"]):
        if column not in result.columns:
            result[column] = 0.0
        result[column] = pd.to_numeric(result[column], errors="coerce")
    return result.sort_index()


def _ema(series: pd.Series, length: int) -> pd.Series:
    return series.ewm(span=length, adjust=False, min_periods=length).mean()


def _sma(series: pd.Series, length: int) -> pd.Series:
    return series.rolling(length, min_periods=length).mean()


def _rsi(close: pd.Series, length: int = 14) -> pd.Series:
    delta = close.diff()
    gains = delta.clip(lower=0)
    losses = -delta.clip(upper=0)
    avg_gain = gains.ewm(alpha=1 / length, min_periods=length, adjust=False).mean()
    avg_loss = losses.ewm(alpha=1 / length, min_periods=length, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def _atr(df: pd.DataFrame, length: int = 14) -> pd.Series:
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


def _adx(df: pd.DataFrame, length: int = 14) -> pd.Series:
    up_move = df["high"].diff()
    down_move = -df["low"].diff()
    plus_dm = pd.Series(
        np.where((up_move > down_move) & (up_move > 0), up_move, 0.0),
        index=df.index,
    )
    minus_dm = pd.Series(
        np.where((down_move > up_move) & (down_move > 0), down_move, 0.0),
        index=df.index,
    )
    true_range = pd.concat(
        [
            df["high"] - df["low"],
            (df["high"] - df["close"].shift(1)).abs(),
            (df["low"] - df["close"].shift(1)).abs(),
        ],
        axis=1,
    ).max(axis=1)
    atr = true_range.ewm(alpha=1 / length, min_periods=length, adjust=False).mean()
    plus_di = 100 * plus_dm.ewm(alpha=1 / length, min_periods=length, adjust=False).mean()
    plus_di = plus_di / atr.replace(0, np.nan)
    minus_di = 100 * minus_dm.ewm(alpha=1 / length, min_periods=length, adjust=False).mean()
    minus_di = minus_di / atr.replace(0, np.nan)
    dx = ((plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)) * 100
    return dx.ewm(alpha=1 / length, min_periods=length, adjust=False).mean()


def _obv(df: pd.DataFrame) -> pd.Series:
    direction = np.sign(df["close"].diff()).fillna(0)
    return (direction * df["volume"]).cumsum()


def build_features(
    ohlcv: pd.DataFrame,
    *,
    btc_ohlcv: pd.DataFrame | None = None,
    orderbook: pd.DataFrame | None = None,
    funding: pd.DataFrame | None = None,
) -> pd.DataFrame:
    df = validate_ohlcv(ohlcv)
    features = pd.DataFrame(index=df.index)
    close = df["close"]
    log_close = np.log(close.replace(0, np.nan))
    for horizon in (1, 5, 15, 60):
        features[f"ret_{horizon}"] = log_close.diff(horizon)

    ema12 = _ema(close, 12)
    ema26 = _ema(close, 26)
    features["rsi_14"] = _rsi(close, 14)
    features["macd_line"] = ema12 - ema26
    features["macd_signal"] = _ema(features["macd_line"], 9)
    features["macd_hist"] = features["macd_line"] - features["macd_signal"]
    for length in (20, 50, 200):
        features[f"ema{length}_close_ratio"] = _ema(close, length) / close.replace(0, np.nan) - 1
    for length in (50, 200):
        features[f"sma{length}_close_ratio"] = _sma(close, length) / close.replace(0, np.nan) - 1

    bb_mid = _sma(close, 20)
    bb_std = close.rolling(20, min_periods=20).std(ddof=0)
    bb_upper = bb_mid + 2 * bb_std
    bb_lower = bb_mid - 2 * bb_std
    features["bb_pct_b"] = (close - bb_lower) / (bb_upper - bb_lower).replace(0, np.nan)
    features["atr14_close_ratio"] = _atr(df, 14) / close.replace(0, np.nan)
    features["adx_14"] = _adx(df, 14)
    features["obv_diff"] = _obv(df).diff()

    for horizon in (5, 15, 60):
        features[f"rolling_std_ret_{horizon}"] = features["ret_1"].rolling(horizon).std(ddof=0)
    hl_log = np.log((df["high"] / df["low"]).replace(0, np.nan))
    co_log = np.log((df["close"] / df["open"]).replace(0, np.nan))
    features["parkinson_vol"] = np.sqrt((hl_log**2).rolling(20).mean() / (4 * np.log(2)))
    features["garman_klass_vol"] = np.sqrt(
        (0.5 * hl_log**2 - (2 * np.log(2) - 1) * co_log**2).rolling(20).mean()
    )
    volume_std = df["volume"].rolling(60).std(ddof=0).replace(0, np.nan)
    features["vol_zscore_60"] = (df["volume"] - df["volume"].rolling(60).mean()) / volume_std
    features["vol_delta"] = (
        df.get("taker_buy_volume", pd.Series(0.0, index=df.index))
        - df.get("taker_sell_volume", pd.Series(0.0, index=df.index))
    )

    if orderbook is not None and not orderbook.empty:
        aligned = orderbook.reindex(df.index).ffill()
        for column in ("orderbook_imbalance_top5", "spread_bps", "depth_ratio"):
            features[column] = pd.to_numeric(aligned.get(column, 0.0), errors="coerce")
    else:
        features["orderbook_imbalance_top5"] = 0.0
        features["spread_bps"] = 0.0
        features["depth_ratio"] = 0.0

    if funding is not None and not funding.empty:
        aligned_funding = funding.reindex(df.index).ffill()
        features["funding_rate"] = pd.to_numeric(aligned_funding.get("funding_rate", 0.0))
    else:
        features["funding_rate"] = 0.0
    features["funding_rate_8h_ma"] = features["funding_rate"].rolling(96, min_periods=1).mean()

    hour = pd.Series(df.index.hour + df.index.minute / 60, index=df.index)
    day = pd.Series(df.index.dayofweek, index=df.index)
    features["hour_sin"] = np.sin(2 * pi * hour / 24)
    features["hour_cos"] = np.cos(2 * pi * hour / 24)
    features["day_sin"] = np.sin(2 * pi * day / 7)
    features["day_cos"] = np.cos(2 * pi * day / 7)

    if btc_ohlcv is not None and not btc_ohlcv.empty:
        btc = validate_ohlcv(btc_ohlcv)
        features["btc_ret_5"] = (
            np.log(btc["close"].replace(0, np.nan)).diff(5).reindex(df.index).ffill()
        )
    else:
        features["btc_ret_5"] = features["ret_5"]

    candle_range = (df["high"] - df["low"]).replace(0, np.nan)
    features["high_low_range_pct"] = candle_range / close.replace(0, np.nan)
    features["candle_body_pct"] = (df["close"] - df["open"]).abs() / candle_range
    features["upper_wick_pct"] = (df["high"] - df[["open", "close"]].max(axis=1)) / candle_range
    features["lower_wick_pct"] = (df[["open", "close"]].min(axis=1) - df["low"]) / candle_range
    features["close_position"] = (df["close"] - df["low"]) / candle_range
    features["volume_ret_1"] = np.log(df["volume"].replace(0, np.nan)).diff()
    features["quote_volume_ret_1"] = np.log(df["quote_volume"].replace(0, np.nan)).diff()
    trade_std = df["trades_count"].rolling(60).std(ddof=0).replace(0, np.nan)
    features["trade_count_zscore_60"] = (
        df["trades_count"] - df["trades_count"].rolling(60).mean()
    ) / trade_std
    return features[FEATURE_COLUMNS].replace([np.inf, -np.inf], np.nan)


def latest_feature_vector(features: pd.DataFrame) -> pd.Series:
    if features.empty:
        raise ValueError("features DataFrame is empty")
    return features.iloc[-1]


def clean_training_frame(
    features: pd.DataFrame,
    labels: pd.Series,
) -> tuple[pd.DataFrame, pd.Series]:
    joined = features.join(labels.rename("label")).dropna()
    return joined[FEATURE_COLUMNS], joined["label"].astype(int)
