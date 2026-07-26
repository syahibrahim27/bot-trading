from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from tradingbot_aggregator.config import PaperSettings
from tradingbot_aggregator.schemas import ExecutionPlan, Fill, MarketSnapshot, OrderIntent


def create_paper_order(plan: ExecutionPlan) -> OrderIntent:
    side: Literal["buy", "sell"] = "buy" if plan.side == "long" else "sell"
    return OrderIntent(
        client_order_id=uuid4().hex,
        symbol=plan.symbol,
        side=side,
        qty=plan.qty,
        price=plan.limit_price,
        mode="paper",
    )


def simulate_fill(
    order: OrderIntent,
    market: MarketSnapshot,
    settings: PaperSettings,
    *,
    entry_type: str,
) -> Fill | None:
    if order.side == "buy":
        marketable = entry_type == "market" or order.price >= market.best_ask
        fill_price = market.best_ask
    else:
        marketable = entry_type == "market" or order.price <= market.best_bid
        fill_price = market.best_bid
    if not marketable:
        return None
    fee_rate = settings.taker_fee if entry_type == "market" else settings.maker_fee
    fee = order.qty * fill_price * fee_rate
    return Fill(
        client_order_id=order.client_order_id,
        symbol=order.symbol,
        side=order.side,
        qty=order.qty,
        price=fill_price,
        fee=fee,
        mode="paper",
        ts=datetime.now(tz=UTC),
    )


class PaperEngine:
    def __init__(self, settings: PaperSettings) -> None:
        self._settings = settings
        self.pending_orders: dict[str, OrderIntent] = {}

    async def submit(self, plan: ExecutionPlan, market: MarketSnapshot) -> Fill | OrderIntent:
        order = create_paper_order(plan)
        fill = simulate_fill(order, market, self._settings, entry_type=plan.entry_type)
        if fill is not None:
            return fill
        self.pending_orders[order.client_order_id] = order
        return order
