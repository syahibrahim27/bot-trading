from __future__ import annotations

from collections.abc import Iterable
from typing import Any, cast

import structlog
from redis.asyncio import Redis

from tradingbot_engine_arb.schemas import ExchangeName, FeeSchedule, normalize_symbol

logger = structlog.get_logger(__name__)


class FeeCache:
    def __init__(self, defaults: Iterable[FeeSchedule] | None = None) -> None:
        self._fees: dict[tuple[ExchangeName, str], FeeSchedule] = {}
        for fee in defaults or []:
            self.set(fee)

    def set(self, fee: FeeSchedule) -> None:
        self._fees[(fee.exchange, fee.symbol)] = fee

    def get(self, exchange: ExchangeName, symbol: str) -> FeeSchedule:
        normalized = normalize_symbol(symbol)
        return self._fees.get(
            (exchange, normalized),
            FeeSchedule(exchange=exchange, symbol=normalized),
        )

    def mapping(self) -> dict[tuple[ExchangeName, str], FeeSchedule]:
        return dict(self._fees)


class CcxtFeeLoader:
    def __init__(self, redis: Redis, ttl_seconds: int) -> None:
        self._redis = redis
        self._ttl_seconds = ttl_seconds

    async def load_exchange(
        self,
        exchange: ExchangeName,
        symbols: Iterable[str],
    ) -> list[FeeSchedule]:
        normalized_symbols = [normalize_symbol(symbol) for symbol in symbols]
        cached = await self._load_cached(exchange, normalized_symbols)
        cached_symbols = {fee.symbol for fee in cached}
        missing = [symbol for symbol in normalized_symbols if symbol not in cached_symbols]
        if not missing:
            return cached
        fetched = await self._fetch_ccxt(exchange, missing)
        for fee in fetched:
            await self._cache_fee(fee)
        return [*cached, *fetched]

    async def _load_cached(
        self,
        exchange: ExchangeName,
        symbols: Iterable[str],
    ) -> list[FeeSchedule]:
        raw = await self._redis.hgetall(f"cache:fees:{exchange}")
        wanted = set(symbols)
        fees: list[FeeSchedule] = []
        for symbol, payload in raw.items():
            if symbol in wanted:
                fees.append(FeeSchedule.model_validate_json(payload))
        return fees

    async def _cache_fee(self, fee: FeeSchedule) -> None:
        key = f"cache:fees:{fee.exchange}"
        await self._redis.hset(key, fee.symbol, fee.model_dump_json())
        await self._redis.expire(key, self._ttl_seconds)

    async def _fetch_ccxt(
        self,
        exchange: ExchangeName,
        symbols: Iterable[str],
    ) -> list[FeeSchedule]:
        try:
            import ccxt.async_support as ccxt

            client_class = getattr(ccxt, exchange)
            client = client_class({"enableRateLimit": True})
            try:
                markets = await client.fetch_markets()
                currencies = await _fetch_currencies(client)
            finally:
                await client.close()
        except Exception as exc:
            logger.warning("fee_fetch_failed", exchange=exchange, error=str(exc))
            return [FeeSchedule(exchange=exchange, symbol=symbol) for symbol in symbols]

        by_normalized = {
            normalize_symbol(str(market.get("symbol", ""))): market for market in markets
        }
        fees: list[FeeSchedule] = []
        for symbol in symbols:
            market = by_normalized.get(symbol, {})
            limits = cast(dict[str, Any], market.get("limits") or {})
            amount_limits = cast(dict[str, Any], limits.get("amount") or {})
            cost_limits = cast(dict[str, Any], limits.get("cost") or {})
            base = str(market.get("base") or "")
            withdrawal_fee = _withdrawal_fee(currencies, base)
            fees.append(
                FeeSchedule(
                    exchange=exchange,
                    symbol=symbol,
                    maker_fee=float(market.get("maker") or 0.001),
                    taker_fee=float(market.get("taker") or 0.001),
                    min_qty=float(amount_limits.get("min") or 0.0),
                    min_notional=float(cost_limits.get("min") or 0.0),
                    withdrawal_fee=withdrawal_fee,
                )
            )
        return fees


async def _fetch_currencies(client: Any) -> dict[str, Any]:
    try:
        result = await client.fetch_currencies()
    except Exception:
        return {}
    if isinstance(result, dict):
        return result
    return {}


def _withdrawal_fee(currencies: dict[str, Any], asset: str) -> float:
    raw = currencies.get(asset) or {}
    if not isinstance(raw, dict):
        return 0.0
    fee = raw.get("fee")
    if fee is not None:
        return float(fee)
    networks = raw.get("networks") or {}
    if not isinstance(networks, dict):
        return 0.0
    network_fees = [
        float(cast(float | str | int, network.get("fee")))
        for network in networks.values()
        if isinstance(network, dict) and network.get("fee") is not None
    ]
    return min(network_fees, default=0.0)
