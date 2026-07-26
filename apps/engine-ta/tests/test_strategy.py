from __future__ import annotations

import numpy as np
import pandas as pd

from tradingbot_engine_ta.schemas import StrategySettings
from tradingbot_engine_ta.strategy import backtest, evaluate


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


def test_strategy_evaluate_outputs_signal_payload() -> None:
    frame = sample_frame()

    signal = evaluate(frame, exchange="binance", symbol="BTCUSDT", timeframe="1m")

    assert -1 <= signal.ta_signal <= 1
    assert 0 <= signal.ta_conf <= 1
    assert signal.side in {"buy", "sell", "hold"}
    assert "rsi_14" in signal.indicators
    assert "trend=" in signal.reason


def test_backtest_outputs_equity_curve() -> None:
    result = backtest(sample_frame(260))

    assert {"ts", "ta_signal", "side", "equity"}.issubset(result.columns)
    assert len(result) > 0


def test_fast_ma_profile_supports_ema200_long_only_filter() -> None:
    frame = sample_frame()
    settings = StrategySettings(
        profile="fast_ma",
        threshold_buy=0.4,
        threshold_sell=-0.4,
        filter_mode="ema200_long_only",
    )

    signal = evaluate(
        frame,
        exchange="binance",
        symbol="SOLUSDT",
        timeframe="1m",
        settings=settings,
    )

    assert signal.symbol == "SOLUSDT"
    assert signal.side in {"buy", "hold"}
    assert "profile=fast_ma" in signal.reason
    assert "ema_filter" in signal.indicators


def test_smart_aggressive_profile_blocks_low_quality_entry() -> None:
    frame = sample_frame()
    frame.loc[frame.index[-1], "close"] = frame["close"].iloc[-1] + 20
    settings = StrategySettings(
        profile="smart_aggressive",
        threshold_buy=0.12,
        threshold_sell=-0.12,
    )

    signal = evaluate(
        frame,
        exchange="binance",
        symbol="SOLUSDT",
        timeframe="1m",
        settings=settings,
    )

    assert signal.side == "hold"
    assert signal.ta_signal == 0
    assert "blocked=" in signal.reason
