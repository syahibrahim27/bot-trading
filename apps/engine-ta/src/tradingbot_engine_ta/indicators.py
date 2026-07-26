from __future__ import annotations

import numpy as np
import pandas as pd

REQUIRED_COLUMNS = ("open", "high", "low", "close", "volume", "quote_volume")


def validate_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    missing = [column for column in REQUIRED_COLUMNS if column not in df.columns]
    if missing:
        raise ValueError(f"missing OHLCV columns: {missing}")
    result = df.copy()
    for column in REQUIRED_COLUMNS:
        result[column] = pd.to_numeric(result[column], errors="coerce")
    return result


def rsi(close: pd.Series, length: int = 14) -> pd.Series:
    delta = close.diff()
    gains = delta.clip(lower=0)
    losses = -delta.clip(upper=0)
    avg_gain = gains.ewm(alpha=1 / length, min_periods=length, adjust=False).mean()
    avg_loss = losses.ewm(alpha=1 / length, min_periods=length, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def ema(series: pd.Series, length: int) -> pd.Series:
    return series.ewm(span=length, adjust=False, min_periods=length).mean()


def sma(series: pd.Series, length: int) -> pd.Series:
    return series.rolling(length, min_periods=length).mean()


def macd(
    close: pd.Series,
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> pd.DataFrame:
    macd_line = ema(close, fast) - ema(close, slow)
    signal_line = ema(macd_line, signal)
    histogram = macd_line - signal_line
    return pd.DataFrame(
        {
            "macd": macd_line,
            "macd_signal": signal_line,
            "macd_hist": histogram,
            "macd_hist_slope": histogram.diff(),
        },
        index=close.index,
    )


def bollinger(close: pd.Series, length: int = 20, std: float = 2.0) -> pd.DataFrame:
    middle = sma(close, length)
    deviation = close.rolling(length, min_periods=length).std(ddof=0)
    upper = middle + std * deviation
    lower = middle - std * deviation
    bandwidth = (upper - lower) / middle.replace(0, np.nan)
    return pd.DataFrame(
        {"bb_lower": lower, "bb_mid": middle, "bb_upper": upper, "bb_bandwidth": bandwidth},
        index=close.index,
    )


def atr(df: pd.DataFrame, length: int = 14) -> pd.Series:
    high = df["high"]
    low = df["low"]
    close = df["close"]
    previous_close = close.shift(1)
    true_range = pd.concat(
        [(high - low), (high - previous_close).abs(), (low - previous_close).abs()],
        axis=1,
    ).max(axis=1)
    return true_range.ewm(alpha=1 / length, min_periods=length, adjust=False).mean()


def vwap(df: pd.DataFrame) -> pd.Series:
    typical_price = (df["high"] + df["low"] + df["close"]) / 3
    volume = df["volume"].replace(0, np.nan)
    return (typical_price * volume).cumsum() / volume.cumsum()


def adx(df: pd.DataFrame, length: int = 14) -> pd.DataFrame:
    high = df["high"]
    low = df["low"]
    close = df["close"]
    up_move = high.diff()
    down_move = -low.diff()
    plus_dm = pd.Series(
        np.where((up_move > down_move) & (up_move > 0), up_move, 0.0),
        index=df.index,
    )
    minus_dm = pd.Series(
        np.where((down_move > up_move) & (down_move > 0), down_move, 0.0),
        index=df.index,
    )
    true_range = pd.concat(
        [(high - low), (high - close.shift(1)).abs(), (low - close.shift(1)).abs()],
        axis=1,
    ).max(axis=1)
    atr_value = true_range.ewm(alpha=1 / length, min_periods=length, adjust=False).mean()
    plus_di = 100 * plus_dm.ewm(alpha=1 / length, min_periods=length, adjust=False).mean()
    plus_di = plus_di / atr_value.replace(0, np.nan)
    minus_di = 100 * minus_dm.ewm(alpha=1 / length, min_periods=length, adjust=False).mean()
    minus_di = minus_di / atr_value.replace(0, np.nan)
    dx = ((plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)) * 100
    adx_value = dx.ewm(alpha=1 / length, min_periods=length, adjust=False).mean()
    return pd.DataFrame(
        {"adx": adx_value, "plus_di": plus_di, "minus_di": minus_di},
        index=df.index,
    )


def stochastic(
    df: pd.DataFrame,
    k_length: int = 14,
    k_smooth: int = 3,
    d_smooth: int = 3,
) -> pd.DataFrame:
    lowest_low = df["low"].rolling(k_length, min_periods=k_length).min()
    highest_high = df["high"].rolling(k_length, min_periods=k_length).max()
    raw_k = 100 * (df["close"] - lowest_low) / (highest_high - lowest_low).replace(0, np.nan)
    stoch_k = raw_k.rolling(k_smooth, min_periods=k_smooth).mean()
    stoch_d = stoch_k.rolling(d_smooth, min_periods=d_smooth).mean()
    return pd.DataFrame({"stoch_k": stoch_k, "stoch_d": stoch_d}, index=df.index)


def obv(df: pd.DataFrame) -> pd.Series:
    direction = np.sign(df["close"].diff()).fillna(0)
    return (direction * df["volume"]).cumsum()


def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    result = validate_ohlcv(df)
    close = result["close"]
    result["rsi_14"] = rsi(close, 14)
    result = result.join(macd(close, 12, 26, 9))
    for length in (20, 50, 200):
        result[f"ema_{length}"] = ema(close, length)
    for length in (50, 200):
        result[f"sma_{length}"] = sma(close, length)
    result = result.join(bollinger(close, 20, 2))
    result["atr_14"] = atr(result, 14)
    result["vwap"] = vwap(result)
    result = result.join(adx(result, 14))
    result = result.join(stochastic(result, 14, 3, 3))
    result["obv"] = obv(result)
    return result
