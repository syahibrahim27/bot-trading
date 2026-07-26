from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ExchangeName = Literal["binance", "bybit", "okx"]
TimeframeName = Literal["1m", "5m", "15m", "1h", "4h", "1d"]
TradeSide = Literal["buy", "sell"]
BookSideLevel = tuple[Decimal, Decimal]


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class MarketDataModel(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    exchange: ExchangeName
    symbol: str

    @field_validator("symbol")
    @classmethod
    def normalize_symbol(cls, value: str) -> str:
        return value.replace("/", "").replace(":", "").upper()


class UnifiedCandle(MarketDataModel):
    timeframe: TimeframeName
    open_time: datetime
    close_time: datetime
    o: Annotated[Decimal, Field(gt=0)]
    h: Annotated[Decimal, Field(gt=0)]
    l: Annotated[Decimal, Field(gt=0)]
    c: Annotated[Decimal, Field(gt=0)]
    v: Annotated[Decimal, Field(ge=0)]
    quote_v: Annotated[Decimal, Field(ge=0)] = Decimal("0")
    trades_count: Annotated[int, Field(ge=0)] = 0
    is_closed: bool

    @field_validator("open_time", "close_time")
    @classmethod
    def timestamps_are_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class UnifiedTrade(MarketDataModel):
    ts: datetime
    price: Annotated[Decimal, Field(gt=0)]
    qty: Annotated[Decimal, Field(gt=0)]
    side: TradeSide
    trade_id: int

    @field_validator("ts")
    @classmethod
    def timestamp_is_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class UnifiedDepth(MarketDataModel):
    ts: datetime
    bids: list[BookSideLevel]
    asks: list[BookSideLevel]
    depth_level: Annotated[int, Field(gt=0)]

    @field_validator("ts")
    @classmethod
    def timestamp_is_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class UnifiedBookTicker(MarketDataModel):
    ts: datetime
    bid_price: Annotated[Decimal, Field(gt=0)]
    bid_qty: Annotated[Decimal, Field(ge=0)]
    ask_price: Annotated[Decimal, Field(gt=0)]
    ask_qty: Annotated[Decimal, Field(ge=0)]

    @field_validator("ts")
    @classmethod
    def timestamp_is_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)
