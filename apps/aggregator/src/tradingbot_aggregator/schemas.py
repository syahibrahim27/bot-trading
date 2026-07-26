from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

StrategyName = Literal["ta", "ml", "arb", "sentiment"]
TradingMode = Literal["paper", "live"]
SignalSide = Literal["buy", "sell", "hold"]
PositionSide = Literal["long", "short"]
ExecutionAction = Literal["open", "close", "reverse", "skip"]
EntryType = Literal["limit", "market"]
OrderStatus = Literal["pending", "submitted", "filled", "cancelled", "rejected", "error"]


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def normalize_symbol(value: str) -> str:
    return value.replace("/", "").replace(":", "").upper()


class StrategySignal(BaseModel):
    model_config = ConfigDict(frozen=True)

    ts: datetime
    strategy: StrategyName
    symbol: str
    score: Annotated[float, Field(ge=-1, le=1)]
    confidence: Annotated[float, Field(ge=0, le=1)]
    side: SignalSide = "hold"
    raw: dict[str, Any] = Field(default_factory=dict)

    @field_validator("ts")
    @classmethod
    def timestamp_is_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)

    @field_validator("symbol")
    @classmethod
    def symbol_is_normalized(cls, value: str) -> str:
        return normalize_symbol(value)


class FinalSignal(BaseModel):
    model_config = ConfigDict(frozen=True)

    ts: datetime
    symbol: str
    side: Literal["buy", "sell"]
    final_score: Annotated[float, Field(ge=-1, le=1)]
    confidence: Annotated[float, Field(ge=0, le=1)]
    contributors: dict[StrategyName, float]
    reason: str

    @field_validator("ts")
    @classmethod
    def timestamp_is_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)

    @field_validator("symbol")
    @classmethod
    def symbol_is_normalized(cls, value: str) -> str:
        return normalize_symbol(value)

    def redis_fields(self) -> dict[str, str]:
        return {
            "ts": self.ts.isoformat(),
            "symbol": self.symbol,
            "side": self.side,
            "final_score": f"{self.final_score:.8f}",
            "confidence": f"{self.confidence:.8f}",
            "contributors": json.dumps(self.contributors, separators=(",", ":")),
            "reason": self.reason,
        }


class PositionState(BaseModel):
    symbol: str
    side: PositionSide
    qty: Annotated[float, Field(gt=0)]
    avg_entry: Annotated[float, Field(gt=0)]
    current_price: Annotated[float, Field(gt=0)]
    unrealized_pnl: float = 0.0
    mode: TradingMode = "paper"

    @field_validator("symbol")
    @classmethod
    def symbol_is_normalized(cls, value: str) -> str:
        return normalize_symbol(value)


class PortfolioState(BaseModel):
    equity: Annotated[float, Field(gt=0)]
    open_day_equity: Annotated[float, Field(gt=0)]
    all_time_high_equity: Annotated[float, Field(gt=0)]
    positions: list[PositionState] = Field(default_factory=list)
    recent_trade_pnls: list[float] = Field(default_factory=list)
    loss_pause_until: datetime | None = None


class MarketSnapshot(BaseModel):
    symbol: str
    best_bid: Annotated[float, Field(gt=0)]
    best_ask: Annotated[float, Field(gt=0)]
    atr: Annotated[float, Field(gt=0)]
    lot_size: Annotated[float, Field(gt=0)] = 0.0001
    min_qty: Annotated[float, Field(ge=0)] = 0.0

    @field_validator("symbol")
    @classmethod
    def symbol_is_normalized(cls, value: str) -> str:
        return normalize_symbol(value)

    @property
    def mid(self) -> float:
        return (self.best_bid + self.best_ask) / 2

    @property
    def spread_pct(self) -> float:
        return (self.best_ask - self.best_bid) / self.mid


class ExecutionPlan(BaseModel):
    symbol: str
    action: ExecutionAction
    side: PositionSide
    qty: Annotated[float, Field(ge=0)]
    entry_type: EntryType
    limit_price: Annotated[float, Field(gt=0)]
    stop_loss: Annotated[float, Field(gt=0)]
    take_profit: Annotated[float, Field(gt=0)]
    leverage: Annotated[float, Field(ge=1)] = 1.0
    mode: TradingMode
    urgent: bool = False
    reason: str

    @field_validator("symbol")
    @classmethod
    def symbol_is_normalized(cls, value: str) -> str:
        return normalize_symbol(value)


class RiskRejection(BaseModel):
    symbol: str
    reason: str
    detail: str


class OrderIntent(BaseModel):
    client_order_id: str
    symbol: str
    side: Literal["buy", "sell"]
    qty: float
    price: float
    mode: TradingMode
    status: OrderStatus = "pending"


class Fill(BaseModel):
    client_order_id: str
    symbol: str
    side: Literal["buy", "sell"]
    qty: float
    price: float
    fee: float
    mode: TradingMode
    ts: datetime

    @field_validator("ts")
    @classmethod
    def timestamp_is_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)
