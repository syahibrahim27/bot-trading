from __future__ import annotations

from collections.abc import Iterable, Mapping

from tradingbot_engine_arb.schemas import (
    CrossExchangeOpportunity,
    ExchangeName,
    FeeSchedule,
    TopOfBook,
)


def detect_cross_exchange(
    books: Iterable[TopOfBook],
    fees: Mapping[tuple[ExchangeName, str], FeeSchedule],
    *,
    threshold_pct: float,
    min_notional_quote: float,
) -> list[CrossExchangeOpportunity]:
    by_symbol: dict[str, list[TopOfBook]] = {}
    for book in books:
        if book.bid_qty > 0 and book.ask_qty > 0:
            by_symbol.setdefault(book.symbol, []).append(book)

    opportunities: list[CrossExchangeOpportunity] = []
    for symbol_books in by_symbol.values():
        if len({book.exchange for book in symbol_books}) < 2:
            continue
        for buy_book in symbol_books:
            for sell_book in symbol_books:
                if buy_book.exchange == sell_book.exchange:
                    continue
                opportunity = _evaluate_direction(
                    buy_book,
                    sell_book,
                    fees,
                    threshold_pct=threshold_pct,
                    min_notional_quote=min_notional_quote,
                )
                if opportunity is not None:
                    opportunities.append(opportunity)
    return sorted(opportunities, key=lambda item: item.net_spread_pct, reverse=True)


def _evaluate_direction(
    buy_book: TopOfBook,
    sell_book: TopOfBook,
    fees: Mapping[tuple[ExchangeName, str], FeeSchedule],
    *,
    threshold_pct: float,
    min_notional_quote: float,
) -> CrossExchangeOpportunity | None:
    buy_price = buy_book.ask_price
    sell_price = sell_book.bid_price
    if sell_price <= buy_price:
        return None
    buy_fee = fees.get((buy_book.exchange, buy_book.symbol), _default_fee(buy_book))
    sell_fee = fees.get((sell_book.exchange, sell_book.symbol), _default_fee(sell_book))
    qty = min(buy_book.ask_qty, sell_book.bid_qty)
    if buy_fee.min_qty > 0:
        qty = max(qty, 0.0) if qty >= buy_fee.min_qty else 0.0
    if sell_fee.min_qty > 0:
        qty = max(qty, 0.0) if qty >= sell_fee.min_qty else 0.0
    notional = qty * buy_price
    min_notional = max(min_notional_quote, buy_fee.min_notional, sell_fee.min_notional)
    if qty <= 0 or notional < min_notional:
        return None
    gross_spread = (sell_price - buy_price) / buy_price
    net_spread = gross_spread - buy_fee.taker_fee - sell_fee.taker_fee
    if net_spread < threshold_pct:
        return None
    return CrossExchangeOpportunity(
        buy_exchange=buy_book.exchange,
        sell_exchange=sell_book.exchange,
        symbol=buy_book.symbol,
        buy_price=buy_price,
        sell_price=sell_price,
        qty=qty,
        gross_spread_pct=gross_spread,
        net_spread_pct=net_spread,
        est_pnl_quote=qty * buy_price * net_spread,
    )


def _default_fee(book: TopOfBook) -> FeeSchedule:
    return FeeSchedule(exchange=book.exchange, symbol=book.symbol)
