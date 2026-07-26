from __future__ import annotations

from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SignalSide = Literal["buy", "sell", "hold"]
PositionSide = Literal["long", "short"]
StrategyName = Literal["ta", "ml", "arb", "sentiment"]
Timeframe = Literal["1m", "5m", "15m", "1h"]
BacktestMode = Literal["signal_replay", "fresh_compute"]
SlippageModel = Literal["fixed_bps", "atr_based"]
OrderType = Literal["limit", "market"]
OrderAction = Literal["open", "close", "reverse"]
TAFilterMode = Literal["none", "long_only", "ema200", "ema200_long_only"]


class SameCandleConflict(StrEnum):
    STOP_LOSS_FIRST = "stop_loss_first"
    TAKE_PROFIT_FIRST = "take_profit_first"


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def normalize_symbol(value: str) -> str:
    return value.replace("/", "").replace(":", "").upper()


class Candle(BaseModel):
    model_config = ConfigDict(frozen=True)

    ts: datetime
    exchange: str = "binance"
    symbol: str
    timeframe: Timeframe
    open: Annotated[float, Field(gt=0)]
    high: Annotated[float, Field(gt=0)]
    low: Annotated[float, Field(gt=0)]
    close: Annotated[float, Field(gt=0)]
    volume: Annotated[float, Field(ge=0)] = 0.0
    quote_volume: Annotated[float, Field(ge=0)] = 0.0

    @field_validator("ts")
    @classmethod
    def timestamp_is_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)

    @field_validator("symbol")
    @classmethod
    def symbol_is_normalized(cls, value: str) -> str:
        return normalize_symbol(value)


class OrderbookSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    ts: datetime
    exchange: str
    symbol: str
    bids: list[tuple[float, float]]
    asks: list[tuple[float, float]]

    @field_validator("ts")
    @classmethod
    def timestamp_is_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class StrategySignal(BaseModel):
    model_config = ConfigDict(frozen=True)

    ts: datetime
    strategy: StrategyName
    symbol: str
    score: Annotated[float, Field(ge=-1, le=1)]
    confidence: Annotated[float, Field(ge=0, le=1)]
    side: SignalSide = "hold"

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
    score: Annotated[float, Field(ge=-1, le=1)]
    confidence: Annotated[float, Field(ge=0, le=1)]
    contributors: dict[StrategyName, float]
    reason: str

    @field_validator("ts")
    @classmethod
    def timestamp_is_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class ExecutionPlan(BaseModel):
    model_config = ConfigDict(frozen=True)

    ts: datetime
    symbol: str
    action: OrderAction
    side: PositionSide
    qty: Annotated[float, Field(gt=0)]
    order_type: OrderType
    limit_price: Annotated[float, Field(gt=0)]
    stop_loss: Annotated[float, Field(gt=0)]
    take_profit: Annotated[float, Field(gt=0)]
    reason: str

    @field_validator("ts")
    @classmethod
    def timestamp_is_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class Position(BaseModel):
    symbol: str
    side: PositionSide
    qty: Annotated[float, Field(gt=0)]
    entry_price: Annotated[float, Field(gt=0)]
    entry_ts: datetime
    stop_loss: Annotated[float, Field(gt=0)]
    take_profit: Annotated[float, Field(gt=0)]
    fees_paid: Annotated[float, Field(ge=0)] = 0.0


class Trade(BaseModel):
    symbol: str
    side: PositionSide
    qty: float
    entry_ts: datetime
    exit_ts: datetime
    entry_price: float
    exit_price: float
    gross_pnl: float
    fees: float
    net_pnl: float
    return_pct: float
    reason: str

    @property
    def hold_minutes(self) -> float:
        return max((self.exit_ts - self.entry_ts).total_seconds() / 60.0, 0.0)


class EquityPoint(BaseModel):
    ts: datetime
    equity: float
    cash: float
    unrealized_pnl: float
    positions: int


class DailyPnl(BaseModel):
    day: date
    equity: float
    pnl: float
    trades: int


class BacktestResult(BaseModel):
    run_id: str
    config_snapshot: dict[str, object]
    equity_curve: list[EquityPoint]
    trades: list[Trade]
    daily_pnl: list[DailyPnl]
    metrics: dict[str, float]
    contribution_breakdown: dict[str, float]
    report_path: str | None = None


class CompareRow(BaseModel):
    run_id: str
    total_return: float
    sharpe: float
    max_drawdown: float
    trade_count: int
    win_rate: float
