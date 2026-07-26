from __future__ import annotations

from tradingbot_aggregator.config import PaperSettings, RiskSettings
from tradingbot_aggregator.live_executor import make_client_order_id, market_slippage_ok
from tradingbot_aggregator.paper_engine import create_paper_order, simulate_fill
from tradingbot_aggregator.schemas import ExecutionPlan, MarketSnapshot


def plan(entry_type: str = "limit") -> ExecutionPlan:
    return ExecutionPlan(
        symbol="BTCUSDT",
        action="open",
        side="long",
        qty=1.0,
        entry_type=entry_type,  # type: ignore[arg-type]
        limit_price=101.0,
        stop_loss=95.0,
        take_profit=113.0,
        mode="paper",
        reason="fixture",
    )


def market() -> MarketSnapshot:
    return MarketSnapshot(symbol="BTCUSDT", best_bid=100, best_ask=101, atr=2)


def test_paper_limit_order_fills_when_marketable() -> None:
    order = create_paper_order(plan())
    fill = simulate_fill(order, market(), PaperSettings(), entry_type="limit")

    assert fill is not None
    assert fill.price == 101
    assert fill.fee > 0


def test_client_order_ids_are_unique() -> None:
    assert make_client_order_id() != make_client_order_id()


def test_market_slippage_guard_rejects_far_price() -> None:
    bad_plan = plan("market").model_copy(update={"limit_price": 90.0, "mode": "live"})

    assert market_slippage_ok(bad_plan, market(), RiskSettings()) is False
