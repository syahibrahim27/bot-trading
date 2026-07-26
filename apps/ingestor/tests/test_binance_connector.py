from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from tradingbot_ingestor.connectors.binance import (
    parse_book_ticker,
    parse_depth,
    parse_kline,
    parse_trade,
)


def test_parse_binance_closed_kline() -> None:
    candle = parse_kline(
        {
            "e": "kline",
            "k": {
                "t": 1_704_067_200_000,
                "T": 1_704_067_499_999,
                "s": "SOLUSDT",
                "i": "5m",
                "o": "100.1",
                "h": "101.2",
                "l": "99.9",
                "c": "100.7",
                "v": "123.45",
                "q": "12400.00",
                "n": 42,
                "x": True,
            },
        },
        "5m",
    )

    assert candle.symbol == "SOLUSDT"
    assert candle.open_time == datetime(2024, 1, 1, 0, 0, tzinfo=UTC)
    assert candle.close_time == datetime(2024, 1, 1, 0, 4, 59, 999000, tzinfo=UTC)
    assert candle.c == Decimal("100.7")
    assert candle.quote_v == Decimal("12400.00")
    assert candle.trades_count == 42
    assert candle.is_closed is True


def test_parse_binance_trade_side_from_buyer_maker_flag() -> None:
    buy_trade = parse_trade(
        {
            "s": "SOLUSDT",
            "t": 7,
            "p": "100",
            "q": "0.5",
            "T": 1_704_067_200_000,
            "m": False,
        }
    )
    sell_trade = parse_trade(
        {
            "s": "SOLUSDT",
            "t": 8,
            "p": "100",
            "q": "0.5",
            "T": 1_704_067_200_000,
            "m": True,
        }
    )

    assert buy_trade.side == "buy"
    assert sell_trade.side == "sell"
    assert buy_trade.trade_id == 7


def test_parse_binance_depth_and_book_ticker() -> None:
    depth = parse_depth(
        {
            "E": 1_704_067_200_000,
            "bids": [["100", "2"], ["99", "3"]],
            "asks": [["101", "4"]],
        },
        "SOL/USDT",
        2,
    )
    ticker = parse_book_ticker(
        {"s": "SOLUSDT", "b": "100", "B": "1.5", "a": "101", "A": "2.5"}
    )

    assert depth.symbol == "SOLUSDT"
    assert depth.bids == [(Decimal("100"), Decimal("2")), (Decimal("99"), Decimal("3"))]
    assert ticker.bid_price == Decimal("100")
    assert ticker.ask_qty == Decimal("2.5")
