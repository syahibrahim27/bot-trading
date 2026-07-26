from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def default_timeframes() -> list[Literal["1m", "5m", "15m", "1h"]]:
    return ["1m", "5m", "15m", "1h"]


class SubscriptionConfig(BaseModel):
    symbols: list[str] = Field(default_factory=lambda: ["BTCUSDT"])
    timeframes: list[Literal["1m", "5m", "15m", "1h"]] = Field(default_factory=default_timeframes)
    trades: bool = True
    depth: bool = True
    book_ticker: bool = True
    depth_level: int = 20


class ExchangeConfig(BaseModel):
    name: Literal["binance", "bybit", "okx"]
    enabled: bool = True
    testnet: bool = True
    subscription: SubscriptionConfig = Field(default_factory=SubscriptionConfig)


class BatchConfig(BaseModel):
    candle_size: int = 200
    trade_size: int = 1_000
    depth_size: int = 250
    flush_interval_ms: int = 500


class StreamRetentionConfig(BaseModel):
    candle_maxlen: int = 10_000
    live_candle_maxlen: int = 5_000
    tick_maxlen: int = 50_000
    depth_maxlen: int = 1_000


class WatchdogConfig(BaseModel):
    candle_seconds: float = 90
    trade_seconds: float = 30
    depth_seconds: float = 10
    book_ticker_seconds: float = 10


class RateLimitConfig(BaseModel):
    binance_per_second: float = 8
    bybit_per_second: float = 5
    okx_per_second: float = 5
    burst: int = 10


class IngestorConfig(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="INGESTOR_",
        env_nested_delimiter="__",
        extra="ignore",
    )

    database_url: str = "postgresql://trader:trader@localhost:5432/trading_bot?schema=public"
    redis_url: str = "redis://localhost:6379/0"
    yaml_config: Path | None = None
    mode: Literal["testnet", "live"] = "testnet"
    log_level: str = "INFO"
    metrics_port: int = 9090
    health_port: int = 8080
    backfill_enabled: bool = True
    exchanges: list[ExchangeConfig] = Field(
        default_factory=lambda: [ExchangeConfig(name="binance")]
    )
    batch: BatchConfig = Field(default_factory=BatchConfig)
    retention: StreamRetentionConfig = Field(default_factory=StreamRetentionConfig)
    watchdog: WatchdogConfig = Field(default_factory=WatchdogConfig)
    rate_limit: RateLimitConfig = Field(default_factory=RateLimitConfig)

    @classmethod
    def load(cls) -> IngestorConfig:
        settings = cls()
        if settings.yaml_config is None:
            return settings
        with settings.yaml_config.open("r", encoding="utf-8") as handle:
            data = yaml.safe_load(handle) or {}
        return cls.model_validate({**settings.model_dump(), **data})
