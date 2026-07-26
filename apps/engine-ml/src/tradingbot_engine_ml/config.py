from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from tradingbot_engine_ml.schemas import ExchangeName, TimeframeName


class EngineMLConfig(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="ENGINE_ML_",
        env_nested_delimiter="__",
        extra="ignore",
    )

    database_url: str = "postgresql://trader:trader@localhost:5432/trading_bot?schema=public"
    redis_url: str = "redis://localhost:6379/0"
    model_root: Path = Path("../../ml/models")
    mlflow_tracking_uri: str = "file:../../ml/mlruns"
    exchange: ExchangeName = "binance"
    symbol: str = "BTCUSDT"
    timeframe: TimeframeName = "5m"
    algo: str = "xgb"
    consumer_group: str = "engine-ml"
    consumer_name: str = "engine-ml-1"
    signal_stream: str = "signal:ml"
    signal_maxlen: int = 10_000
    rolling_window: int = 500
    block_ms: int = 5_000
    batch_count: int = 32
    model_freshness_days: int = 14
    confidence_threshold: float = 0.60
    metrics_port: int = 9092
    api_host: str = "0.0.0.0"
    api_port: int = 8082
    config_reload_seconds: float = 30.0
    log_level: str = "INFO"
    drift_psi_threshold: float = 0.25
    random_seed: int = 42
    feature_list: list[str] = Field(default_factory=list)
