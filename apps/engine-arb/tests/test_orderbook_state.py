from __future__ import annotations

from tradingbot_engine_arb.orderbook_state import OrderBookState, parse_depth_fields


def test_parse_depth_and_update_top_of_book() -> None:
    state = OrderBookState()
    snapshot = parse_depth_fields(
        "binance",
        "BTCUSDT",
        {
            "ts": "2026-01-01T00:00:00+00:00",
            "bids": '[["100", "1.5"], ["99", "2"]]',
            "asks": '[["101", "1"], ["102", "2"]]',
            "depth_level": "2",
        },
    )

    top = state.update_snapshot(snapshot)

    assert top is not None
    assert top.bid_price == 100
    assert top.ask_price == 101
    assert state.get("binance", "BTCUSDT") == top
