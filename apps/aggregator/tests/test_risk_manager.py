from __future__ import annotations

from datetime import UTC, datetime

import pytest

from tradingbot_aggregator.config import RiskSettings
from tradingbot_aggregator.risk_manager import evaluate_risk, position_size
from tradingbot_aggregator.schemas import FinalSignal, MarketSnapshot, PortfolioState, PositionState


def signal(side: str = "buy", score: float = 0.8) -> FinalSignal:
    return FinalSignal(
        ts=datetime.now(tz=UTC),
        symbol="BTCUSDT",
        side=side,  # type: ignore[arg-type]
        final_score=score,
        confidence=0.8,
        contributors={"ta": score, "ml": 0.0, "arb": 0.0, "sentiment": 0.0},
        reason="fixture",
    )


def portfolio(**kwargs: object) -> PortfolioState:
    defaults: dict[str, object] = {
        "equity": 10_000.0,
        "open_day_equity": 10_000.0,
        "all_time_high_equity": 10_000.0,
        "positions": [],
        "recent_trade_pnls": [],
    }
    defaults.update(kwargs)
    return PortfolioState.model_validate(defaults)


def market(spread: float = 10.0) -> MarketSnapshot:
    return MarketSnapshot(
        symbol="BTCUSDT",
        best_bid=100.0,
        best_ask=100.0 + spread,
        atr=2.0,
        lot_size=0.01,
    )


def test_position_size_fixed_fractional() -> None:
    qty = position_size(
        equity=10_000,
        risk_pct=0.01,
        entry=100,
        stop_loss=95,
        lot_size=0.01,
    )

    assert qty == pytest.approx(20.0)


def test_rejects_kill_switch() -> None:
    decision = evaluate_risk(
        signal(),
        portfolio(),
        market(spread=0.2),
        RiskSettings(),
        mode="paper",
        kill_switch_active=True,
    )

    assert decision.rejection is not None
    assert decision.rejection.reason == "kill_switch"


def test_rejects_leverage_above_configured_cap() -> None:
    decision = evaluate_risk(
        signal(),
        portfolio(),
        market(spread=0.2),
        RiskSettings(leverage=5.0, max_leverage=3.0),
        mode="paper",
        kill_switch_active=False,
    )

    assert decision.rejection is not None
    assert decision.rejection.reason == "leverage_too_high"


def test_rejects_max_drawdown() -> None:
    decision = evaluate_risk(
        signal(),
        portfolio(equity=9_500.0, open_day_equity=9_500.0, all_time_high_equity=11_000.0),
        market(spread=0.2),
        RiskSettings(),
        mode="paper",
        kill_switch_active=False,
    )

    assert decision.rejection is not None
    assert decision.rejection.reason == "max_drawdown"


def test_rejects_wide_spread() -> None:
    decision = evaluate_risk(
        signal(),
        portfolio(),
        market(spread=2.0),
        RiskSettings(slippage_spread_pct=0.005),
        mode="paper",
        kill_switch_active=False,
    )

    assert decision.rejection is not None
    assert decision.rejection.reason == "spread_too_wide"


def test_rejects_second_correlated_crypto_position() -> None:
    decision = evaluate_risk(
        signal(),
        portfolio(
            positions=[
                PositionState(
                    symbol="SOLUSDT",
                    side="long",
                    qty=1.0,
                    avg_entry=100,
                    current_price=100,
                )
            ]
        ),
        market(spread=0.2),
        RiskSettings(
            max_concurrent_positions=5,
            max_correlated_positions=1,
            correlated_symbols=["BTCUSDT", "ETHUSDT", "SOLUSDT"],
        ),
        mode="paper",
        kill_switch_active=False,
    )

    assert decision.rejection is not None
    assert decision.rejection.reason == "max_correlated_positions"


def test_opposite_signal_closes_or_reverses_existing_position() -> None:
    decision = evaluate_risk(
        signal("sell", -0.85),
        portfolio(
            positions=[
                PositionState(
                    symbol="BTCUSDT",
                    side="long",
                    qty=0.5,
                    avg_entry=100,
                    current_price=100,
                )
            ]
        ),
        market(spread=0.2),
        RiskSettings(),
        mode="paper",
        kill_switch_active=False,
    )

    assert decision.plan is not None
    assert decision.plan.action == "reverse"
    assert decision.plan.qty == pytest.approx(0.5)


def test_approves_new_position_with_atr_stop_and_take_profit() -> None:
    decision = evaluate_risk(
        signal(),
        portfolio(),
        market(spread=0.2),
        RiskSettings(risk_per_trade_pct=0.01, atr_stop_multiplier=1.5),
        mode="paper",
        kill_switch_active=False,
    )

    assert decision.plan is not None
    assert decision.plan.action == "open"
    assert decision.plan.stop_loss == pytest.approx(97.2)
    assert decision.plan.take_profit == pytest.approx(106.2)


def test_approves_short_futures_style_position() -> None:
    decision = evaluate_risk(
        signal("sell", -0.8),
        portfolio(),
        market(spread=0.2),
        RiskSettings(risk_per_trade_pct=0.01, leverage=2.0, max_leverage=3.0),
        mode="paper",
        kill_switch_active=False,
    )

    assert decision.plan is not None
    assert decision.plan.side == "short"
    assert decision.plan.leverage == pytest.approx(2.0)
    assert decision.plan.stop_loss > decision.plan.limit_price
    assert decision.plan.take_profit < decision.plan.limit_price
