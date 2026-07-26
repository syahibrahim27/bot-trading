from __future__ import annotations

from tradingbot_aggregator.position_tracker import (
    adaptive_stop_loss,
    exit_reason,
    protection_prices,
    unrealized_pnl,
)
from tradingbot_aggregator.schemas import PositionState


def test_unrealized_pnl_for_long_and_short() -> None:
    long = PositionState(
        symbol="SOLUSDT",
        side="long",
        qty=2,
        avg_entry=100,
        current_price=105,
    )
    short = long.model_copy(update={"side": "short"})

    assert unrealized_pnl(long, 105) == 10
    assert unrealized_pnl(short, 95) == 10


def test_exit_reason_long_stop_and_take_profit() -> None:
    assert (
        exit_reason(side="long", mark_price=94, stop_loss=95, take_profit=110)
        == "stop_loss"
    )
    assert (
        exit_reason(side="long", mark_price=111, stop_loss=95, take_profit=110)
        == "take_profit"
    )


def test_exit_reason_short_stop_and_take_profit() -> None:
    assert (
        exit_reason(side="short", mark_price=106, stop_loss=105, take_profit=90)
        == "stop_loss"
    )
    assert (
        exit_reason(side="short", mark_price=89, stop_loss=105, take_profit=90)
        == "take_profit"
    )


def test_protection_prices_for_short_are_inverted() -> None:
    stop_loss, take_profit = protection_prices(
        entry=100,
        atr=2,
        side="short",
        atr_multiplier=1.5,
        take_profit_r_multiple=2,
    )

    assert stop_loss == 103
    assert take_profit == 94


def test_adaptive_stop_moves_long_to_breakeven_and_trails() -> None:
    stop = adaptive_stop_loss(
        side="long",
        entry=100,
        mark_price=106,
        atr=2,
        current_stop_loss=95,
        initial_risk=5,
        breakeven_trigger_r=0.7,
        breakeven_buffer_atr=0.05,
        trailing_stop_enabled=True,
        trailing_stop_activation_r=1.0,
        trailing_stop_atr_multiplier=1.0,
    )

    assert stop == 104


def test_adaptive_stop_moves_short_to_breakeven_and_trails() -> None:
    stop = adaptive_stop_loss(
        side="short",
        entry=100,
        mark_price=94,
        atr=2,
        current_stop_loss=105,
        initial_risk=5,
        breakeven_trigger_r=0.7,
        breakeven_buffer_atr=0.05,
        trailing_stop_enabled=True,
        trailing_stop_activation_r=1.0,
        trailing_stop_atr_multiplier=1.0,
    )

    assert stop == 96
