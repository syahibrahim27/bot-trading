from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta

import pandas as pd

from tradingbot_backtester.config import BacktestConfig, DateRange
from tradingbot_backtester.runner import BacktestRunner
from tradingbot_backtester.schemas import StrategySignal


def sample_frame() -> pd.DataFrame:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    rows = []
    for index in range(12):
        close = 100 + index
        rows.append(
            {
                "ts": start + timedelta(minutes=5 * index),
                "exchange": "binance",
                "symbol": "BTCUSDT",
                "timeframe": "5m",
                "open": close - 0.5,
                "high": close + 2.0,
                "low": close - 2.0,
                "close": close,
                "volume": 1.0,
                "quote_volume": close,
            }
        )
    frame = pd.DataFrame(rows)
    return frame.set_index(pd.DatetimeIndex(frame["ts"], name="ts"))


def test_runner_golden_metrics_hash() -> None:
    frame = sample_frame()
    cfg = BacktestConfig(
        date_range=DateRange(
            start=frame.index[0].to_pydatetime(),
            end=frame.index[-1].to_pydatetime(),
        ),
        symbols=["BTCUSDT"],
        strategies_enabled=["ta"],
        threshold_buy=0.1,
        threshold_sell=-0.1,
        mode="signal_replay",
        report=False,
    )
    signal_ts = frame.index[1].to_pydatetime()
    result = BacktestRunner(
        cfg,
        frames={"BTCUSDT": frame},
        replay_signals={
            ("BTCUSDT", signal_ts): [
                StrategySignal(
                    ts=signal_ts,
                    strategy="ta",
                    symbol="BTCUSDT",
                    score=0.8,
                    confidence=1.0,
                    side="buy",
                )
            ]
        },
    ).run_with_frames({"BTCUSDT": frame})
    digest = hashlib.sha256(
        json.dumps(
            result.metrics,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()
    assert result.metrics["trade_count"] >= 1
    assert digest == "f774f1cac42008b1452ae7a2a8e2f3df3d2cb18509b28f6c0afe4a2a093ae9e3"
