from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, cast

import yaml
from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from tradingbot_backtester.schemas import (
    BacktestMode,
    SameCandleConflict,
    SlippageModel,
    StrategyName,
    TAFilterMode,
    Timeframe,
    ensure_utc,
    normalize_symbol,
)

DEFAULT_STRATEGIES: list[StrategyName] = ["ta"]


class DateRange(BaseModel):
    start: datetime
    end: datetime

    @field_validator("start", "end")
    @classmethod
    def timestamp_is_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class StrategyWeights(BaseModel):
    ta: float = 0.30
    ml: float = 0.30
    arb: float = 0.25
    sentiment: float = 0.15

    def normalized_enabled(self, enabled: set[StrategyName]) -> dict[StrategyName, float]:
        raw = {
            "ta": self.ta,
            "ml": self.ml,
            "arb": self.arb,
            "sentiment": self.sentiment,
        }
        total = sum(abs(weight) for strategy, weight in raw.items() if strategy in enabled)
        if total <= 0:
            return cast(
                dict[StrategyName, float],
                {strategy: 0.0 for strategy in raw if strategy in enabled},
            )
        return {
            strategy: weight / total
            for strategy, weight in raw.items()
            if strategy in enabled
        }


class RiskParams(BaseModel):
    risk_per_trade_pct: float = 0.01
    max_daily_loss_pct: float = 0.03
    max_drawdown_pct: float = 0.10
    max_concurrent_positions: int = 5
    max_symbol_exposure_pct: float = 0.20
    atr_stop_multiplier: float = 1.5
    take_profit_r_multiple: float = 2.0
    default_atr_pct: float = 0.01
    lot_size: float = 0.0001
    min_qty: float = 0.0


class TAFilterParams(BaseModel):
    mode: TAFilterMode = "none"
    ema_period: int = 200
    min_history: int = 200


class BacktestConfig(BaseModel):
    date_range: DateRange
    symbols: list[str]
    timeframe: Timeframe = "5m"
    exchange: str = "binance"
    strategies_enabled: list[StrategyName] = Field(default_factory=lambda: list(DEFAULT_STRATEGIES))
    weights: StrategyWeights = Field(default_factory=StrategyWeights)
    threshold_buy: float = 0.60
    threshold_sell: float = -0.60
    ta_filter: TAFilterParams = Field(default_factory=TAFilterParams)
    risk_params: RiskParams = Field(default_factory=RiskParams)
    initial_capital: float = 10_000.0
    fee_rate: float = 0.0004
    maker_fee_rate: float = 0.0002
    slippage_model: SlippageModel = "fixed_bps"
    fixed_slippage_bps: float = 2.0
    atr_slippage_multiplier: float = 0.05
    mode: BacktestMode = "fresh_compute"
    same_candle_conflict: SameCandleConflict = SameCandleConflict.STOP_LOSS_FIRST
    rolling_window: int = 500
    random_seed: int = 42
    output_dir: Path = Path("reports")
    database_url: str | None = None
    report: bool = True
    signal_replay_table: str = "signals"

    @field_validator("symbols")
    @classmethod
    def symbols_are_normalized(cls, value: list[str]) -> list[str]:
        return [normalize_symbol(symbol) for symbol in value]

    @property
    def enabled_set(self) -> set[StrategyName]:
        return set(self.strategies_enabled)


class BacktesterEnv(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="BACKTESTER_", extra="ignore")

    database_url: str = "postgresql+asyncpg://trader:trader@localhost:5432/trading_bot"


def load_config(path: Path) -> BacktestConfig:
    raw_text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        payload = json.loads(raw_text)
    else:
        payload = yaml.safe_load(raw_text)
    if not isinstance(payload, dict):
        raise ValueError("backtest config must be a mapping")
    config = BacktestConfig.model_validate(payload)
    if config.database_url is None:
        env = BacktesterEnv()
        config = config.model_copy(update={"database_url": env.database_url})
    return config


def config_snapshot(config: BacktestConfig) -> dict[str, object]:
    return json.loads(config.model_dump_json())  # type: ignore[no-any-return]


def merge_cli_overrides(config: BacktestConfig, overrides: dict[str, Any]) -> BacktestConfig:
    clean = {key: value for key, value in overrides.items() if value is not None}
    return config.model_copy(update=clean)
