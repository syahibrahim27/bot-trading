from __future__ import annotations

from datetime import UTC, datetime, timedelta

from tradingbot_aggregator.aggregator import (
    LastFinalState,
    aggregate_signals,
    parse_strategy_signal,
    side_allowed,
    symbol_allowed,
)
from tradingbot_aggregator.config import AggregatorSettings, StrategyWeights
from tradingbot_aggregator.schemas import FinalSignal, StrategySignal


def strategy(name: str, score: float, ts: datetime) -> StrategySignal:
    side = "buy" if score > 0 else "sell" if score < 0 else "hold"
    return StrategySignal(
        ts=ts,
        strategy=name,  # type: ignore[arg-type]
        symbol="BTCUSDT",
        score=score,
        confidence=0.8,
        side=side,  # type: ignore[arg-type]
    )


def test_parse_strategy_signal_from_ta_stream() -> None:
    parsed = parse_strategy_signal(
        "signal:ta",
        {
            "ts": "2026-01-01T00:00:00+00:00",
            "symbol": "BTCUSDT",
            "ta_signal": "0.7",
            "ta_conf": "0.8",
            "side": "buy",
        },
    )

    assert parsed.strategy == "ta"
    assert parsed.score == 0.7


def test_aggregate_signals_weighted_threshold() -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    settings = AggregatorSettings(
        weights=StrategyWeights(ta=0.5, ml=0.5, arb=0.0, sentiment=0.0),
        threshold_buy=0.6,
    )

    final = aggregate_signals(
        {"ta": strategy("ta", 0.8, now), "ml": strategy("ml", 0.6, now)},
        settings,
        now=now,
    )

    assert final is not None
    assert final.side == "buy"
    assert final.final_score == 0.7


def test_stale_strategy_contributes_zero() -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    settings = AggregatorSettings(
        weights=StrategyWeights(ta=1.0, ml=0.0, arb=0.0, sentiment=0.0),
        threshold_buy=0.6,
        stale_ttl_seconds={"ta": 10, "ml": 10, "arb": 10, "sentiment": 10},
    )

    assert (
        aggregate_signals(
            {"ta": strategy("ta", 1.0, now - timedelta(seconds=11))},
            settings,
            now=now,
        )
        is None
    )


def test_hold_strategy_signal_does_not_trigger_final_entry() -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    settings = AggregatorSettings(
        weights=StrategyWeights(ta=1.0, ml=0.0, arb=0.0, sentiment=0.0),
        threshold_buy=0.1,
    )
    hold_signal = StrategySignal(
        ts=now,
        strategy="ta",
        symbol="BTCUSDT",
        score=0.5,
        confidence=0.8,
        side="hold",
    )

    assert aggregate_signals({"ta": hold_signal}, settings, now=now) is None


def test_core_confirmation_blocks_when_ml_does_not_confirm() -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    settings = AggregatorSettings(
        weights=StrategyWeights(ta=0.7, ml=0.3, arb=0.0, sentiment=0.0),
        threshold_buy=0.2,
        require_core_confirmation=True,
        core_confirmation_strategies=["ta", "ml"],
        core_min_confidence=0.5,
        core_min_abs_score=0.12,
    )
    ta = strategy("ta", 0.8, now)
    ml_hold = StrategySignal(
        ts=now,
        strategy="ml",
        symbol="BTCUSDT",
        score=0.2,
        confidence=0.8,
        side="hold",
    )

    assert aggregate_signals({"ta": ta, "ml": ml_hold}, settings, now=now) is None


def test_core_confirmation_allows_aligned_ta_and_ml() -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    settings = AggregatorSettings(
        weights=StrategyWeights(ta=0.7, ml=0.3, arb=0.0, sentiment=0.0),
        threshold_buy=0.2,
        require_core_confirmation=True,
        core_confirmation_strategies=["ta", "ml"],
        core_min_confidence=0.5,
        core_min_abs_score=0.12,
    )

    final = aggregate_signals(
        {"ta": strategy("ta", 0.4, now), "ml": strategy("ml", 0.3, now)},
        settings,
        now=now,
    )

    assert final is not None
    assert final.side == "buy"


def test_anti_flap_blocks_weak_opposite_signal() -> None:
    now = datetime.now(tz=UTC)
    previous = FinalSignal(
        ts=now,
        symbol="BTCUSDT",
        side="buy",
        final_score=0.7,
        confidence=0.8,
        contributors={"ta": 0.7, "ml": 0.0, "arb": 0.0, "sentiment": 0.0},
        reason="previous",
    )
    settings = AggregatorSettings(
        weights=StrategyWeights(ta=1.0, ml=0.0, arb=0.0, sentiment=0.0),
        threshold_sell=-0.6,
    )

    final = aggregate_signals(
        {"ta": strategy("ta", -0.7, now)},
        settings,
        now=now,
        last_state=LastFinalState(signal=previous),
    )

    assert final is None


def test_symbol_whitelist_normalizes_symbols() -> None:
    assert symbol_allowed("SOL/USDT", ["SOLUSDT"])
    assert not symbol_allowed("BTCUSDT", ["SOLUSDT"])


def test_side_allowlist_blocks_sell_for_long_only_mode() -> None:
    assert side_allowed("buy", ["buy"])
    assert not side_allowed("sell", ["buy"])
