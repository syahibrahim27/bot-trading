from __future__ import annotations

from math import exp, log1p, sqrt

import numpy as np
import pandas as pd

from tradingbot_backtester.schemas import EquityPoint, Trade

TIMEFRAME_MINUTES = {"1m": 1, "5m": 5, "15m": 15, "1h": 60}


def periods_per_year(timeframe: str) -> float:
    minutes = TIMEFRAME_MINUTES.get(timeframe, 5)
    return 252.0 * 24.0 * 60.0 / minutes


def equity_series(points: list[EquityPoint]) -> pd.Series:
    if not points:
        return pd.Series(dtype=float)
    return pd.Series([point.equity for point in points], index=[point.ts for point in points])


def returns_from_equity(equity: pd.Series) -> pd.Series:
    return equity.pct_change().replace([np.inf, -np.inf], np.nan).dropna()


def max_drawdown(equity: pd.Series) -> tuple[float, int]:
    if equity.empty:
        return 0.0, 0
    running_max = equity.cummax()
    drawdown = equity / running_max - 1.0
    max_dd = float(drawdown.min())
    longest = 0
    current = 0
    for value in drawdown:
        if value < 0:
            current += 1
            longest = max(longest, current)
        else:
            current = 0
    return max_dd, longest


def sharpe_ratio(returns: pd.Series, annualization: float) -> float:
    if returns.empty or float(returns.std(ddof=0)) == 0.0:
        return 0.0
    return float(returns.mean() / returns.std(ddof=0) * sqrt(annualization))


def sortino_ratio(returns: pd.Series, annualization: float) -> float:
    downside = returns[returns < 0]
    if returns.empty or downside.empty or float(downside.std(ddof=0)) == 0.0:
        return 0.0
    return float(returns.mean() / downside.std(ddof=0) * sqrt(annualization))


def cagr(equity: pd.Series, annualization: float) -> float:
    if len(equity) < 2:
        return 0.0
    total_return = float(equity.iloc[-1] / equity.iloc[0] - 1.0)
    if total_return <= -1.0:
        return -1.0
    years = max((len(equity) - 1) / annualization, 1e-12)
    exponent = min(log1p(total_return) / years, 50.0)
    return float(exp(exponent) - 1.0)


def trade_metrics(trades: list[Trade]) -> dict[str, float]:
    if not trades:
        return {
            "trade_count": 0.0,
            "win_rate": 0.0,
            "profit_factor": 0.0,
            "average_win": 0.0,
            "average_loss": 0.0,
            "expectancy": 0.0,
            "avg_hold_minutes": 0.0,
        }
    pnls = np.array([trade.net_pnl for trade in trades], dtype=float)
    wins = pnls[pnls > 0]
    losses = pnls[pnls < 0]
    gross_profit = float(wins.sum())
    gross_loss = abs(float(losses.sum()))
    return {
        "trade_count": float(len(trades)),
        "win_rate": float(len(wins) / len(trades)),
        "profit_factor": gross_profit / gross_loss if gross_loss > 0 else gross_profit,
        "average_win": float(wins.mean()) if len(wins) else 0.0,
        "average_loss": float(losses.mean()) if len(losses) else 0.0,
        "expectancy": float(pnls.mean()),
        "avg_hold_minutes": float(np.mean([trade.hold_minutes for trade in trades])),
    }


def per_symbol_pnl(trades: list[Trade]) -> dict[str, float]:
    result: dict[str, float] = {}
    for trade in trades:
        result[trade.symbol] = result.get(trade.symbol, 0.0) + trade.net_pnl
    return result


def rolling_sharpe_30d(equity: pd.Series, timeframe: str) -> float:
    returns = returns_from_equity(equity)
    if returns.empty:
        return 0.0
    window = max(int((30 * 24 * 60) / TIMEFRAME_MINUTES.get(timeframe, 5)), 2)
    rolling = returns.rolling(window).mean() / returns.rolling(window).std(ddof=0)
    latest = rolling.dropna()
    if latest.empty:
        return 0.0
    return float(latest.iloc[-1] * sqrt(periods_per_year(timeframe)))


def compute_metrics(
    points: list[EquityPoint],
    trades: list[Trade],
    timeframe: str,
) -> dict[str, float]:
    equity = equity_series(points)
    if equity.empty:
        base = {
            "total_return": 0.0,
            "cagr": 0.0,
            "sharpe": 0.0,
            "sortino": 0.0,
            "max_drawdown": 0.0,
            "drawdown_duration": 0.0,
            "calmar": 0.0,
            "rolling_sharpe_30d": 0.0,
        }
    else:
        annualization = periods_per_year(timeframe)
        returns = returns_from_equity(equity)
        dd, dd_duration = max_drawdown(equity)
        cagr_value = cagr(equity, annualization)
        base = {
            "total_return": float(equity.iloc[-1] / equity.iloc[0] - 1.0),
            "cagr": cagr_value,
            "sharpe": sharpe_ratio(returns, annualization),
            "sortino": sortino_ratio(returns, annualization),
            "max_drawdown": dd,
            "drawdown_duration": float(dd_duration),
            "calmar": cagr_value / abs(dd) if dd < 0 else 0.0,
            "rolling_sharpe_30d": rolling_sharpe_30d(equity, timeframe),
        }
    return {**base, **trade_metrics(trades)}
