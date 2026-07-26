from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from tradingbot_engine_arb.config import MarketMakerConfig
from tradingbot_engine_arb.market_maker import MarketMakerState, generate_mm_quote
from tradingbot_engine_arb.schemas import TopOfBook


def test_market_maker_quote_and_repost_rules() -> None:
    config = MarketMakerConfig(
        exchange="binance",
        symbol="BTCUSDT",
        spread_pct=0.002,
        quote_qty=1.0,
        drift_threshold_pct=0.001,
        stale_seconds=10,
    )
    state = MarketMakerState()
    now = datetime.now(tz=UTC)
    book = TopOfBook(
        exchange="binance",
        symbol="BTCUSDT",
        ts=now,
        bid_price=99,
        bid_qty=5,
        ask_price=101,
        ask_qty=5,
    )

    first = generate_mm_quote(book, config, inventory_qty=0.0, state=state, now=now)
    assert first is not None
    assert first.bid_price == pytest.approx(99.9)
    assert first.ask_price == pytest.approx(100.1)

    assert generate_mm_quote(book, config, inventory_qty=0.0, state=state, now=now) is None

    moved = TopOfBook(
        exchange="binance",
        symbol="BTCUSDT",
        ts=now + timedelta(seconds=1),
        bid_price=101,
        bid_qty=5,
        ask_price=103,
        ask_qty=5,
    )
    repost = generate_mm_quote(
        moved,
        config,
        inventory_qty=0.0,
        state=state,
        now=now + timedelta(seconds=1),
    )
    assert repost is not None
    assert repost.reason == "repost_price_drift"


def test_positive_inventory_skews_quotes_down() -> None:
    config = MarketMakerConfig(spread_pct=0.002, quote_qty=1.0, inventory_skew_bps=10.0)
    book = TopOfBook(
        exchange="binance",
        symbol="BTCUSDT",
        ts=datetime.now(tz=UTC),
        bid_price=99,
        bid_qty=5,
        ask_price=101,
        ask_qty=5,
    )

    neutral = generate_mm_quote(book, config, inventory_qty=0.0)
    long_inventory = generate_mm_quote(book, config, inventory_qty=2.0)

    assert neutral is not None
    assert long_inventory is not None
    assert long_inventory.bid_price < neutral.bid_price
    assert long_inventory.ask_price < neutral.ask_price
