from __future__ import annotations

from datetime import UTC, datetime

import pytest

from tradingbot_backtester.aggregator_sim import (
    aggregate_strategy_signals,
    fill_entry_price,
    stop_or_take_profit,
)
from tradingbot_backtester.config import BacktestConfig, DateRange
from tradingbot_backtester.schemas import Candle, ExecutionPlan, Position, StrategySignal


def config() -> BacktestConfig:
    return BacktestConfig(
        date_range=DateRange(
            start=datetime(2026, 1, 1, tzinfo=UTC),
            end=datetime(2026, 1, 2, tzinfo=UTC),
        ),
        symbols=["BTCUSDT"],
        strategies_enabled=["ta", "ml"],
        threshold_buy=0.4,
        threshold_sell=-0.4,
        report=False,
    )


def candle() -> Candle:
    return Candle(
        ts=datetime(2026, 1, 1, tzinfo=UTC),
        symbol="BTCUSDT",
        timeframe="5m",
        open=100,
        high=112,
        low=94,
        close=105,
    )


def test_aggregate_strategy_signals_weighted() -> None:
    final = aggregate_strategy_signals(
        [
            StrategySignal(
                ts=datetime(2026, 1, 1, tzinfo=UTC),
                strategy="ta",
                symbol="BTCUSDT",
                score=0.8,
                confidence=0.9,
                side="buy",
            ),
            StrategySignal(
                ts=datetime(2026, 1, 1, tzinfo=UTC),
                strategy="ml",
                symbol="BTCUSDT",
                score=0.5,
                confidence=0.7,
                side="buy",
            ),
        ],
        config(),
    )
    assert final is not None
    assert final.side == "buy"
    assert final.score == pytest.approx(0.65)


def test_limit_fill_and_worst_case_same_candle_exit() -> None:
    plan = ExecutionPlan(
        ts=datetime(2026, 1, 1, tzinfo=UTC),
        symbol="BTCUSDT",
        action="open",
        side="long",
        qty=1,
        order_type="limit",
        limit_price=100,
        stop_loss=95,
        take_profit=110,
        reason="test",
    )
    assert fill_entry_price(plan, candle(), config()) == 100
    position = Position(
        symbol="BTCUSDT",
        side="long",
        qty=1,
        entry_price=100,
        entry_ts=datetime(2026, 1, 1, tzinfo=UTC),
        stop_loss=95,
        take_profit=110,
    )
    exit_price, reason = stop_or_take_profit(position, candle(), config().same_candle_conflict)
    assert exit_price == 95
    assert reason == "stop_loss"
