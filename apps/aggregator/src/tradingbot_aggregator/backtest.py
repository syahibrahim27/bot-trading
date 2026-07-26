from __future__ import annotations

from dataclasses import dataclass, field

from tradingbot_aggregator.config import RiskSettings
from tradingbot_aggregator.paper_engine import PaperEngine
from tradingbot_aggregator.risk_manager import evaluate_risk
from tradingbot_aggregator.schemas import FinalSignal, MarketSnapshot, PortfolioState


@dataclass
class BacktestReport:
    starting_equity: float
    ending_equity: float
    trades: int
    rejections: dict[str, int] = field(default_factory=dict)


async def run_backtest(
    signals: list[FinalSignal],
    markets: dict[str, MarketSnapshot],
    *,
    risk: RiskSettings,
    paper: PaperEngine,
) -> BacktestReport:
    portfolio = PortfolioState(
        equity=risk.initial_equity,
        open_day_equity=risk.initial_equity,
        all_time_high_equity=risk.initial_equity,
    )
    trades = 0
    rejections: dict[str, int] = {}
    for signal in signals:
        market = markets[signal.symbol]
        decision = evaluate_risk(
            signal,
            portfolio,
            market,
            risk,
            mode="paper",
            kill_switch_active=False,
        )
        if decision.rejection is not None:
            rejections[decision.rejection.reason] = rejections.get(decision.rejection.reason, 0) + 1
            continue
        if decision.plan is None:
            continue
        result = await paper.submit(decision.plan, market)
        trades += 1 if hasattr(result, "client_order_id") else 0
    return BacktestReport(
        starting_equity=risk.initial_equity,
        ending_equity=portfolio.equity,
        trades=trades,
        rejections=rejections,
    )
