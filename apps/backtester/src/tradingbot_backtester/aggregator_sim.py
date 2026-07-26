from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from math import floor
from uuid import NAMESPACE_URL, uuid5

import pandas as pd

from tradingbot_backtester.config import BacktestConfig
from tradingbot_backtester.schemas import (
    Candle,
    DailyPnl,
    EquityPoint,
    ExecutionPlan,
    FinalSignal,
    Position,
    PositionSide,
    SameCandleConflict,
    SignalSide,
    StrategyName,
    StrategySignal,
    Trade,
)


@dataclass
class Portfolio:
    initial_capital: float
    cash: float
    positions: dict[str, Position] = field(default_factory=dict)
    trades: list[Trade] = field(default_factory=list)
    equity_points: list[EquityPoint] = field(default_factory=list)
    daily_pnl: list[DailyPnl] = field(default_factory=list)
    all_time_high: float = 0.0
    open_day_equity: float = 0.0
    current_day: date | None = None

    @classmethod
    def create(cls, initial_capital: float) -> Portfolio:
        return cls(
            initial_capital=initial_capital,
            cash=initial_capital,
            all_time_high=initial_capital,
            open_day_equity=initial_capital,
        )

    def equity(self, marks: dict[str, float]) -> float:
        return self.cash + self.unrealized_pnl(marks)

    def unrealized_pnl(self, marks: dict[str, float]) -> float:
        total = 0.0
        for symbol, position in self.positions.items():
            mark = marks.get(symbol, position.entry_price)
            total += pnl_for(position.side, position.qty, position.entry_price, mark)
        return total


def aggregate_strategy_signals(
    signals: list[StrategySignal],
    config: BacktestConfig,
) -> FinalSignal | None:
    if not signals:
        return None
    enabled = config.enabled_set
    weights = config.weights.normalized_enabled(enabled)
    contributors: dict[StrategyName, float] = {
        "ta": 0.0,
        "ml": 0.0,
        "arb": 0.0,
        "sentiment": 0.0,
    }
    confidence_terms: list[float] = []
    symbol = signals[0].symbol
    ts = signals[0].ts
    for signal in signals:
        if signal.strategy not in enabled:
            continue
        contributors[signal.strategy] = signal.score
        confidence_terms.append(signal.confidence * abs(weights.get(signal.strategy, 0.0)))
    score = sum(weights.get(strategy, 0.0) * value for strategy, value in contributors.items())
    side: SignalSide
    if score >= config.threshold_buy:
        side = "buy"
    elif score <= config.threshold_sell:
        side = "sell"
    else:
        return None
    total_weight = max(sum(abs(weight) for weight in weights.values()), 1e-12)
    confidence = min(max(sum(confidence_terms) / total_weight, 0.0), 1.0)
    reason = "; ".join(f"{name}={value:.3f}" for name, value in contributors.items())
    return FinalSignal(
        ts=ts,
        symbol=symbol,
        side=side,
        score=max(-1.0, min(1.0, score)),
        confidence=confidence,
        contributors=contributors,
        reason=reason,
    )


class BacktestSimulator:
    def __init__(self, config: BacktestConfig) -> None:
        self.config = config
        self.portfolio = Portfolio.create(config.initial_capital)
        self.last_marks: dict[str, float] = {}
        self.contribution_sums: dict[str, float] = {
            "ta": 0.0,
            "ml": 0.0,
            "arb": 0.0,
            "sentiment": 0.0,
        }
        self.contribution_count = 0

    def process_candle_exits(self, candle: Candle) -> None:
        position = self.portfolio.positions.get(candle.symbol)
        if position is None:
            return
        exit_price, reason = stop_or_take_profit(position, candle, self.config.same_candle_conflict)
        if exit_price is not None:
            self.close_position(position, candle.ts, exit_price, reason)

    def validate_signal(
        self,
        signal: FinalSignal,
        candle: Candle,
        atr: float,
    ) -> ExecutionPlan | None:
        if len(self.portfolio.positions) >= self.config.risk_params.max_concurrent_positions:
            if signal.symbol not in self.portfolio.positions:
                return None
        existing = self.portfolio.positions.get(signal.symbol)
        desired_side: PositionSide = "long" if signal.side == "buy" else "short"
        if existing is not None and existing.side == desired_side:
            return None
        equity = self.portfolio.equity(self.last_marks)
        if self.portfolio.open_day_equity > 0:
            daily_loss = (equity - self.portfolio.open_day_equity) / self.portfolio.open_day_equity
            if daily_loss <= -self.config.risk_params.max_daily_loss_pct:
                return None
        if self.portfolio.all_time_high > 0:
            drawdown = (equity - self.portfolio.all_time_high) / self.portfolio.all_time_high
            if drawdown <= -self.config.risk_params.max_drawdown_pct:
                return None
        entry = candle.close
        stop_loss = stop_for_side(
            entry,
            atr,
            desired_side,
            self.config.risk_params.atr_stop_multiplier,
        )
        take_profit = take_profit_for_side(
            entry,
            stop_loss,
            desired_side,
            self.config.risk_params.take_profit_r_multiple,
        )
        qty = position_size(
            equity=equity,
            risk_pct=self.config.risk_params.risk_per_trade_pct,
            entry=entry,
            stop_loss=stop_loss,
            lot_size=self.config.risk_params.lot_size,
            min_qty=self.config.risk_params.min_qty,
        )
        exposure_qty = (equity * self.config.risk_params.max_symbol_exposure_pct) / entry
        qty = min(qty, round_down(exposure_qty, self.config.risk_params.lot_size))
        if qty <= 0:
            return None
        return ExecutionPlan(
            ts=candle.ts,
            symbol=signal.symbol,
            action="reverse" if existing is not None else "open",
            side=desired_side,
            qty=qty,
            order_type="limit",
            limit_price=entry,
            stop_loss=stop_loss,
            take_profit=take_profit,
            reason=signal.reason,
        )

    def execute_plan(self, plan: ExecutionPlan, candle: Candle) -> None:
        if plan.action == "reverse":
            existing = self.portfolio.positions.get(plan.symbol)
            if existing is not None:
                self.close_position(existing, candle.ts, candle.close, "reverse")
        fill_price = fill_entry_price(plan, candle, self.config)
        if fill_price is None:
            return
        fee = plan.qty * fill_price * self.config.maker_fee_rate
        self.portfolio.cash -= fee
        self.portfolio.positions[plan.symbol] = Position(
            symbol=plan.symbol,
            side=plan.side,
            qty=plan.qty,
            entry_price=fill_price,
            entry_ts=candle.ts,
            stop_loss=plan.stop_loss,
            take_profit=plan.take_profit,
            fees_paid=fee,
        )

    def close_position(
        self,
        position: Position,
        ts: datetime,
        exit_price: float,
        reason: str,
    ) -> None:
        gross_pnl = pnl_for(position.side, position.qty, position.entry_price, exit_price)
        exit_fee = position.qty * exit_price * self.config.fee_rate
        fees = position.fees_paid + exit_fee
        net_pnl = gross_pnl - fees
        self.portfolio.cash += net_pnl
        self.portfolio.trades.append(
            Trade(
                symbol=position.symbol,
                side=position.side,
                qty=position.qty,
                entry_ts=position.entry_ts,
                exit_ts=ts,
                entry_price=position.entry_price,
                exit_price=exit_price,
                gross_pnl=gross_pnl,
                fees=fees,
                net_pnl=net_pnl,
                return_pct=net_pnl / max(position.qty * position.entry_price, 1e-12),
                reason=reason,
            )
        )
        self.portfolio.positions.pop(position.symbol, None)

    def mark_to_market(self, ts: datetime, marks: dict[str, float]) -> None:
        self.last_marks.update(marks)
        equity = self.portfolio.equity(self.last_marks)
        self.portfolio.all_time_high = max(self.portfolio.all_time_high, equity)
        day = ts.date()
        if self.portfolio.current_day is None:
            self.portfolio.current_day = day
            self.portfolio.open_day_equity = equity
        elif day != self.portfolio.current_day:
            self.portfolio.daily_pnl.append(
                DailyPnl(
                    day=self.portfolio.current_day,
                    equity=equity,
                    pnl=equity - self.portfolio.open_day_equity,
                    trades=len(self.portfolio.trades),
                )
            )
            self.portfolio.current_day = day
            self.portfolio.open_day_equity = equity
        self.portfolio.equity_points.append(
            EquityPoint(
                ts=ts,
                equity=equity,
                cash=self.portfolio.cash,
                unrealized_pnl=self.portfolio.unrealized_pnl(self.last_marks),
                positions=len(self.portfolio.positions),
            )
        )

    def record_contributions(self, signal: FinalSignal | None) -> None:
        if signal is None:
            return
        self.contribution_count += 1
        for key, value in signal.contributors.items():
            self.contribution_sums[key] = self.contribution_sums.get(key, 0.0) + abs(value)

    def contribution_breakdown(self) -> dict[str, float]:
        if self.contribution_count == 0:
            return dict(self.contribution_sums)
        return {
            key: value / self.contribution_count
            for key, value in self.contribution_sums.items()
        }


def average_true_range(frame: pd.DataFrame, default_pct: float) -> float:
    if frame.empty:
        return 1.0
    high = frame["high"].astype(float)
    low = frame["low"].astype(float)
    close = frame["close"].astype(float)
    previous_close = close.shift(1).fillna(close)
    true_range = pd.concat(
        [(high - low).abs(), (high - previous_close).abs(), (low - previous_close).abs()],
        axis=1,
    ).max(axis=1)
    value = float(true_range.rolling(14, min_periods=1).mean().iloc[-1])
    return max(value, float(close.iloc[-1]) * default_pct, 1e-12)


def fill_entry_price(plan: ExecutionPlan, candle: Candle, config: BacktestConfig) -> float | None:
    if plan.order_type == "market":
        direction = 1.0 if plan.side == "long" else -1.0
        return candle.open * (1.0 + direction * slippage_pct(candle, config))
    if plan.side == "long" and candle.low <= plan.limit_price:
        return plan.limit_price
    if plan.side == "short" and candle.high >= plan.limit_price:
        return plan.limit_price
    return None


def stop_or_take_profit(
    position: Position,
    candle: Candle,
    conflict_mode: SameCandleConflict,
) -> tuple[float | None, str]:
    if position.side == "long":
        hit_sl = candle.low <= position.stop_loss
        hit_tp = candle.high >= position.take_profit
    else:
        hit_sl = candle.high >= position.stop_loss
        hit_tp = candle.low <= position.take_profit
    if hit_sl and hit_tp:
        if conflict_mode == SameCandleConflict.STOP_LOSS_FIRST:
            return position.stop_loss, "stop_loss"
        return position.take_profit, "take_profit"
    if hit_sl:
        return position.stop_loss, "stop_loss"
    if hit_tp:
        return position.take_profit, "take_profit"
    return None, ""


def slippage_pct(candle: Candle, config: BacktestConfig) -> float:
    if config.slippage_model == "fixed_bps":
        return config.fixed_slippage_bps / 10_000.0
    atr_proxy = max(candle.high - candle.low, candle.close * config.risk_params.default_atr_pct)
    return (atr_proxy / candle.close) * config.atr_slippage_multiplier


def pnl_for(side: PositionSide, qty: float, entry: float, exit_price: float) -> float:
    if side == "long":
        return (exit_price - entry) * qty
    return (entry - exit_price) * qty


def stop_for_side(entry: float, atr: float, side: PositionSide, atr_multiplier: float) -> float:
    if side == "long":
        return max(entry - atr_multiplier * atr, 1e-12)
    return entry + atr_multiplier * atr


def take_profit_for_side(
    entry: float,
    stop_loss: float,
    side: PositionSide,
    r_multiple: float,
) -> float:
    risk = abs(entry - stop_loss)
    if side == "long":
        return entry + r_multiple * risk
    return max(entry - r_multiple * risk, 1e-12)


def position_size(
    *,
    equity: float,
    risk_pct: float,
    entry: float,
    stop_loss: float,
    lot_size: float,
    min_qty: float,
) -> float:
    per_unit_risk = abs(entry - stop_loss)
    if per_unit_risk <= 0:
        return 0.0
    qty = round_down((equity * risk_pct) / per_unit_risk, lot_size)
    return qty if qty >= min_qty else 0.0


def round_down(value: float, lot_size: float) -> float:
    if lot_size <= 0:
        return value
    return floor(value / lot_size) * lot_size


def deterministic_run_id(config_hash: str) -> str:
    return uuid5(NAMESPACE_URL, config_hash).hex[:12]
