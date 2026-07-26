from __future__ import annotations

from datetime import UTC, datetime

import pytest

from tradingbot_engine_arb.cross_exchange import detect_cross_exchange
from tradingbot_engine_arb.schemas import ExchangeName, FeeSchedule, TopOfBook


def book(exchange: str, bid: float, ask: float) -> TopOfBook:
    return TopOfBook(
        exchange=exchange,  # type: ignore[arg-type]
        symbol="BTCUSDT",
        ts=datetime.now(tz=UTC),
        bid_price=bid,
        bid_qty=2.0,
        ask_price=ask,
        ask_qty=2.0,
    )


def test_detect_cross_exchange_after_fees() -> None:
    books = [book("binance", bid=101.0, ask=101.2), book("bybit", bid=99.8, ask=100.0)]
    fees: dict[tuple[ExchangeName, str], FeeSchedule] = {
        ("binance", "BTCUSDT"): FeeSchedule(
            exchange="binance",
            symbol="BTCUSDT",
            taker_fee=0.001,
        ),
        ("bybit", "BTCUSDT"): FeeSchedule(
            exchange="bybit",
            symbol="BTCUSDT",
            taker_fee=0.001,
        ),
    }

    opportunities = detect_cross_exchange(
        books,
        fees,
        threshold_pct=0.0015,
        min_notional_quote=10,
    )

    assert len(opportunities) == 1
    opportunity = opportunities[0]
    assert opportunity.buy_exchange == "bybit"
    assert opportunity.sell_exchange == "binance"
    assert opportunity.gross_spread_pct == pytest.approx(0.01)
    assert opportunity.net_spread_pct == pytest.approx(0.008)
    assert opportunity.est_pnl_quote == pytest.approx(1.6)


def test_cross_exchange_respects_min_notional() -> None:
    books = [book("binance", bid=101.0, ask=101.2), book("bybit", bid=99.8, ask=100.0)]

    assert (
        detect_cross_exchange(
            books,
            {},
            threshold_pct=0.0015,
            min_notional_quote=1_000,
        )
        == []
    )
