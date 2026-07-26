from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from tradingbot_engine_ta.consumer import parse_candle_fields
from tradingbot_engine_ta.publisher import async_sqlalchemy_url, strip_prisma_query_params
from tradingbot_engine_ta.schemas import TASignal


def test_parse_candle_fields() -> None:
    candle = parse_candle_fields(
        "binance",
        "BTCUSDT",
        "1m",
        {
            "open_time": "2024-01-01T00:00:00+00:00",
            "close_time": "2024-01-01T00:01:00+00:00",
            "open": "1",
            "high": "2",
            "low": "0.5",
            "close": "1.5",
            "volume": "10",
            "quote_volume": "15",
            "trades_count": "3",
        },
    )

    assert candle.close == Decimal("1.5")
    assert candle.trades_count == 3


def test_database_url_helpers() -> None:
    url = "postgresql://u:p@localhost:5432/db?schema=public&sslmode=disable"

    assert strip_prisma_query_params(url) == "postgresql://u:p@localhost:5432/db?sslmode=disable"
    assert async_sqlalchemy_url(url) == "postgresql+asyncpg://u:p@localhost:5432/db?sslmode=disable"


def test_signal_redis_fields() -> None:
    signal = TASignal(
        ts=datetime(2024, 1, 1, tzinfo=UTC),
        exchange="binance",
        symbol="BTCUSDT",
        timeframe="1m",
        ta_signal=0.5,
        ta_conf=0.25,
        side="buy",
        indicators={"rsi_14": 55.0},
        patterns=["ema20_cross_above_ema50"],
        reason="trend=1.000",
    )

    fields = signal.redis_fields()
    assert fields["ta_signal"] == "0.50000000"
    assert fields["side"] == "buy"
    assert "rsi_14" in fields["indicators"]
