from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from tradingbot_ingestor.schemas import (
    ExchangeName,
    TimeframeName,
    TradeSide,
    UnifiedBookTicker,
    UnifiedCandle,
    UnifiedDepth,
    UnifiedTrade,
)

TIMEFRAME_SECONDS: dict[TimeframeName, int] = {
    "1m": 60,
    "5m": 300,
    "15m": 900,
    "1h": 3_600,
    "4h": 14_400,
    "1d": 86_400,
}


def timeframe_delta(timeframe: TimeframeName) -> timedelta:
    return timedelta(seconds=TIMEFRAME_SECONDS[timeframe])


def milliseconds_to_datetime(value: int | float | None) -> datetime:
    timestamp = value if value is not None else datetime.now(tz=UTC).timestamp() * 1000
    return datetime.fromtimestamp(float(timestamp) / 1000, tz=UTC)


def _decimal(value: Any, default: str = "0") -> Decimal:
    if value is None:
        return Decimal(default)
    return Decimal(str(value))


def _raw_info(raw: dict[str, Any]) -> dict[str, Any]:
    info = raw.get("info", {})
    return info if isinstance(info, dict) else {}


def _is_closed_from_info(info: dict[str, Any]) -> bool | None:
    for key in ("x", "confirm", "closed"):
        value = info.get(key)
        if isinstance(value, bool):
            return value
        if isinstance(value, str) and value.lower() in {"true", "false"}:
            return value.lower() == "true"
    return None


def normalize_candle(
    exchange: ExchangeName,
    symbol: str,
    timeframe: TimeframeName,
    raw: list[Any] | tuple[Any, ...] | dict[str, Any],
    *,
    now: datetime | None = None,
) -> UnifiedCandle:
    if isinstance(raw, dict):
        open_ms = raw.get("timestamp") or raw.get("openTime") or raw.get("t")
        open_price = raw.get("open") or raw.get("o")
        high = raw.get("high") or raw.get("h")
        low = raw.get("low") or raw.get("l")
        close = raw.get("close") or raw.get("c")
        volume = raw.get("volume") or raw.get("v")
        info = _raw_info(raw)
        quote_volume = (
            raw.get("quoteVolume")
            or raw.get("quote_v")
            or info.get("q")
            or info.get("turnover")
        )
        trades_count = raw.get("trades") or raw.get("trades_count") or info.get("n") or 0
    else:
        open_ms, open_price, high, low, close, volume = raw[:6]
        info = {}
        quote_volume = 0
        trades_count = 0

    open_time = milliseconds_to_datetime(open_ms)
    close_time = open_time + timeframe_delta(timeframe)
    current_time = now or datetime.now(tz=UTC)
    closed_flag = _is_closed_from_info(info)
    is_closed = closed_flag if closed_flag is not None else current_time >= close_time

    return UnifiedCandle(
        exchange=exchange,
        symbol=symbol,
        timeframe=timeframe,
        open_time=open_time,
        close_time=close_time,
        o=_decimal(open_price),
        h=_decimal(high),
        l=_decimal(low),
        c=_decimal(close),
        v=_decimal(volume),
        quote_v=_decimal(quote_volume),
        trades_count=int(trades_count or 0),
        is_closed=is_closed,
    )


def normalize_trade(
    exchange: ExchangeName,
    symbol: str,
    raw: dict[str, Any],
) -> UnifiedTrade:
    info = _raw_info(raw)
    raw_side = raw.get("side") or info.get("side") or "buy"
    side: TradeSide = "sell" if str(raw_side).lower() == "sell" else "buy"
    trade_id = raw.get("id") or info.get("tradeId") or info.get("t") or 0

    return UnifiedTrade(
        exchange=exchange,
        symbol=symbol,
        ts=milliseconds_to_datetime(raw.get("timestamp") or info.get("T")),
        price=_decimal(raw.get("price")),
        qty=_decimal(raw.get("amount") or raw.get("qty")),
        side=side,
        trade_id=int(trade_id),
    )


def normalize_depth(
    exchange: ExchangeName,
    symbol: str,
    raw: dict[str, Any],
    depth_level: int,
) -> UnifiedDepth:
    bids = [
        (_decimal(price), _decimal(qty))
        for price, qty, *_ in raw.get("bids", [])[:depth_level]
    ]
    asks = [
        (_decimal(price), _decimal(qty))
        for price, qty, *_ in raw.get("asks", [])[:depth_level]
    ]
    timestamp = raw.get("timestamp") or _raw_info(raw).get("ts")

    return UnifiedDepth(
        exchange=exchange,
        symbol=symbol,
        ts=milliseconds_to_datetime(timestamp),
        bids=bids,
        asks=asks,
        depth_level=depth_level,
    )


def normalize_book_ticker(
    exchange: ExchangeName,
    symbol: str,
    raw: dict[str, Any],
) -> UnifiedBookTicker:
    info = _raw_info(raw)
    return UnifiedBookTicker(
        exchange=exchange,
        symbol=symbol,
        ts=milliseconds_to_datetime(raw.get("timestamp") or info.get("T")),
        bid_price=_decimal(raw.get("bid") or raw.get("bidPrice") or info.get("b")),
        bid_qty=_decimal(raw.get("bidVolume") or raw.get("bidQty") or info.get("B")),
        ask_price=_decimal(raw.get("ask") or raw.get("askPrice") or info.get("a")),
        ask_qty=_decimal(raw.get("askVolume") or raw.get("askQty") or info.get("A")),
    )
