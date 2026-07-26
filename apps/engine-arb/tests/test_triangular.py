from __future__ import annotations

from datetime import UTC, datetime

from tradingbot_engine_arb.schemas import ExchangeName, FeeSchedule, TopOfBook
from tradingbot_engine_arb.triangular import detect_triangular, split_symbol


def top(symbol: str, bid: float, ask: float) -> TopOfBook:
    return TopOfBook(
        exchange="binance",
        symbol=symbol,
        ts=datetime.now(tz=UTC),
        bid_price=bid,
        bid_qty=10,
        ask_price=ask,
        ask_qty=10,
    )


def test_split_symbol_prefers_long_quote_assets() -> None:
    assert split_symbol("BTCUSDT") == ("BTC", "USDT")
    assert split_symbol("ETHBTC") == ("ETH", "BTC")


def test_detect_triangular_profitable_cycle() -> None:
    books = [
        top("BTCUSDT", bid=9_990, ask=10_000),
        top("ETHBTC", bid=0.049, ask=0.05),
        top("ETHUSDT", bid=530, ask=531),
    ]
    fees: dict[tuple[ExchangeName, str], FeeSchedule] = {
        ("binance", book.symbol): FeeSchedule(
            exchange="binance",
            symbol=book.symbol,
            taker_fee=0.0,
        )
        for book in books
    }

    opportunities = detect_triangular(
        books,
        fees,
        exchange="binance",
        threshold_pct=0.01,
        start_notional=1_000,
    )

    assert opportunities
    opportunity = opportunities[0]
    assert len(opportunity.legs) == 3
    assert opportunity.cycle_return_pct > 0.01
    assert {leg.side for leg in opportunity.legs} <= {"buy", "sell"}
