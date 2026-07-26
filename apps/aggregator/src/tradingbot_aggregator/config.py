from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from tradingbot_aggregator.schemas import StrategyName, TradingMode


def default_allowed_final_sides() -> list[Literal["buy", "sell"]]:
    return ["buy", "sell"]


def default_core_confirmation_strategies() -> list[StrategyName]:
    return ["ta", "ml"]


class StrategyWeights(BaseModel):
    ta: float = 0.30
    ml: float = 0.30
    arb: float = 0.25
    sentiment: float = 0.15


class AggregatorSettings(BaseModel):
    weights: StrategyWeights = Field(default_factory=StrategyWeights)
    threshold_buy: float = 0.60
    threshold_sell: float = -0.60
    require_core_confirmation: bool = False
    core_confirmation_strategies: list[StrategyName] = Field(
        default_factory=default_core_confirmation_strategies
    )
    core_min_confidence: float = 0.0
    core_min_abs_score: float = 0.0
    stale_ttl_seconds: dict[str, int] = Field(
        default_factory=lambda: {"ta": 300, "ml": 300, "arb": 30, "sentiment": 600}
    )
    anti_flap_seconds: float = 60
    anti_flap_multiplier: float = 1.5
    post_open_cooldown_seconds: float = 300


class RiskSettings(BaseModel):
    initial_equity: float = 10_000.0
    risk_per_trade_pct: float = 0.01
    leverage: float = 1.0
    max_leverage: float = 1.0
    max_daily_loss_pct: float = 0.03
    max_drawdown_pct: float = 0.10
    max_concurrent_positions: int = 5
    max_correlated_positions: int = 5
    correlated_symbols: list[str] = Field(
        default_factory=lambda: ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
    )
    max_symbol_exposure_pct: float = 0.20
    loss_streak_limit: int = 3
    loss_streak_pause_seconds: float = 3600
    slippage_spread_pct: float = 0.005
    market_slippage_guard_pct: float = 0.003
    atr_stop_multiplier: float = 1.5
    take_profit_r_multiple: float = 2.0
    breakeven_trigger_r: float = 0.8
    breakeven_buffer_atr: float = 0.05
    trailing_stop_enabled: bool = True
    trailing_stop_activation_r: float = 1.0
    trailing_stop_atr_multiplier: float = 1.2
    time_stop_minutes: float = 90.0
    time_stop_min_r: float = 0.15
    default_atr_pct: float = 0.01
    lot_size: float = 0.0001
    min_qty: float = 0.0


class PaperSettings(BaseModel):
    taker_fee: float = 0.0004
    maker_fee: float = 0.0002


class EngineConfig(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="AGGREGATOR_",
        env_nested_delimiter="__",
        extra="ignore",
    )

    database_url: str = "postgresql://trader:trader@localhost:5432/trading_bot?schema=public"
    redis_url: str = "redis://localhost:6379/0"
    consumer_group: str = "aggregator"
    consumer_name: str = "aggregator-1"
    mode: TradingMode = "paper"
    dry_run: bool = False
    account_type: Literal["spot", "futures"] = "spot"
    exchange: str = "binance"
    symbols: list[str] = Field(default_factory=lambda: ["BTCUSDT", "ETHUSDT"])
    allowed_final_sides: list[Literal["buy", "sell"]] = Field(
        default_factory=default_allowed_final_sides
    )
    input_streams: list[str] = Field(
        default_factory=lambda: ["signal:ta", "signal:ml", "signal:arb", "signal:sentiment"]
    )
    final_stream: str = "signal:final"
    signal_maxlen: int = 10_000
    block_ms: int = 5_000
    batch_count: int = 64
    metrics_port: int = 9095
    log_level: str = "INFO"
    kill_switch_key: str = "kill_switch:active"
    config_reload_seconds: float = 30
    reconciliation_seconds: float = 300
    aggregator: AggregatorSettings = Field(default_factory=AggregatorSettings)
    risk: RiskSettings = Field(default_factory=RiskSettings)
    paper: PaperSettings = Field(default_factory=PaperSettings)
