from __future__ import annotations

import asyncio
import csv
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from html import escape
from pathlib import Path
from typing import Annotated, cast

import pandas as pd
import typer

from tradingbot_backtester.backfill import fetch_binance_klines, insert_candles, synthetic_candles
from tradingbot_backtester.config import BacktestConfig, DateRange, load_config
from tradingbot_backtester.data_loader import CandleDataLoader, create_engine
from tradingbot_backtester.runner import BacktestRunner
from tradingbot_backtester.schemas import CompareRow, Timeframe, ensure_utc

app = typer.Typer(help="Trading bot deterministic backtester.")


@dataclass(frozen=True)
class WalkForwardWindow:
    index: int
    train_start: datetime
    train_end: datetime
    test_start: datetime
    test_end: datetime


@app.command()
def run(
    config: Annotated[Path, typer.Option("--config", "-c", exists=True)],
    walk_forward: Annotated[
        bool,
        typer.Option("--walk-forward", help="Run rolling train/test windows."),
    ] = False,
    train_days: Annotated[
        int,
        typer.Option("--train-days", min=1, help="Training window length for walk-forward."),
    ] = 30,
    test_days: Annotated[
        int,
        typer.Option("--test-days", min=1, help="Test window length for walk-forward."),
    ] = 14,
) -> None:
    """Run one backtest from a YAML or JSON config."""

    async def _run() -> None:
        bt_config = load_config(config)
        if walk_forward:
            summary = await run_walk_forward(bt_config, train_days=train_days, test_days=test_days)
            typer.echo(json.dumps(summary, indent=2))
            return
        result = await BacktestRunner(bt_config).run()
        typer.echo(
            json.dumps(
                {
                    "run_id": result.run_id,
                    "report_path": result.report_path,
                    "metrics": result.metrics,
                },
                indent=2,
            )
        )

    asyncio.run(_run())


async def run_walk_forward(
    config: BacktestConfig,
    *,
    train_days: int,
    test_days: int,
) -> dict[str, object]:
    if config.database_url is None:
        raise typer.BadParameter("database_url is required")
    windows = build_walk_forward_windows(
        config.date_range.start,
        config.date_range.end,
        train_days=train_days,
        test_days=test_days,
    )
    if not windows:
        raise typer.BadParameter("date range is too short for the requested walk-forward windows")

    loader = CandleDataLoader(create_engine(config.database_url))
    try:
        frames = await loader.load_candles(
            exchange=config.exchange,
            symbols=config.symbols,
            timeframe=config.timeframe,
            start=config.date_range.start,
            end=config.date_range.end,
        )
    finally:
        await loader.close()

    walk_dir = config.output_dir / "walk_forward"
    walk_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, object]] = []
    for window in windows:
        test_frames = slice_frames(frames, window.test_start, window.test_end)
        if not test_frames:
            typer.echo(f"[{window.index}/{len(windows)}] skipped: no candles in test window")
            continue
        variant = config.model_copy(
            update={
                "date_range": DateRange(start=window.test_start, end=window.test_end),
                "output_dir": walk_dir,
            }
        )
        typer.echo(
            f"[{window.index}/{len(windows)}] train={window.train_start.date()}.."
            f"{window.train_end.date()} test={window.test_start.date()}..{window.test_end.date()}"
        )
        result = BacktestRunner(variant, frames=test_frames).run_with_frames(test_frames)
        report_path = ""
        if variant.report:
            from tradingbot_backtester.report import generate_report

            report_path = str(generate_report(result, variant.output_dir))
        rows.append(
            {
                "window": window.index,
                "train_start": window.train_start.isoformat(),
                "train_end": window.train_end.isoformat(),
                "test_start": window.test_start.isoformat(),
                "test_end": window.test_end.isoformat(),
                "run_id": result.run_id,
                "total_return": result.metrics["total_return"],
                "sharpe": result.metrics["sharpe"],
                "max_drawdown": result.metrics["max_drawdown"],
                "profit_factor": result.metrics["profit_factor"],
                "trade_count": result.metrics["trade_count"],
                "win_rate": result.metrics["win_rate"],
                "report_path": report_path,
            }
        )

    if not rows:
        raise typer.BadParameter("walk-forward produced no runnable test windows")

    summary = summarize_walk_forward(rows)
    csv_path = walk_dir / "summary.csv"
    html_path = walk_dir / "index.html"
    json_path = walk_dir / "summary.json"
    write_walk_forward_csv(csv_path, rows)
    write_walk_forward_index(html_path, rows, summary)
    json_path.write_text(
        json.dumps({"summary": summary, "windows": rows}, indent=2),
        encoding="utf-8",
    )
    return {
        "walk_forward_dir": str(walk_dir),
        "summary_csv": str(csv_path),
        "summary_report": str(html_path),
        "summary": summary,
    }


@app.command()
def compare(
    runs: Annotated[
        str,
        typer.Option("--runs", help="Comma-separated run ids or report directories."),
    ],
) -> None:
    """Produce a compact comparison table from reports/{run_id}/metrics.json files."""
    rows: list[CompareRow] = []
    for item in [part.strip() for part in runs.split(",") if part.strip()]:
        run_dir = Path(item)
        if not run_dir.exists():
            run_dir = Path("reports") / item
        metrics_path = run_dir / "metrics.json"
        metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
        rows.append(
            CompareRow(
                run_id=run_dir.name,
                total_return=float(metrics.get("total_return", 0.0)),
                sharpe=float(metrics.get("sharpe", 0.0)),
                max_drawdown=float(metrics.get("max_drawdown", 0.0)),
                trade_count=int(metrics.get("trade_count", 0.0)),
                win_rate=float(metrics.get("win_rate", 0.0)),
            )
        )
    typer.echo("run_id,total_return,sharpe,max_drawdown,trade_count,win_rate")
    for row in rows:
        typer.echo(
            f"{row.run_id},{row.total_return:.6f},{row.sharpe:.6f},"
            f"{row.max_drawdown:.6f},{row.trade_count},{row.win_rate:.6f}"
        )


@app.command()
def backfill_binance(config: Annotated[Path, typer.Option("--config", "-c", exists=True)]) -> None:
    """Fetch Binance OHLCV for the config symbol/timeframe/date range into TimescaleDB."""

    async def _run() -> None:
        bt_config = load_config(config)
        if bt_config.database_url is None:
            raise typer.BadParameter("database_url is required")
        total = 0
        for symbol in bt_config.symbols:
            rows = fetch_binance_klines(
                symbol=symbol,
                timeframe=bt_config.timeframe,
                start=bt_config.date_range.start,
                end=bt_config.date_range.end,
            )
            total += await insert_candles(bt_config.database_url, rows)
            typer.echo(f"{symbol}: inserted/updated {len(rows)} candles")
        typer.echo(f"done: {total} candles")

    asyncio.run(_run())


@app.command()
def seed_demo(
    database_url: Annotated[str, typer.Option("--database-url")],
    symbol: Annotated[str, typer.Option("--symbol")] = "BTCUSDT",
    timeframe: Annotated[Timeframe, typer.Option("--timeframe")] = "5m",
    start: Annotated[str, typer.Option("--start")] = "2026-01-01T00:00:00+00:00",
    count: Annotated[int, typer.Option("--count", min=10)] = 500,
) -> None:
    """Insert deterministic synthetic candles for local smoke tests."""

    async def _run() -> None:
        rows = synthetic_candles(
            symbol=symbol,
            timeframe=timeframe,
            start=ensure_utc(datetime.fromisoformat(start.replace("Z", "+00:00"))),
            count=count,
        )
        inserted = await insert_candles(database_url, rows)
        typer.echo(f"done: inserted/updated {inserted} synthetic candles")

    asyncio.run(_run())


@app.command()
def grid_search(
    config: Annotated[Path, typer.Option("--config", "-c", exists=True)],
    thresholds: Annotated[
        str,
        typer.Option(help="Comma-separated absolute threshold values, e.g. 0.30,0.35,0.40"),
    ] = "0.30,0.35,0.40",
    risks: Annotated[
        str,
        typer.Option(help="Comma-separated risk_per_trade_pct values, e.g. 0.003,0.005"),
    ] = "0.003,0.005",
    output: Annotated[Path, typer.Option("--output", "-o")] = Path("reports/grid_search.csv"),
) -> None:
    """Run a focused tuning grid around a base config and write a ranked CSV."""

    async def _run() -> None:
        base_config = load_config(config)
        if base_config.database_url is None:
            raise typer.BadParameter("database_url is required")
        threshold_values = parse_float_csv(thresholds)
        risk_values = parse_float_csv(risks)
        loader = CandleDataLoader(create_engine(base_config.database_url))
        try:
            frames = await loader.load_candles(
                exchange=base_config.exchange,
                symbols=base_config.symbols,
                timeframe=base_config.timeframe,
                start=base_config.date_range.start,
                end=base_config.date_range.end,
            )
        finally:
            await loader.close()

        output.parent.mkdir(parents=True, exist_ok=True)
        rows: list[dict[str, object]] = []
        total = len(threshold_values) * len(risk_values)
        index = 0
        for threshold in threshold_values:
            for risk in risk_values:
                index += 1
                risk_params = base_config.risk_params.model_copy(
                    update={"risk_per_trade_pct": risk}
                )
                variant = base_config.model_copy(
                    update={
                        "threshold_buy": threshold,
                        "threshold_sell": -threshold,
                        "risk_params": risk_params,
                    }
                )
                typer.echo(
                    f"[{index}/{total}] threshold={threshold:.4f} risk={risk:.4f}"
                )
                result = BacktestRunner(variant, frames=frames).run_with_frames(frames)
                report_path = None
                if variant.report:
                    from tradingbot_backtester.report import generate_report

                    report_path = generate_report(result, variant.output_dir)
                rows.append(
                    {
                        "run_id": result.run_id,
                        "threshold": threshold,
                        "risk_per_trade_pct": risk,
                        "total_return": result.metrics["total_return"],
                        "sharpe": result.metrics["sharpe"],
                        "max_drawdown": result.metrics["max_drawdown"],
                        "profit_factor": result.metrics["profit_factor"],
                        "trade_count": result.metrics["trade_count"],
                        "win_rate": result.metrics["win_rate"],
                        "score": grid_score(result.metrics),
                        "report_path": str(report_path) if report_path else "",
                    }
                )
        rows.sort(key=lambda row: cast(float, row["score"]), reverse=True)
        write_grid_csv(output, rows)
        typer.echo(f"done: {len(rows)} runs -> {output}")
        typer.echo("top 5:")
        for row in rows[:5]:
            typer.echo(
                f"{row['run_id']} score={cast(float, row['score']):.4f} "
                f"return={cast(float, row['total_return']):.4f} "
                f"dd={cast(float, row['max_drawdown']):.4f} "
                f"pf={cast(float, row['profit_factor']):.4f} "
                f"threshold={cast(float, row['threshold']):.4f} "
                f"risk={cast(float, row['risk_per_trade_pct']):.4f}"
            )

    asyncio.run(_run())


def parse_float_csv(value: str) -> list[float]:
    parsed = [float(item.strip()) for item in value.split(",") if item.strip()]
    if not parsed:
        raise typer.BadParameter("at least one numeric value is required")
    return parsed


def grid_score(metrics: dict[str, float]) -> float:
    total_return = metrics["total_return"]
    max_drawdown = abs(metrics["max_drawdown"])
    profit_factor = metrics["profit_factor"]
    sharpe = metrics["sharpe"]
    return (total_return * 2.0) + (profit_factor - 1.0) + (sharpe * 0.10) - max_drawdown


def write_grid_csv(path: Path, rows: list[dict[str, object]]) -> None:
    fieldnames = [
        "run_id",
        "threshold",
        "risk_per_trade_pct",
        "total_return",
        "sharpe",
        "max_drawdown",
        "profit_factor",
        "trade_count",
        "win_rate",
        "score",
        "report_path",
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def build_walk_forward_windows(
    start: datetime,
    end: datetime,
    *,
    train_days: int,
    test_days: int,
) -> list[WalkForwardWindow]:
    windows: list[WalkForwardWindow] = []
    train_delta = timedelta(days=train_days)
    test_delta = timedelta(days=test_days)
    train_start = ensure_utc(start)
    final_end = ensure_utc(end)
    index = 1
    while train_start + train_delta < final_end:
        train_end = train_start + train_delta
        test_start = train_end
        test_end = min(test_start + test_delta, final_end)
        if test_start >= test_end:
            break
        windows.append(
            WalkForwardWindow(
                index=index,
                train_start=train_start,
                train_end=train_end,
                test_start=test_start,
                test_end=test_end,
            )
        )
        train_start = test_start
        index += 1
    return windows


def slice_frames(
    frames: dict[str, pd.DataFrame],
    start: datetime,
    end: datetime,
) -> dict[str, pd.DataFrame]:
    sliced: dict[str, pd.DataFrame] = {}
    for symbol, frame in frames.items():
        selected = frame.loc[(frame.index >= start) & (frame.index <= end)].copy()
        if not selected.empty:
            sliced[symbol] = selected
    return sliced


def summarize_walk_forward(rows: list[dict[str, object]]) -> dict[str, float]:
    returns = [cast(float, row["total_return"]) for row in rows]
    sharpes = [cast(float, row["sharpe"]) for row in rows]
    drawdowns = [cast(float, row["max_drawdown"]) for row in rows]
    profit_factors = [cast(float, row["profit_factor"]) for row in rows]
    trade_counts = [cast(float, row["trade_count"]) for row in rows]
    compounded = 1.0
    for value in returns:
        compounded *= 1.0 + value
    return {
        "windows": float(len(rows)),
        "compounded_return": compounded - 1.0,
        "average_return": sum(returns) / len(returns),
        "average_sharpe": sum(sharpes) / len(sharpes),
        "worst_drawdown": min(drawdowns),
        "average_profit_factor": sum(profit_factors) / len(profit_factors),
        "total_trades": sum(trade_counts),
        "positive_windows": float(sum(1 for value in returns if value > 0)),
    }


def write_walk_forward_csv(path: Path, rows: list[dict[str, object]]) -> None:
    fieldnames = [
        "window",
        "train_start",
        "train_end",
        "test_start",
        "test_end",
        "run_id",
        "total_return",
        "sharpe",
        "max_drawdown",
        "profit_factor",
        "trade_count",
        "win_rate",
        "report_path",
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_walk_forward_index(
    path: Path,
    rows: list[dict[str, object]],
    summary: dict[str, float],
) -> None:
    row_html = "\n".join(
        "<tr>"
        f"<td>{int(cast(int, row['window']))}</td>"
        f"<td>{escape(str(row['test_start']))}</td>"
        f"<td>{escape(str(row['test_end']))}</td>"
        f"<td>{cast(float, row['total_return']):.2%}</td>"
        f"<td>{cast(float, row['sharpe']):.2f}</td>"
        f"<td>{cast(float, row['max_drawdown']):.2%}</td>"
        f"<td>{cast(float, row['profit_factor']):.2f}</td>"
        f"<td>{cast(float, row['trade_count']):.0f}</td>"
        f"<td><a href=\"{escape(str(row['report_path']))}\">report</a></td>"
        "</tr>"
        for row in rows
    )
    summary_html = "\n".join(
        f"<li><strong>{escape(key)}</strong>: {value:.6f}</li>"
        for key, value in summary.items()
    )
    path.write_text(
        f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Walk-forward Summary</title>
  <style>
    body {{ font-family: Arial, sans-serif; margin: 32px; color: #17202a; }}
    table {{ border-collapse: collapse; width: 100%; margin-top: 20px; }}
    th, td {{ border-bottom: 1px solid #d8dee4; padding: 8px; text-align: right; }}
    th:first-child, td:first-child, th:nth-child(2), td:nth-child(2),
    th:nth-child(3), td:nth-child(3) {{ text-align: left; }}
  </style>
</head>
<body>
  <h1>Walk-forward Summary</h1>
  <ul>{summary_html}</ul>
  <table>
    <thead>
      <tr>
        <th>Window</th><th>Test start</th><th>Test end</th><th>Return</th>
        <th>Sharpe</th><th>Max DD</th><th>PF</th><th>Trades</th><th>Report</th>
      </tr>
    </thead>
    <tbody>{row_html}</tbody>
  </table>
</body>
</html>
""",
        encoding="utf-8",
    )


if __name__ == "__main__":
    app()
