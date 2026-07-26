from __future__ import annotations

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from tradingbot_engine_arb.schemas import ExchangeName, TimeframeName


def default_exchanges() -> list[ExchangeName]:
    return ["binance", "bybit"]


class MonitorConfig(BaseModel):
    exchanges: list[ExchangeName] = Field(default_factory=default_exchanges)
    symbols: list[str] = Field(
        default_factory=lambda: ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT"]
    )
    triangular_exchange: ExchangeName = "binance"
    triangular_symbols: list[str] = Field(
        default_factory=lambda: [
            "BTCUSDT",
            "ETHUSDT",
            "ETHBTC",
            "BNBUSDT",
            "BNBBTC",
            "SOLUSDT",
            "SOLBTC",
        ]
    )


class ThresholdConfig(BaseModel):
    default_net_spread_pct: float = 0.0015
    per_symbol_net_spread_pct: dict[str, float] = Field(default_factory=dict)
    triangular_return_pct: float = 0.001
    min_notional_quote: float = 25.0
    cooldown_seconds: float = 5.0

    def cross_threshold(self, symbol: str) -> float:
        return self.per_symbol_net_spread_pct.get(symbol.upper(), self.default_net_spread_pct)


class MarketMakerConfig(BaseModel):
    enabled: bool = True
    exchange: ExchangeName = "binance"
    symbol: str = "BTCUSDT"
    spread_pct: float = 0.001
    quote_qty: float = 0.001
    drift_threshold_pct: float = 0.0005
    stale_seconds: float = 15.0
    inventory_target_qty: float = 0.0
    inventory_skew_bps: float = 5.0


class EngineArbConfig(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="ENGINE_ARB_",
        env_nested_delimiter="__",
        extra="ignore",
    )

    database_url: str = "postgresql://trader:trader@localhost:5432/trading_bot?schema=public"
    redis_url: str = "redis://localhost:6379/0"
    consumer_group: str = "engine-arb"
    consumer_name: str = "engine-arb-1"
    signal_stream: str = "signal:arb"
    signal_maxlen: int = 5_000
    signal_timeframe: TimeframeName = "1m"
    block_ms: int = 2_000
    batch_count: int = 64
    metrics_port: int = 9093
    log_level: str = "INFO"
    kill_switch_key: str = "kill_switch:active"
    fee_cache_ttl_seconds: int = 86_400
    enable_transfer_arb: bool = False
    monitor: MonitorConfig = Field(default_factory=MonitorConfig)
    thresholds: ThresholdConfig = Field(default_factory=ThresholdConfig)
    market_maker: MarketMakerConfig = Field(default_factory=MarketMakerConfig)
