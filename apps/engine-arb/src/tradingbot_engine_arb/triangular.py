from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from itertools import permutations
from math import prod

from tradingbot_engine_arb.schemas import (
    ExchangeName,
    FeeSchedule,
    TopOfBook,
    TradeSide,
    TriangularLeg,
    TriangularOpportunity,
)

QUOTE_ASSETS = ("USDT", "USDC", "BTC", "ETH", "BNB")


@dataclass(frozen=True)
class Edge:
    from_asset: str
    to_asset: str
    pair: str
    side: TradeSide
    price: float
    rate: float
    available_qty: float


def detect_triangular(
    books: Iterable[TopOfBook],
    fees: Mapping[tuple[ExchangeName, str], FeeSchedule],
    *,
    exchange: ExchangeName,
    threshold_pct: float,
    start_notional: float = 1_000.0,
) -> list[TriangularOpportunity]:
    edges = _build_edges(books, fees, exchange)
    edge_map = {(edge.from_asset, edge.to_asset): edge for edge in edges}
    assets = sorted({edge.from_asset for edge in edges} | {edge.to_asset for edge in edges})
    opportunities: list[TriangularOpportunity] = []
    seen: set[tuple[str, str, str]] = set()
    for cycle in permutations(assets, 3):
        if cycle in seen:
            continue
        a, b, c = cycle
        legs_edges = [
            edge_map.get((a, b)),
            edge_map.get((b, c)),
            edge_map.get((c, a)),
        ]
        if any(edge is None for edge in legs_edges):
            continue
        typed_edges = [edge for edge in legs_edges if edge is not None]
        cycle_return = prod(edge.rate for edge in typed_edges) - 1
        if cycle_return < threshold_pct:
            continue
        canonical = min((cycle[i], cycle[(i + 1) % 3], cycle[(i + 2) % 3]) for i in range(3))
        if canonical in seen:
            continue
        seen.add(canonical)
        amount = start_notional
        legs: list[TriangularLeg] = []
        for edge in typed_edges:
            legs.append(
                TriangularLeg(
                    pair=edge.pair,
                    side=edge.side,
                    price=edge.price,
                    qty=amount,
                    from_asset=edge.from_asset,
                    to_asset=edge.to_asset,
                )
            )
            amount *= edge.rate
        opportunities.append(
            TriangularOpportunity(
                exchange=exchange,
                legs=legs,
                cycle_return_pct=cycle_return,
                est_pnl_quote=start_notional * cycle_return,
                start_asset=a,
            )
        )
    return sorted(opportunities, key=lambda item: item.cycle_return_pct, reverse=True)


def split_symbol(symbol: str, quote_assets: Iterable[str] = QUOTE_ASSETS) -> tuple[str, str] | None:
    normalized = symbol.replace("/", "").replace(":", "").upper()
    for quote in sorted(quote_assets, key=len, reverse=True):
        if normalized.endswith(quote) and len(normalized) > len(quote):
            return normalized.removesuffix(quote), quote
    return None


def _build_edges(
    books: Iterable[TopOfBook],
    fees: Mapping[tuple[ExchangeName, str], FeeSchedule],
    exchange: ExchangeName,
) -> list[Edge]:
    edges: list[Edge] = []
    for book in books:
        if book.exchange != exchange:
            continue
        split = split_symbol(book.symbol)
        if split is None:
            continue
        base, quote = split
        fee = fees.get((exchange, book.symbol), FeeSchedule(exchange=exchange, symbol=book.symbol))
        fee_multiplier = max(1 - fee.taker_fee, 0.0)
        edges.append(
            Edge(
                from_asset=quote,
                to_asset=base,
                pair=book.symbol,
                side="buy",
                price=book.ask_price,
                rate=(1 / book.ask_price) * fee_multiplier,
                available_qty=book.ask_qty,
            )
        )
        edges.append(
            Edge(
                from_asset=base,
                to_asset=quote,
                pair=book.symbol,
                side="sell",
                price=book.bid_price,
                rate=book.bid_price * fee_multiplier,
                available_qty=book.bid_qty,
            )
        )
    return edges
