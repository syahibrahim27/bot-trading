from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from tradingbot_backtester.report import generate_report
from tradingbot_backtester.schemas import BacktestResult, DailyPnl, EquityPoint, Trade


def test_generate_report_writes_diagnostic_artifacts(tmp_path: Path) -> None:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    result = BacktestResult(
        run_id="test-run",
        config_snapshot={"threshold_buy": 0.4},
        equity_curve=[
            EquityPoint(ts=start, equity=10000, cash=10000, unrealized_pnl=0, positions=0),
            EquityPoint(
                ts=start + timedelta(minutes=5),
                equity=10010,
                cash=10010,
                unrealized_pnl=0,
                positions=0,
            ),
        ],
        trades=[
            Trade(
                symbol="BTCUSDT",
                side="long",
                qty=1,
                entry_ts=start,
                exit_ts=start + timedelta(minutes=5),
                entry_price=100,
                exit_price=110,
                gross_pnl=10,
                fees=1,
                net_pnl=9,
                return_pct=0.09,
                reason="take_profit",
            )
        ],
        daily_pnl=[DailyPnl(day=date(2026, 1, 1), equity=10010, pnl=10, trades=1)],
        metrics={"total_return": 0.001},
        contribution_breakdown={"ta": 1.0},
    )

    generate_report(result, tmp_path)

    run_dir = tmp_path / "test-run"
    assert (run_dir / "index.html").exists()
    assert (run_dir / "trades.csv").read_text(encoding="utf-8").startswith("symbol,side")
    assert (run_dir / "equity.csv").exists()
    assert (run_dir / "daily_pnl.csv").exists()
    side_breakdown = json.loads((run_dir / "side_breakdown.json").read_text(encoding="utf-8"))
    assert side_breakdown["BTCUSDT:long"]["net_pnl"] == 9
