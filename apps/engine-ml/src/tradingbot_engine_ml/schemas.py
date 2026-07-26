from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ExchangeName = Literal["binance", "bybit", "okx"]
TimeframeName = Literal["1m", "5m", "15m", "1h", "4h", "1d"]
PredictedClass = Literal["buy", "sell", "hold"]


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class CandleRow(BaseModel):
    model_config = ConfigDict(frozen=True)

    ts: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    quote_volume: float = 0.0
    trades_count: int = 0

    @field_validator("ts")
    @classmethod
    def timestamp_is_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class PredictionRequest(BaseModel):
    exchange: ExchangeName = "binance"
    symbol: str
    timeframe: TimeframeName
    candles: list[CandleRow]


class MLPrediction(BaseModel):
    ts: datetime
    exchange: ExchangeName
    symbol: str
    timeframe: TimeframeName
    ml_signal: Annotated[float, Field(ge=-1, le=1)]
    ml_conf: Annotated[float, Field(ge=0, le=1)]
    predicted_class: PredictedClass
    predicted_return: float | None = None
    probabilities: dict[str, float]
    features: dict[str, float | None]
    model_version: str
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
            "ml_signal": f"{self.ml_signal:.8f}",
            "ml_conf": f"{self.ml_conf:.8f}",
            "predicted_class": self.predicted_class,
            "predicted_return": (
                "" if self.predicted_return is None else f"{self.predicted_return:.8f}"
            ),
            "prob_buy": f"{self.probabilities.get('buy', 0.0):.8f}",
            "prob_sell": f"{self.probabilities.get('sell', 0.0):.8f}",
            "prob_hold": f"{self.probabilities.get('hold', 0.0):.8f}",
            "model_version": self.model_version,
            "reason": self.reason,
        }


class ModelMetadata(BaseModel):
    symbol: str
    timeframe: TimeframeName
    algo: str
    version: int
    trained_at: datetime
    feature_list: list[str]
    metrics: dict[str, float]
    label_mapping: dict[str, int] = Field(default_factory=lambda: {"sell": -1, "hold": 0, "buy": 1})

    @field_validator("trained_at")
    @classmethod
    def trained_at_is_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class DriftReport(BaseModel):
    feature_psi: dict[str, float]
    max_psi: float
    drifted: bool
