from __future__ import annotations

from datetime import UTC, datetime

from tradingbot_backtester.data_loader import frames_from_candle_rows


def test_frames_from_candle_rows_groups_and_sorts() -> None:
    rows = [
        {
            "ts": datetime(2026, 1, 1, 0, 5, tzinfo=UTC),
            "exchange": "binance",
            "symbol": "BTCUSDT",
            "timeframe": "5m",
            "open": "101",
            "high": "102",
            "low": "100",
            "close": "101",
            "volume": "1",
            "quote_volume": "101",
        },
        {
            "ts": datetime(2026, 1, 1, 0, 0, tzinfo=UTC),
            "exchange": "binance",
            "symbol": "BTCUSDT",
            "timeframe": "5m",
            "open": "100",
            "high": "101",
            "low": "99",
            "close": "100",
            "volume": "1",
            "quote_volume": "100",
        },
    ]
    frames = frames_from_candle_rows(rows)
    frame = frames["BTCUSDT"]
    assert list(frame["close"]) == [100.0, 101.0]
    assert frame.index.is_monotonic_increasing
