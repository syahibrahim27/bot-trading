from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from tradingbot_engine_ta.schemas import StrategySettings, TimeframeName


def default_timeframes() -> list[TimeframeName]:
    return ["1m"]


class Subscription(BaseModel):
    exchange: Literal["binance", "bybit", "okx"] = "binance"
    symbols: list[str] = Field(default_factory=lambda: ["BTCUSDT"])
    timeframes: list[TimeframeName] = Field(default_factory=default_timeframes)


class EngineConfig(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="ENGINE_TA_",
        env_nested_delimiter="__",
        extra="ignore",
    )

    database_url: str = "postgresql://trader:trader@localhost:5432/trading_bot?schema=public"
    redis_url: str = "redis://localhost:6379/0"
    consumer_group: str = "engine-ta"
    consumer_name: str = "engine-ta-1"
    signal_stream: str = "signal:ta"
    signal_maxlen: int = 10_000
    rolling_window: int = 500
    block_ms: int = 5_000
    batch_count: int = 32
    metrics_port: int = 9091
    log_level: str = "INFO"
    hot_reload_enabled: bool = True
    config_reload_seconds: float = 30
    subscription: Subscription = Field(default_factory=Subscription)
    strategy: StrategySettings = Field(default_factory=StrategySettings)
