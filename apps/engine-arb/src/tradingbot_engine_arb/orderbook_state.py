from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any, cast

from tradingbot_engine_arb.schemas import (
    BookLevel,
    ExchangeName,
    OrderBookSnapshot,
    TopOfBook,
    normalize_symbol,
)


@dataclass(frozen=True)
class MarketKey:
    exchange: ExchangeName
    symbol: str

    @property
    def depth_stream(self) -> str:
        return f"md:{self.exchange}:{self.symbol}:depth"


class OrderBookState:
    def __init__(self) -> None:
        self._top: dict[tuple[ExchangeName, str], TopOfBook] = {}

    def update_snapshot(self, snapshot: OrderBookSnapshot) -> TopOfBook | None:
        top = snapshot.top()
        if top is not None:
            self._top[(top.exchange, top.symbol)] = top
        return top

    def update_top(self, top: TopOfBook) -> TopOfBook:
        self._top[(top.exchange, top.symbol)] = top
        return top

    def get(self, exchange: ExchangeName, symbol: str) -> TopOfBook | None:
        return self._top.get((exchange, normalize_symbol(symbol)))

    def by_symbol(self, symbol: str) -> list[TopOfBook]:
        normalized = normalize_symbol(symbol)
        return [book for (_, book_symbol), book in self._top.items() if book_symbol == normalized]

    def by_exchange(self, exchange: ExchangeName) -> list[TopOfBook]:
        return [book for (book_exchange, _), book in self._top.items() if book_exchange == exchange]

    def all(self) -> list[TopOfBook]:
        return list(self._top.values())


def parse_depth_fields(
    exchange: ExchangeName,
    symbol: str,
    fields: dict[str, str],
) -> OrderBookSnapshot:
    return OrderBookSnapshot(
        exchange=exchange,
        symbol=symbol,
        ts=datetime.fromisoformat(fields["ts"]),
        bids=_parse_levels(fields.get("bids", "[]")),
        asks=_parse_levels(fields.get("asks", "[]")),
        depth_level=int(fields.get("depth_level", "1")),
    )


def parse_book_ticker_fields(
    exchange: ExchangeName,
    symbol: str,
    fields: dict[str, str],
) -> TopOfBook:
    return TopOfBook(
        exchange=exchange,
        symbol=symbol,
        ts=datetime.fromisoformat(fields["ts"]),
        bid_price=float(fields["bid_price"]),
        bid_qty=float(fields.get("bid_qty", "0")),
        ask_price=float(fields["ask_price"]),
        ask_qty=float(fields.get("ask_qty", "0")),
    )


def _parse_levels(raw: str) -> list[BookLevel]:
    data = cast(list[Any], json.loads(raw))
    levels: list[BookLevel] = []
    for item in data:
        if isinstance(item, dict):
            price = item.get("price")
            qty = item.get("qty")
        else:
            price, qty = item[0], item[1]
        if price is None or qty is None:
            continue
        levels.append(
            BookLevel(
                price=float(cast(float | str | int, price)),
                qty=float(cast(float | str | int, qty)),
            )
        )
    return levels
