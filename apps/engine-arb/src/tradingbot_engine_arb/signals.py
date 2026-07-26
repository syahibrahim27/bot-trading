from __future__ import annotations

from datetime import UTC, datetime

import numpy as np

from tradingbot_engine_arb.schemas import (
    ArbSignal,
    CrossExchangeOpportunity,
    MMQuote,
    TriangularOpportunity,
)


def cross_to_signal(opportunity: CrossExchangeOpportunity) -> ArbSignal:
    score = float(np.clip(opportunity.net_spread_pct * 100, -1.0, 1.0))
    confidence = float(np.clip(opportunity.net_spread_pct / 0.01, 0.0, 1.0))
    reason = (
        f"buy {opportunity.buy_exchange} sell {opportunity.sell_exchange} "
        f"net={opportunity.net_spread_pct:.4%}"
    )
    return ArbSignal(
        ts=datetime.now(tz=UTC),
        kind="cross_exchange",
        symbol=opportunity.symbol,
        side="buy",
        confidence=confidence,
        score=score,
        payload=opportunity.model_dump(mode="json"),
        reason=reason,
    )


def triangular_to_signal(opportunity: TriangularOpportunity) -> ArbSignal:
    symbol = opportunity.legs[0].pair if opportunity.legs else f"{opportunity.start_asset}CYCLE"
    score = float(np.clip(opportunity.cycle_return_pct * 100, -1.0, 1.0))
    confidence = float(np.clip(opportunity.cycle_return_pct / 0.01, 0.0, 1.0))
    reason = f"{opportunity.exchange} triangle return={opportunity.cycle_return_pct:.4%}"
    return ArbSignal(
        ts=datetime.now(tz=UTC),
        kind="triangular",
        symbol=symbol,
        side="buy",
        confidence=confidence,
        score=score,
        payload=opportunity.model_dump(mode="json"),
        reason=reason,
    )


def mm_quote_to_signal(quote: MMQuote) -> ArbSignal:
    reason = (
        f"{quote.reason} bid={quote.bid_price:.8f} ask={quote.ask_price:.8f} "
        f"inventory={quote.inventory_qty:.8f}"
    )
    return ArbSignal(
        ts=datetime.now(tz=UTC),
        kind="mm_quote",
        symbol=quote.symbol,
        side="hold",
        confidence=0.5,
        score=0.0,
        payload=quote.model_dump(mode="json"),
        reason=reason,
    )
