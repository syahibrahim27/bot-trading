from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from math import floor

from tradingbot_aggregator.config import RiskSettings
from tradingbot_aggregator.schemas import (
    ExecutionPlan,
    FinalSignal,
    MarketSnapshot,
    PortfolioState,
    PositionSide,
    PositionState,
    RiskRejection,
    TradingMode,
)


@dataclass(frozen=True)
class RiskDecision:
    plan: ExecutionPlan | None = None
    rejection: RiskRejection | None = None

    @property
    def approved(self) -> bool:
        return self.plan is not None


def evaluate_risk(
    signal: FinalSignal,
    portfolio: PortfolioState,
    market: MarketSnapshot,
    settings: RiskSettings,
    *,
    mode: TradingMode,
    kill_switch_active: bool,
    live_balance_ok: bool = True,
    now: datetime | None = None,
) -> RiskDecision:
    now = now or datetime.now(tz=UTC)
    rejection = _preflight_rejection(
        signal,
        portfolio,
        market,
        settings,
        kill_switch_active=kill_switch_active,
        live_balance_ok=live_balance_ok,
        mode=mode,
        now=now,
    )
    if rejection is not None:
        return RiskDecision(rejection=rejection)

    existing = find_position(portfolio, signal.symbol)
    desired_side: PositionSide = "long" if signal.side == "buy" else "short"
    entry = market.best_ask if desired_side == "long" else market.best_bid

    if existing is not None and existing.side == desired_side:
        return RiskDecision(
            rejection=RiskRejection(
                symbol=signal.symbol,
                reason="already_exposed",
                detail=f"open {existing.side} position already exists",
            )
        )

    if existing is not None and existing.side != desired_side:
        return RiskDecision(
            plan=_close_or_reverse_plan(
                signal,
                market,
                existing,
                desired_side,
                mode,
                settings,
            )
        )

    stop_loss = stop_for_side(entry, market.atr, desired_side, settings.atr_stop_multiplier)
    take_profit = take_profit_for_side(
        entry,
        stop_loss,
        desired_side,
        settings.take_profit_r_multiple,
    )
    qty = position_size(
        equity=portfolio.equity,
        risk_pct=settings.risk_per_trade_pct,
        entry=entry,
        stop_loss=stop_loss,
        lot_size=market.lot_size,
        min_qty=max(settings.min_qty, market.min_qty),
    )
    exposure_cap_qty = (
        portfolio.equity * settings.max_symbol_exposure_pct * settings.leverage
    ) / entry
    qty = min(qty, round_down(exposure_cap_qty, market.lot_size))
    if qty <= 0:
        return RiskDecision(
            rejection=RiskRejection(
                symbol=signal.symbol,
                reason="position_size_zero",
                detail="computed quantity is below lot/min quantity",
            )
        )
    return RiskDecision(
        plan=ExecutionPlan(
            symbol=signal.symbol,
            action="open",
            side=desired_side,
            qty=qty,
            entry_type="limit",
            limit_price=entry,
            stop_loss=stop_loss,
            take_profit=take_profit,
            leverage=settings.leverage,
            mode=mode,
            urgent=abs(signal.final_score) >= 0.9,
            reason=f"{signal.reason}; leverage={settings.leverage:.2f}x",
        )
    )


def _preflight_rejection(
    signal: FinalSignal,
    portfolio: PortfolioState,
    market: MarketSnapshot,
    settings: RiskSettings,
    *,
    kill_switch_active: bool,
    live_balance_ok: bool,
    mode: TradingMode,
    now: datetime,
) -> RiskRejection | None:
    if kill_switch_active:
        return RiskRejection(
            symbol=signal.symbol,
            reason="kill_switch",
            detail="global halt active",
        )
    if settings.leverage > settings.max_leverage:
        return RiskRejection(
            symbol=signal.symbol,
            reason="leverage_too_high",
            detail=(
                f"configured leverage {settings.leverage:.2f}x "
                f"> max {settings.max_leverage:.2f}x"
            ),
        )
    daily_loss_pct = (portfolio.equity - portfolio.open_day_equity) / portfolio.open_day_equity
    if daily_loss_pct <= -settings.max_daily_loss_pct:
        return RiskRejection(
            symbol=signal.symbol,
            reason="max_daily_loss",
            detail=f"daily loss {daily_loss_pct:.2%}",
        )
    drawdown_pct = (
        portfolio.equity - portfolio.all_time_high_equity
    ) / portfolio.all_time_high_equity
    if drawdown_pct <= -settings.max_drawdown_pct:
        return RiskRejection(
            symbol=signal.symbol,
            reason="max_drawdown",
            detail=f"drawdown {drawdown_pct:.2%}",
        )
    existing = find_position(portfolio, signal.symbol)
    if existing is None and len(portfolio.positions) >= settings.max_concurrent_positions:
        return RiskRejection(
            symbol=signal.symbol,
            reason="max_concurrent_positions",
            detail=str(len(portfolio.positions)),
        )
    if existing is None and _correlated_position_count(portfolio, settings) >= (
        settings.max_correlated_positions
    ):
        return RiskRejection(
            symbol=signal.symbol,
            reason="max_correlated_positions",
            detail=(
                f"{_correlated_position_count(portfolio, settings)} open correlated positions "
                f">= max {settings.max_correlated_positions}"
            ),
        )
    if existing is not None:
        exposure = existing.qty * market.mid / portfolio.equity
        if (
            exposure > settings.max_symbol_exposure_pct
            and signal.side != _opposite_signal(existing)
        ):
            return RiskRejection(
                symbol=signal.symbol,
                reason="max_symbol_exposure",
                detail=f"exposure {exposure:.2%}",
            )
    if loss_streak(portfolio.recent_trade_pnls) >= settings.loss_streak_limit:
        if portfolio.loss_pause_until is None or now < portfolio.loss_pause_until:
            return RiskRejection(
                symbol=signal.symbol,
                reason="loss_streak_pause",
                detail=f"last {settings.loss_streak_limit} trades were losses",
            )
    if market.spread_pct > settings.slippage_spread_pct:
        return RiskRejection(
            symbol=signal.symbol,
            reason="spread_too_wide",
            detail=f"spread {market.spread_pct:.2%}",
        )
    if mode == "live" and not live_balance_ok:
        return RiskRejection(
            symbol=signal.symbol,
            reason="insufficient_balance",
            detail="live exchange balance check failed",
        )
    return None


def _close_or_reverse_plan(
    signal: FinalSignal,
    market: MarketSnapshot,
    existing: PositionState,
    desired_side: PositionSide,
    mode: TradingMode,
    settings: RiskSettings,
) -> ExecutionPlan:
    entry = market.best_ask if desired_side == "long" else market.best_bid
    return ExecutionPlan(
        symbol=signal.symbol,
        action="reverse" if abs(signal.final_score) >= 0.8 else "close",
        side=desired_side,
        qty=existing.qty,
        entry_type="market",
        limit_price=entry,
        stop_loss=max(entry * 0.5, 1e-12),
        take_profit=entry * 1.5,
        leverage=settings.leverage,
        mode=mode,
        urgent=True,
        reason=f"opposite signal: {signal.reason}",
    )


def position_size(
    *,
    equity: float,
    risk_pct: float,
    entry: float,
    stop_loss: float,
    lot_size: float,
    min_qty: float = 0.0,
) -> float:
    risk_amount = equity * risk_pct
    per_unit_risk = abs(entry - stop_loss)
    if per_unit_risk <= 0:
        return 0.0
    raw_qty = risk_amount / per_unit_risk
    qty = round_down(raw_qty, lot_size)
    return qty if qty >= min_qty else 0.0


def stop_for_side(
    entry: float,
    atr: float,
    side: PositionSide,
    atr_multiplier: float,
) -> float:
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


def round_down(value: float, lot_size: float) -> float:
    if lot_size <= 0:
        return value
    return floor(value / lot_size) * lot_size


def find_position(portfolio: PortfolioState, symbol: str) -> PositionState | None:
    normalized = symbol.replace("/", "").upper()
    for position in portfolio.positions:
        if position.symbol == normalized:
            return position
    return None


def loss_streak(pnls: list[float]) -> int:
    streak = 0
    for pnl in reversed(pnls):
        if pnl < 0:
            streak += 1
        else:
            break
    return streak


def _opposite_signal(position: PositionState) -> str:
    return "sell" if position.side == "long" else "buy"


def _correlated_position_count(portfolio: PortfolioState, settings: RiskSettings) -> int:
    correlated = {symbol.replace("/", "").upper() for symbol in settings.correlated_symbols}
    if not correlated:
        return 0
    return sum(1 for position in portfolio.positions if position.symbol in correlated)
