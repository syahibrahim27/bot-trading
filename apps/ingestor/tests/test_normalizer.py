from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from tradingbot_ingestor.normalizer import normalize_candle, normalize_depth, normalize_trade


def test_normalize_closed_candle_from_ccxt_list() -> None:
    candle = normalize_candle(
        "binance",
        "BTC/USDT",
        "1m",
        [1_704_067_200_000, "42000", "42100", "41900", "42050", "12.5"],
        now=datetime(2024, 1, 1, 0, 2, tzinfo=UTC),
    )

    assert candle.symbol == "BTCUSDT"
    assert candle.open_time == datetime(2024, 1, 1, tzinfo=UTC)
    assert candle.close_time == datetime(2024, 1, 1, 0, 1, tzinfo=UTC)
    assert candle.o == Decimal("42000")
    assert candle.is_closed is True


def test_normalize_partial_candle_from_exchange_info_flag() -> None:
    candle = normalize_candle(
        "binance",
        "BTCUSDT",
        "1m",
        {
            "timestamp": 1_704_067_200_000,
            "open": "1",
            "high": "2",
            "low": "1",
            "close": "1.5",
            "volume": "7",
            "info": {"x": False, "q": "10", "n": 3},
        },
    )

    assert candle.is_closed is False
    assert candle.quote_v == Decimal("10")
    assert candle.trades_count == 3


def test_normalize_trade_and_depth() -> None:
    trade = normalize_trade(
        "bybit",
        "ETH/USDT",
        {
            "timestamp": 1_704_067_200_000,
            "price": "2000",
            "amount": "0.2",
            "side": "sell",
            "id": "9",
        },
    )
    depth = normalize_depth(
        "okx",
        "BTC/USDT",
        {
            "timestamp": 1_704_067_200_000,
            "bids": [["42000", "1"], ["41999", "2"]],
            "asks": [["42001", "3"]],
        },
        depth_level=1,
    )

    assert trade.symbol == "ETHUSDT"
    assert trade.side == "sell"
    assert trade.trade_id == 9
    assert depth.bids == [(Decimal("42000"), Decimal("1"))]
    assert depth.asks == [(Decimal("42001"), Decimal("3"))]
