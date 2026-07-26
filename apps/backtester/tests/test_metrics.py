from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pandas as pd
import pytest

from tradingbot_backtester.metrics import compute_metrics, max_drawdown, sharpe_ratio
from tradingbot_backtester.schemas import EquityPoint, Trade


def points(values: list[float]) -> list[EquityPoint]:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    return [
        EquityPoint(
            ts=start + timedelta(minutes=5 * index),
            equity=value,
            cash=value,
            unrealized_pnl=0.0,
            positions=0,
        )
        for index, value in enumerate(values)
    ]


def test_max_drawdown_and_duration() -> None:
    equity = pd.Series([100.0, 120.0, 90.0, 95.0, 130.0])
    drawdown, duration = max_drawdown(equity)
    assert drawdown == pytest.approx(-0.25)
    assert duration == 2


def test_metrics_trade_statistics() -> None:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    trades = [
        Trade(
            symbol="BTCUSDT",
            side="long",
            qty=1,
            entry_ts=start,
            exit_ts=start + timedelta(minutes=10),
            entry_price=100,
            exit_price=110,
            gross_pnl=10,
            fees=1,
            net_pnl=9,
            return_pct=0.09,
            reason="tp",
        ),
        Trade(
            symbol="BTCUSDT",
            side="long",
            qty=1,
            entry_ts=start,
            exit_ts=start + timedelta(minutes=20),
            entry_price=100,
            exit_price=95,
            gross_pnl=-5,
            fees=1,
            net_pnl=-6,
            return_pct=-0.06,
            reason="sl",
        ),
    ]
    metrics = compute_metrics(points([100.0, 104.0, 103.0]), trades, "5m")
    assert metrics["trade_count"] == 2
    assert metrics["win_rate"] == pytest.approx(0.5)
    assert metrics["profit_factor"] == pytest.approx(1.5)
    assert sharpe_ratio(pd.Series([0.01, 0.02, -0.01]), 10) != 0.0
