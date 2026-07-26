from __future__ import annotations

from typing import Literal

ExchangeName = Literal["binance", "bybit", "okx"]
SignalStream = Literal["ta", "ml", "arb", "sentiment", "final"]
TimeframeName = Literal["1m", "5m", "15m", "1h", "4h", "1d"]

INDICATOR_CACHE_TTL_SECONDS = 300
ORDERBOOK_CACHE_TTL_SECONDS = 2

SIGNAL_STREAMS: tuple[str, ...] = (
    "signal:ta",
    "signal:ml",
    "signal:arb",
    "signal:sentiment",
    "signal:final",
)


def tick_stream(exchange: ExchangeName, symbol: str) -> str:
    return f"md:{exchange}:{symbol}:tick"


def candle_stream(exchange: ExchangeName, symbol: str, timeframe: TimeframeName) -> str:
    return f"md:{exchange}:{symbol}:candle:{timeframe}"


def depth_stream(exchange: ExchangeName, symbol: str) -> str:
    return f"md:{exchange}:{symbol}:depth"


def signal_stream(strategy: SignalStream) -> str:
    return f"signal:{strategy}"


def indicator_cache(exchange: ExchangeName, symbol: str, timeframe: TimeframeName) -> str:
    return f"cache:indicator:{exchange}:{symbol}:{timeframe}"


def orderbook_cache(exchange: ExchangeName, symbol: str) -> str:
    return f"cache:orderbook:{exchange}:{symbol}"


def rate_limit_key(exchange: ExchangeName, key: str, window: str) -> str:
    return f"rl:{exchange}:{key}:{window}"


def executor_lock(exchange: ExchangeName, symbol: str) -> str:
    return f"lock:executor:{exchange}:{symbol}"
