from __future__ import annotations

import asyncio
from dataclasses import dataclass
from random import random
from typing import Literal, cast
from uuid import uuid4

from tradingbot_aggregator.config import RiskSettings
from tradingbot_aggregator.schemas import ExecutionPlan, MarketSnapshot, OrderIntent


@dataclass(frozen=True)
class LiveOrderResult:
    intent: OrderIntent
    ext_order_id: str | None
    status: str


def make_client_order_id(prefix: str = "tb") -> str:
    return f"{prefix}_{uuid4().hex}"


def market_slippage_ok(plan: ExecutionPlan, market: MarketSnapshot, settings: RiskSettings) -> bool:
    if plan.entry_type != "market":
        return True
    if plan.side == "long":
        return market.best_ask <= plan.limit_price * (1 + settings.market_slippage_guard_pct)
    return market.best_bid >= plan.limit_price * (1 - settings.market_slippage_guard_pct)


class LiveExecutor:
    def __init__(self, exchange: str, settings: RiskSettings) -> None:
        self._exchange = exchange
        self._settings = settings

    async def submit(self, plan: ExecutionPlan, market: MarketSnapshot) -> LiveOrderResult:
        if not market_slippage_ok(plan, market, self._settings):
            intent = self._intent(plan, status="rejected")
            return LiveOrderResult(intent=intent, ext_order_id=None, status="rejected")
        intent = self._intent(plan, status="pending")
        # Real ccxt submission is intentionally isolated here; DB persistence should happen
        # before this method is called by the repository-backed runtime.
        await self._retry_boundary()
        return LiveOrderResult(intent=intent, ext_order_id=None, status="pending")

    def _intent(self, plan: ExecutionPlan, *, status: str) -> OrderIntent:
        side: Literal["buy", "sell"] = "buy" if plan.side == "long" else "sell"
        return OrderIntent(
            client_order_id=make_client_order_id(),
            symbol=plan.symbol,
            side=side,
            qty=plan.qty,
            price=plan.limit_price,
            mode="live",
            status=cast(
                Literal["pending", "submitted", "filled", "cancelled", "rejected", "error"],
                status,
            ),
        )

    async def _retry_boundary(self) -> None:
        for attempt in range(3):
            try:
                return
            except TimeoutError:
                await asyncio.sleep((2**attempt) * 0.25 + random() * 0.1)
        return
