from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ExchangeName = Literal["binance", "bybit", "okx"]
TimeframeName = Literal["1m", "5m", "15m", "1h", "4h", "1d"]
SignalSide = Literal["buy", "sell", "hold"]
StrategyProfile = Literal["composite", "fast_ma", "smart_aggressive"]
TAFilterMode = Literal["none", "long_only", "ema200", "ema200_long_only"]


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class Candle(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    exchange: ExchangeName
    symbol: str
    timeframe: TimeframeName
    open_time: datetime
    close_time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal
    quote_volume: Decimal = Decimal("0")
    trades_count: int = 0

    @field_validator("symbol")
    @classmethod
    def normalize_symbol(cls, value: str) -> str:
        return value.replace("/", "").replace(":", "").upper()

    @field_validator("open_time", "close_time")
    @classmethod
    def timestamps_are_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class IndicatorSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    values: dict[str, float | None]


class PatternResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    direction: SignalSide
    strength: Annotated[float, Field(ge=0, le=1)] = 1.0


class StrategyWeights(BaseModel):
    trend: float = 0.3
    momentum: float = 0.25
    macd: float = 0.2
    volatility: float = 0.1
    pattern: float = 0.15
    divergence: float = 0.2

    def normalized(self) -> StrategyWeights:
        total = sum(self.model_dump().values())
        if total <= 0:
            return self
        return StrategyWeights(**{key: value / total for key, value in self.model_dump().items()})


class StrategySettings(BaseModel):
    profile: StrategyProfile = "composite"
    weights: StrategyWeights = Field(default_factory=StrategyWeights)
    threshold_buy: float = 0.25
    threshold_sell: float = -0.25
    min_confidence: float = 0.05
    filter_mode: TAFilterMode = "none"
    filter_ema_period: int = 200
    filter_min_history: int = 200
    min_adx: float = 12.0
    min_bb_bandwidth: float = 0.0
    min_atr_pct: float = 0.0
    max_ema20_atr_distance: float = 1.6


class TASignal(BaseModel):
    model_config = ConfigDict(frozen=True)

    ts: datetime
    exchange: ExchangeName
    symbol: str
    timeframe: TimeframeName
    ta_signal: Annotated[float, Field(ge=-1, le=1)]
    ta_conf: Annotated[float, Field(ge=0, le=1)]
    side: SignalSide
    indicators: dict[str, float | None]
    patterns: list[str]
    reason: str

    @field_validator("ts")
    @classmethod
    def timestamp_is_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)

    def redis_fields(self) -> dict[str, str]:
        return {
            "ts": self.ts.isoformat(),
            "exchange": self.exchange,
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "ta_signal": f"{self.ta_signal:.8f}",
            "ta_conf": f"{self.ta_conf:.8f}",
            "side": self.side,
            "indicators": self.model_dump_json(include={"indicators"}),
            "patterns": self.model_dump_json(include={"patterns"}),
            "reason": self.reason,
        }


class BacktestPoint(BaseModel):
    ts: datetime
    ta_signal: float
    side: SignalSide
    equity: float


JsonDict = dict[str, Any]
