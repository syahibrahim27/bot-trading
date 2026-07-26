from __future__ import annotations

from typing import Literal

from tradingbot_aggregator.schemas import Fill, PositionState


def protection_prices(
    *,
    entry: float,
    atr: float,
    side: Literal["long", "short"],
    atr_multiplier: float,
    take_profit_r_multiple: float,
) -> tuple[float, float]:
    risk = max(atr * atr_multiplier, 1e-12)
    if side == "long":
        return max(entry - risk, 1e-12), entry + take_profit_r_multiple * risk
    return entry + risk, max(entry - take_profit_r_multiple * risk, 1e-12)


def unrealized_pnl(position: PositionState, mark_price: float) -> float:
    direction = 1 if position.side == "long" else -1
    return (mark_price - position.avg_entry) * position.qty * direction


def exit_reason(
    *,
    side: Literal["long", "short"],
    mark_price: float,
    stop_loss: float | None,
    take_profit: float | None,
) -> Literal["stop_loss", "take_profit"] | None:
    if side == "long":
        if stop_loss is not None and mark_price <= stop_loss:
            return "stop_loss"
        if take_profit is not None and mark_price >= take_profit:
            return "take_profit"
        return None
    if stop_loss is not None and mark_price >= stop_loss:
        return "stop_loss"
    if take_profit is not None and mark_price <= take_profit:
        return "take_profit"
    return None


def adaptive_stop_loss(
    *,
    side: Literal["long", "short"],
    entry: float,
    mark_price: float,
    atr: float,
    current_stop_loss: float,
    initial_risk: float,
    breakeven_trigger_r: float,
    breakeven_buffer_atr: float,
    trailing_stop_enabled: bool,
    trailing_stop_activation_r: float,
    trailing_stop_atr_multiplier: float,
) -> float:
    if initial_risk <= 0:
        return current_stop_loss
    direction = 1 if side == "long" else -1
    favorable_move = (mark_price - entry) * direction
    stop_loss = current_stop_loss
    if favorable_move >= breakeven_trigger_r * initial_risk:
        breakeven_stop = entry + direction * breakeven_buffer_atr * atr
        stop_loss = _more_protective_stop(side, stop_loss, breakeven_stop)
    if trailing_stop_enabled and favorable_move >= trailing_stop_activation_r * initial_risk:
        trailing_stop = mark_price - direction * trailing_stop_atr_multiplier * atr
        stop_loss = _more_protective_stop(side, stop_loss, trailing_stop)
    return max(stop_loss, 1e-12)


def _more_protective_stop(
    side: Literal["long", "short"],
    current: float,
    candidate: float,
) -> float:
    if side == "long":
        return max(current, candidate)
    return min(current, candidate)


def apply_fill_to_position(position: PositionState | None, fill: Fill) -> PositionState | None:
    side: Literal["long", "short"] = "long" if fill.side == "buy" else "short"
    if position is None:
        return PositionState(
            symbol=fill.symbol,
            side=side,
            qty=fill.qty,
            avg_entry=fill.price,
            current_price=fill.price,
            mode=fill.mode,
        )
    if position.side == side:
        qty = position.qty + fill.qty
        avg = ((position.avg_entry * position.qty) + (fill.price * fill.qty)) / qty
        return position.model_copy(
            update={"qty": qty, "avg_entry": avg, "current_price": fill.price}
        )
    remaining = position.qty - fill.qty
    if remaining <= 0:
        return None
    return position.model_copy(update={"qty": remaining, "current_price": fill.price})
