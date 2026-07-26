from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np

from tradingbot_engine_arb.config import MarketMakerConfig
from tradingbot_engine_arb.schemas import MMQuote, TopOfBook


@dataclass
class MarketMakerState:
    last_fair_value: float | None = None
    last_quote_at: datetime | None = None


def generate_mm_quote(
    book: TopOfBook,
    config: MarketMakerConfig,
    *,
    inventory_qty: float,
    state: MarketMakerState | None = None,
    now: datetime | None = None,
) -> MMQuote | None:
    if book.bid_qty <= 0 or book.ask_qty <= 0:
        return None
    now = now or datetime.now(tz=UTC)
    fair_value = book.mid_price
    skew = _inventory_skew(config, inventory_qty)
    half_spread = config.spread_pct / 2
    bid_price = fair_value * (1 - half_spread - skew)
    ask_price = fair_value * (1 + half_spread - skew)
    if bid_price <= 0 or ask_price <= bid_price:
        return None
    reason = "fresh_quote"
    if state is not None and state.last_fair_value is not None:
        drift = abs(fair_value - state.last_fair_value) / state.last_fair_value
        stale = (
            state.last_quote_at is not None
            and (now - state.last_quote_at).total_seconds() > config.stale_seconds
        )
        if drift > config.drift_threshold_pct:
            reason = "repost_price_drift"
        elif stale:
            reason = "repost_stale"
        else:
            return None
        state.last_fair_value = fair_value
        state.last_quote_at = now
    elif state is not None:
        state.last_fair_value = fair_value
        state.last_quote_at = now
    return MMQuote(
        exchange=book.exchange,
        symbol=book.symbol,
        fair_value=fair_value,
        bid_price=bid_price,
        ask_price=ask_price,
        bid_qty=config.quote_qty,
        ask_qty=config.quote_qty,
        inventory_qty=inventory_qty,
        reason=reason,
    )


def _inventory_skew(config: MarketMakerConfig, inventory_qty: float) -> float:
    denominator = max(config.quote_qty, 1e-12)
    inventory_ratio = (inventory_qty - config.inventory_target_qty) / denominator
    skew_bps = float(np.clip(inventory_ratio * config.inventory_skew_bps, -50.0, 50.0))
    return skew_bps / 10_000
