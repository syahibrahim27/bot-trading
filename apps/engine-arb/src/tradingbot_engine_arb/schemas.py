from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ExchangeName = Literal["binance", "bybit", "okx"]
TimeframeName = Literal["1m", "5m", "15m", "1h", "4h", "1d"]
SignalKind = Literal["cross_exchange", "triangular", "mm_quote"]
SignalSide = Literal["buy", "sell", "hold"]
BookSide = Literal["bid", "ask"]
TradeSide = Literal["buy", "sell"]


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def normalize_symbol(value: str) -> str:
    return value.replace("/", "").replace(":", "").upper()


class BookLevel(BaseModel):
    model_config = ConfigDict(frozen=True)

    price: Annotated[float, Field(gt=0)]
    qty: Annotated[float, Field(ge=0)]


class TopOfBook(BaseModel):
    model_config = ConfigDict(frozen=True)

    exchange: ExchangeName
    symbol: str
    ts: datetime
    bid_price: Annotated[float, Field(gt=0)]
    bid_qty: Annotated[float, Field(ge=0)]
    ask_price: Annotated[float, Field(gt=0)]
    ask_qty: Annotated[float, Field(ge=0)]

    @field_validator("symbol")
    @classmethod
    def symbol_is_normalized(cls, value: str) -> str:
        return normalize_symbol(value)

    @field_validator("ts")
    @classmethod
    def timestamp_is_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)

    @property
    def mid_price(self) -> float:
        return (self.bid_price + self.ask_price) / 2


class OrderBookSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    exchange: ExchangeName
    symbol: str
    ts: datetime
    bids: list[BookLevel]
    asks: list[BookLevel]
    depth_level: Annotated[int, Field(gt=0)] = 1

    @field_validator("symbol")
    @classmethod
    def symbol_is_normalized(cls, value: str) -> str:
        return normalize_symbol(value)

    @field_validator("ts")
    @classmethod
    def timestamp_is_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)

    def top(self) -> TopOfBook | None:
        bids = [level for level in self.bids if level.qty > 0]
        asks = [level for level in self.asks if level.qty > 0]
        if not bids or not asks:
            return None
        best_bid = max(bids, key=lambda level: level.price)
        best_ask = min(asks, key=lambda level: level.price)
        if best_bid.price <= 0 or best_ask.price <= 0 or best_bid.price >= best_ask.price * 2:
            return None
        return TopOfBook(
            exchange=self.exchange,
            symbol=self.symbol,
            ts=self.ts,
            bid_price=best_bid.price,
            bid_qty=best_bid.qty,
            ask_price=best_ask.price,
            ask_qty=best_ask.qty,
        )


class FeeSchedule(BaseModel):
    model_config = ConfigDict(frozen=True)

    exchange: ExchangeName
    symbol: str
    maker_fee: Annotated[float, Field(ge=0)] = 0.001
    taker_fee: Annotated[float, Field(ge=0)] = 0.001
    min_qty: Annotated[float, Field(ge=0)] = 0.0
    min_notional: Annotated[float, Field(ge=0)] = 0.0
    withdrawal_fee: Annotated[float, Field(ge=0)] = 0.0
    confirmation_seconds: Annotated[int, Field(ge=0)] = 0

    @field_validator("symbol")
    @classmethod
    def symbol_is_normalized(cls, value: str) -> str:
        return normalize_symbol(value)


class CrossExchangeOpportunity(BaseModel):
    kind: Literal["cross_exchange"] = "cross_exchange"
    buy_exchange: ExchangeName
    sell_exchange: ExchangeName
    symbol: str
    buy_price: float
    sell_price: float
    qty: float
    gross_spread_pct: float
    net_spread_pct: float
    est_pnl_quote: float
    mode: Literal["spot_only", "transfer"] = "spot_only"


class TriangularLeg(BaseModel):
    pair: str
    side: TradeSide
    price: float
    qty: float
    from_asset: str
    to_asset: str


class TriangularOpportunity(BaseModel):
    kind: Literal["triangular"] = "triangular"
    exchange: ExchangeName
    legs: list[TriangularLeg]
    cycle_return_pct: float
    est_pnl_quote: float
    start_asset: str


class MMQuote(BaseModel):
    kind: Literal["mm_quote"] = "mm_quote"
    exchange: ExchangeName
    symbol: str
    fair_value: float
    bid_price: float
    ask_price: float
    bid_qty: float
    ask_qty: float
    inventory_qty: float = 0.0
    reason: str


class ArbSignal(BaseModel):
    model_config = ConfigDict(frozen=True)

    ts: datetime
    kind: SignalKind
    symbol: str
    side: SignalSide
    confidence: Annotated[float, Field(ge=0, le=1)]
    score: Annotated[float, Field(ge=-1, le=1)]
    payload: dict[str, Any]
    reason: str

    @field_validator("symbol")
    @classmethod
    def symbol_is_normalized(cls, value: str) -> str:
        return normalize_symbol(value)

    @field_validator("ts")
    @classmethod
    def timestamp_is_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)

    def redis_fields(self) -> dict[str, str]:
        return {
            "ts": self.ts.isoformat(),
            "kind": self.kind,
            "symbol": self.symbol,
            "side": self.side,
            "confidence": f"{self.confidence:.8f}",
            "score": f"{self.score:.8f}",
            "payload": json.dumps(self.payload, separators=(",", ":")),
            "reason": self.reason,
        }
