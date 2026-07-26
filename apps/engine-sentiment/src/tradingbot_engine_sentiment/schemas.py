from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SourceName = Literal["cryptopanic", "coindesk", "decrypt", "twitter", "reddit"]
SentimentLabel = Literal["bullish", "bearish", "neutral"]
SignalSide = Literal["buy", "sell", "hold"]
TimeframeName = Literal["1m", "5m", "15m", "1h", "4h", "1d"]


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class NormalizedItem(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    id: str
    source: SourceName
    ts: datetime
    title: str
    body: str = ""
    url: str
    raw_tickers: list[str] = Field(default_factory=list)

    @field_validator("ts")
    @classmethod
    def timestamp_is_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)

    @property
    def text(self) -> str:
        return f"{self.title}\n{self.body}".strip()


class ScoredItem(BaseModel):
    item: NormalizedItem
    symbols: list[str]
    label: SentimentLabel
    score: Annotated[float, Field(ge=-1, le=1)]
    confidence: Annotated[float, Field(ge=0, le=1)]
    rationale: str


class SymbolSentiment(BaseModel):
    ts: datetime
    symbol: str
    sentiment_score: Annotated[float, Field(ge=-1, le=1)]
    confidence: Annotated[float, Field(ge=0, le=1)]
    item_count: Annotated[int, Field(ge=0)]
    sources: dict[str, int]
    top_items: list[str]

    @field_validator("ts")
    @classmethod
    def timestamp_is_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class SentimentSignal(BaseModel):
    ts: datetime
    symbol: str
    sentiment_score: Annotated[float, Field(ge=-1, le=1)]
    sentiment_conf: Annotated[float, Field(ge=0, le=1)]
    side: SignalSide
    item_count: int
    sources: dict[str, int]
    top_items: list[str]
    reason: str

    @field_validator("ts")
    @classmethod
    def timestamp_is_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)

    def redis_fields(self) -> dict[str, str]:
        return {
            "ts": self.ts.isoformat(),
            "symbol": self.symbol,
            "sentiment_score": f"{self.sentiment_score:.8f}",
            "sentiment_conf": f"{self.sentiment_conf:.8f}",
            "side": self.side,
            "item_count": str(self.item_count),
            "sources": json.dumps(self.sources, separators=(",", ":")),
            "top_items": json.dumps(self.top_items, separators=(",", ":")),
            "reason": self.reason,
        }


JsonDict = dict[str, Any]
