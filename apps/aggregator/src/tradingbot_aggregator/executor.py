from __future__ import annotations

from tradingbot_aggregator.live_executor import LiveExecutor, LiveOrderResult
from tradingbot_aggregator.paper_engine import PaperEngine
from tradingbot_aggregator.schemas import (
    ExecutionPlan,
    Fill,
    MarketSnapshot,
    OrderIntent,
    TradingMode,
)


class OrderExecutor:
    def __init__(
        self,
        paper: PaperEngine,
        live: LiveExecutor,
        *,
        mode: TradingMode,
        dry_run: bool,
    ) -> None:
        self._paper = paper
        self._live = live
        self._mode: TradingMode = "paper" if dry_run else mode

    async def execute(
        self,
        plan: ExecutionPlan,
        market: MarketSnapshot,
    ) -> Fill | OrderIntent | LiveOrderResult:
        if self._mode == "paper":
            return await self._paper.submit(plan.model_copy(update={"mode": "paper"}), market)
        return await self._live.submit(plan.model_copy(update={"mode": "live"}), market)
