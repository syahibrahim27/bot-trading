from __future__ import annotations

import json
from pathlib import Path
from typing import cast

import pandas as pd
import plotly.graph_objects as go
from jinja2 import Template

from tradingbot_backtester.metrics import equity_series, max_drawdown, per_symbol_pnl
from tradingbot_backtester.schemas import BacktestResult

TEMPLATE = Template(
    """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Backtest {{ result.run_id }}</title>
  <style>
    body { font-family: Inter, Arial, sans-serif; margin: 24px; color: #17202a; }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; }
    .metric { border: 1px solid #d8dee4; border-radius: 6px; padding: 12px; }
    .metric b { display: block; font-size: 13px; color: #57606a; }
    table { border-collapse: collapse; width: 100%; font-size: 13px; }
    th, td { border-bottom: 1px solid #d8dee4; padding: 8px; text-align: right; }
    th:first-child, td:first-child { text-align: left; }
    pre { background: #f6f8fa; padding: 12px; overflow: auto; border-radius: 6px; }
  </style>
</head>
<body>
  <h1>Backtest {{ result.run_id }}</h1>
  <div class="grid">
  {% for key, value in result.metrics.items() %}
    <div class="metric"><b>{{ key }}</b>{{ "%.6f"|format(value) }}</div>
  {% endfor %}
  </div>
  <h2>Equity Curve</h2>
  {{ equity_chart | safe }}
  <h2>Drawdown</h2>
  {{ drawdown_chart | safe }}
  <h2>Per-symbol PnL</h2>
  {{ pnl_chart | safe }}
  <h2>Trades</h2>
  <table>
    <thead>
      <tr>
        <th>Symbol</th><th>Side</th><th>Entry</th>
        <th>Exit</th><th>Net PnL</th><th>Reason</th>
      </tr>
    </thead>
    <tbody>
    {% for trade in result.trades %}
      <tr>
        <td>{{ trade.symbol }}</td><td>{{ trade.side }}</td>
        <td>{{ "%.4f"|format(trade.entry_price) }}</td>
        <td>{{ "%.4f"|format(trade.exit_price) }}</td>
        <td>{{ "%.4f"|format(trade.net_pnl) }}</td><td>{{ trade.reason }}</td>
      </tr>
    {% endfor %}
    </tbody>
  </table>
  <h2>Signal Contribution Breakdown</h2>
  <pre>{{ contributions }}</pre>
  <h2>Configuration Snapshot</h2>
  <pre>{{ config }}</pre>
</body>
</html>
"""
)


def generate_report(result: BacktestResult, output_dir: Path) -> Path:
    run_dir = output_dir / result.run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    equity = equity_series(result.equity_curve)
    equity_chart = _equity_chart(equity)
    drawdown_chart = _drawdown_chart(equity)
    pnl_chart = _pnl_chart(per_symbol_pnl(result.trades))
    html = TEMPLATE.render(
        result=result,
        equity_chart=equity_chart,
        drawdown_chart=drawdown_chart,
        pnl_chart=pnl_chart,
        contributions=json.dumps(result.contribution_breakdown, indent=2, sort_keys=True),
        config=json.dumps(result.config_snapshot, indent=2, sort_keys=True),
    )
    path = run_dir / "index.html"
    path.write_text(html, encoding="utf-8")
    (run_dir / "metrics.json").write_text(
        json.dumps(result.metrics, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    write_csv_artifacts(result, run_dir)
    return path


def write_csv_artifacts(result: BacktestResult, run_dir: Path) -> None:
    pd.DataFrame([point.model_dump(mode="json") for point in result.equity_curve]).to_csv(
        run_dir / "equity.csv",
        index=False,
    )
    pd.DataFrame([trade.model_dump(mode="json") for trade in result.trades]).to_csv(
        run_dir / "trades.csv",
        index=False,
    )
    pd.DataFrame([item.model_dump(mode="json") for item in result.daily_pnl]).to_csv(
        run_dir / "daily_pnl.csv",
        index=False,
    )
    (run_dir / "side_breakdown.json").write_text(
        json.dumps(side_breakdown(result), indent=2, sort_keys=True),
        encoding="utf-8",
    )


def side_breakdown(result: BacktestResult) -> dict[str, dict[str, float]]:
    breakdown: dict[str, dict[str, float]] = {}
    for trade in result.trades:
        key = f"{trade.symbol}:{trade.side}"
        item = breakdown.setdefault(
            key,
            {"trades": 0.0, "net_pnl": 0.0, "wins": 0.0, "losses": 0.0},
        )
        item["trades"] += 1.0
        item["net_pnl"] += trade.net_pnl
        if trade.net_pnl > 0:
            item["wins"] += 1.0
        elif trade.net_pnl < 0:
            item["losses"] += 1.0
    for item in breakdown.values():
        item["win_rate"] = item["wins"] / item["trades"] if item["trades"] else 0.0
    return breakdown


def _equity_chart(equity: pd.Series) -> str:
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=equity.index, y=equity.values, mode="lines", name="Equity"))
    fig.update_layout(height=360, margin={"l": 40, "r": 20, "t": 20, "b": 40})
    return cast(str, fig.to_html(full_html=False, include_plotlyjs="cdn"))


def _drawdown_chart(equity: pd.Series) -> str:
    if equity.empty:
        drawdown = equity
    else:
        running_max = equity.cummax()
        drawdown = equity / running_max - 1.0
    _, _duration = max_drawdown(equity)
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=drawdown.index, y=drawdown.values, fill="tozeroy", name="Drawdown"))
    fig.update_layout(height=300, margin={"l": 40, "r": 20, "t": 20, "b": 40})
    return cast(str, fig.to_html(full_html=False, include_plotlyjs=False))


def _pnl_chart(pnl: dict[str, float]) -> str:
    fig = go.Figure()
    fig.add_trace(go.Bar(x=list(pnl.keys()), y=list(pnl.values()), name="PnL"))
    fig.update_layout(height=320, margin={"l": 40, "r": 20, "t": 20, "b": 40})
    return cast(str, fig.to_html(full_html=False, include_plotlyjs=False))
