from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime

import numpy as np
import pandas as pd

from tradingbot_backtester.aggregator_sim import (
    BacktestSimulator,
    aggregate_strategy_signals,
    average_true_range,
    deterministic_run_id,
)
from tradingbot_backtester.config import BacktestConfig, config_snapshot
from tradingbot_backtester.data_loader import CandleDataLoader, create_engine
from tradingbot_backtester.engine_adapter import EngineAdapter
from tradingbot_backtester.metrics import compute_metrics
from tradingbot_backtester.report import generate_report
from tradingbot_backtester.schemas import BacktestResult, Candle, StrategySignal


@dataclass(frozen=True)
class CandleEvent:
    ts: datetime
    symbol: str
    candle: Candle


def build_event_stream(frames: dict[str, pd.DataFrame]) -> list[CandleEvent]:
    events: list[CandleEvent] = []
    for symbol, frame in frames.items():
        for row in frame.itertuples(index=True):
            ts = pd.Timestamp(row.Index).to_pydatetime()
            events.append(
                CandleEvent(
                    ts=ts,
                    symbol=symbol,
                    candle=Candle(
                        ts=ts,
                        exchange=str(row.exchange),
                        symbol=symbol,
                        timeframe=str(row.timeframe),  # type: ignore[arg-type]
                        open=float(row.open),
                        high=float(row.high),
                        low=float(row.low),
                        close=float(row.close),
                        volume=float(row.volume),
                        quote_volume=float(row.quote_volume),
                    ),
                )
            )
    return sorted(events, key=lambda event: (event.ts, event.symbol))


class BacktestRunner:
    def __init__(
        self,
        config: BacktestConfig,
        *,
        frames: dict[str, pd.DataFrame] | None = None,
        replay_signals: dict[tuple[str, datetime], list[StrategySignal]] | None = None,
    ) -> None:
        self.config = config
        self.frames = frames
        self.replay_signals = replay_signals or {}
        self.adapter = EngineAdapter(
            exchange=config.exchange,
            timeframe=config.timeframe,
            ta_filter=config.ta_filter,
        )

    async def run(self) -> BacktestResult:
        np.random.seed(self.config.random_seed)
        frames = self.frames
        if frames is None:
            if self.config.database_url is None:
                raise ValueError("database_url is required when frames are not provided")
            loader = CandleDataLoader(create_engine(self.config.database_url))
            try:
                frames = await loader.load_candles(
                    exchange=self.config.exchange,
                    symbols=self.config.symbols,
                    timeframe=self.config.timeframe,
                    start=self.config.date_range.start,
                    end=self.config.date_range.end,
                )
                if self.config.mode == "signal_replay":
                    self.replay_signals = await loader.load_signals(
                        symbols=self.config.symbols,
                        timeframe=self.config.timeframe,
                        start=self.config.date_range.start,
                        end=self.config.date_range.end,
                        strategies=self.config.strategies_enabled,
                    )
            finally:
                await loader.close()

        result = self.run_with_frames(frames)
        if self.config.report:
            path = generate_report(result, self.config.output_dir)
            result = result.model_copy(update={"report_path": str(path)})
        return result

    def run_with_frames(self, frames: dict[str, pd.DataFrame]) -> BacktestResult:
        simulator = BacktestSimulator(self.config)
        rolling: dict[str, pd.DataFrame] = {
            symbol: frame.iloc[0:0].copy()
            for symbol, frame in frames.items()
        }
        events = build_event_stream(frames)
        latest_marks: dict[str, float] = {}

        for event in events:
            candle = event.candle
            rolling[event.symbol] = pd.concat(
                [rolling[event.symbol], frame_from_candle(candle)]
            ).tail(self.config.rolling_window)
            latest_marks[event.symbol] = candle.close
            simulator.process_candle_exits(candle)
            signals = self._signals_for_event(rolling[event.symbol], event.symbol, event.ts)
            final_signal = aggregate_strategy_signals(signals, self.config)
            simulator.record_contributions(final_signal)
            if final_signal is not None:
                atr = average_true_range(
                    rolling[event.symbol],
                    self.config.risk_params.default_atr_pct,
                )
                plan = simulator.validate_signal(final_signal, candle, atr)
                if plan is not None:
                    simulator.execute_plan(plan, candle)
            simulator.mark_to_market(event.ts, latest_marks)

        close_remaining_positions(simulator, latest_marks)
        if events:
            simulator.mark_to_market(events[-1].ts, latest_marks)
        snapshot = config_snapshot(self.config)
        run_id = deterministic_run_id(stable_hash(snapshot))
        metrics = compute_metrics(
            simulator.portfolio.equity_points,
            simulator.portfolio.trades,
            self.config.timeframe,
        )
        return BacktestResult(
            run_id=run_id,
            config_snapshot=snapshot,
            equity_curve=simulator.portfolio.equity_points,
            trades=simulator.portfolio.trades,
            daily_pnl=simulator.portfolio.daily_pnl,
            metrics=metrics,
            contribution_breakdown=simulator.contribution_breakdown(),
        )

    def _signals_for_event(
        self,
        frame: pd.DataFrame,
        symbol: str,
        ts: datetime,
    ) -> list[StrategySignal]:
        if self.config.mode == "signal_replay":
            return self.replay_signals.get((symbol, ts), [])
        signals: list[StrategySignal] = []
        enabled = self.config.enabled_set
        if "ta" in enabled:
            signals.append(self.adapter.evaluate_ta(frame, symbol))
        if "ml" in enabled:
            signals.append(self.adapter.evaluate_ml(frame, symbol))
        if "arb" in enabled:
            signals.append(self.adapter.empty_signal(frame, symbol, "arb"))
        if "sentiment" in enabled:
            signals.append(self.adapter.empty_signal(frame, symbol, "sentiment"))
        return signals


def frame_from_candle(candle: Candle) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "ts": candle.ts,
                "exchange": candle.exchange,
                "symbol": candle.symbol,
                "timeframe": candle.timeframe,
                "open": candle.open,
                "high": candle.high,
                "low": candle.low,
                "close": candle.close,
                "volume": candle.volume,
                "quote_volume": candle.quote_volume,
            }
        ],
        index=pd.DatetimeIndex([candle.ts], name="ts"),
    )


def close_remaining_positions(simulator: BacktestSimulator, marks: dict[str, float]) -> None:
    for position in list(simulator.portfolio.positions.values()):
        mark = marks.get(position.symbol, position.entry_price)
        last_ts = (
            simulator.portfolio.equity_points[-1].ts
            if simulator.portfolio.equity_points
            else position.entry_ts
        )
        simulator.close_position(position, last_ts, mark, "end_of_backtest")


def stable_hash(payload: dict[str, object]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
