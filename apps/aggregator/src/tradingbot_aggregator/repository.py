from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import cast
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import uuid4

from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from tradingbot_aggregator.config import RiskSettings
from tradingbot_aggregator.live_executor import LiveOrderResult
from tradingbot_aggregator.position_tracker import (
    adaptive_stop_loss,
    exit_reason,
    protection_prices,
    unrealized_pnl,
)
from tradingbot_aggregator.schemas import (
    ExecutionPlan,
    Fill,
    MarketSnapshot,
    OrderIntent,
    PortfolioState,
    PositionSide,
    PositionState,
    RiskRejection,
    TradingMode,
)


def strip_prisma_query_params(database_url: str) -> str:
    parts = urlsplit(database_url)
    query = urlencode(
        [(key, value) for key, value in parse_qsl(parts.query) if key not in {"schema"}]
    )
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, parts.fragment))


def async_sqlalchemy_url(database_url: str) -> str:
    stripped = strip_prisma_query_params(database_url)
    if stripped.startswith("postgresql://"):
        return stripped.replace("postgresql://", "postgresql+asyncpg://", 1)
    return stripped


class RuntimeRepository:
    def __init__(self, database_url: str, redis: Redis, risk: RiskSettings, exchange: str) -> None:
        self._engine: AsyncEngine = create_async_engine(
            async_sqlalchemy_url(database_url),
            pool_pre_ping=True,
        )
        self._session_factory = async_sessionmaker(self._engine, expire_on_commit=False)
        self._redis = redis
        self._risk = risk
        self._exchange = exchange

    async def portfolio(self, mode: TradingMode) -> PortfolioState:
        async with self._session_factory() as session:
            result = await session.execute(
                text(
                    """
                    SELECT symbol, side, qty, avg_entry, current_price, unrealized_pnl, mode
                    FROM positions
                    WHERE status = 'open' AND mode = :mode
                    """
                ),
                {"mode": mode},
            )
        positions = [
            PositionState(
                symbol=str(row["symbol"]),
                side="long" if str(row["side"]) == "long" else "short",
                qty=float(cast(Decimal, row["qty"])),
                avg_entry=float(cast(Decimal, row["avg_entry"])),
                current_price=float(cast(Decimal, row["current_price"])),
                unrealized_pnl=float(cast(Decimal, row["unrealized_pnl"])),
                mode=mode,
            )
            for row in result.mappings().all()
        ]
        equity = self._risk.initial_equity + sum(position.unrealized_pnl for position in positions)
        return PortfolioState(
            equity=max(equity, 1.0),
            open_day_equity=self._risk.initial_equity,
            all_time_high_equity=max(self._risk.initial_equity, equity),
            positions=positions,
            recent_trade_pnls=[],
        )

    async def market_snapshot(self, symbol: str) -> MarketSnapshot | None:
        stream = f"md:{self._exchange}:{symbol}:depth"
        rows = await self._redis.xrevrange(stream, count=1)
        if not rows:
            return None
        _, fields = rows[0]
        if fields is None:
            return None
        bids = json.loads(fields.get("bids", "[]"))
        asks = json.loads(fields.get("asks", "[]"))
        if not bids or not asks:
            return None
        best_bid = max(float(level[0]) for level in bids)
        best_ask = min(float(level[0]) for level in asks)
        atr_raw = await self._redis.get(f"cache:ta:{symbol}:atr14")
        atr = (
            float(atr_raw)
            if atr_raw is not None
            else ((best_bid + best_ask) / 2) * self._risk.default_atr_pct
        )
        return MarketSnapshot(
            symbol=symbol,
            best_bid=best_bid,
            best_ask=best_ask,
            atr=max(atr, 1e-12),
            lot_size=self._risk.lot_size,
            min_qty=self._risk.min_qty,
        )

    async def log_risk_rejection(self, rejection: RiskRejection) -> None:
        async with self._session_factory() as session:
            async with session.begin():
                await session.execute(
                    text(
                        """
                        INSERT INTO risk_events (ts, event_type, severity, payload)
                        VALUES (CURRENT_TIMESTAMP, 'api_error', 2, CAST(:payload AS jsonb))
                        """
                    ),
                    {"payload": rejection.model_dump_json()},
                )

    async def audit_execution_plan(self, plan: ExecutionPlan) -> None:
        async with self._session_factory() as session:
            async with session.begin():
                await session.execute(
                    text(
                        """
                        INSERT INTO audit_log (
                            ts, user_id, action, target_table, target_id, before, after
                        )
                        VALUES (
                            CURRENT_TIMESTAMP, NULL, 'execution_plan', 'orders', NULL,
                            NULL, CAST(:after AS jsonb)
                        )
                        """
                    ),
                    {"after": plan.model_dump_json()},
                )

    async def record_execution_result(
        self,
        result: Fill | OrderIntent | LiveOrderResult,
        plan: ExecutionPlan | None = None,
    ) -> None:
        intent = result.intent if isinstance(result, LiveOrderResult) else result
        if isinstance(result, LiveOrderResult):
            status = result.status
        elif isinstance(result, Fill):
            status = "filled"
        else:
            status = result.status
        filled_qty = result.qty if isinstance(result, Fill) else 0.0
        avg_fill_price = result.price if isinstance(result, Fill) else None
        fee = result.fee if isinstance(result, Fill) else 0.0
        async with self._session_factory() as session:
            async with session.begin():
                await session.execute(
                    text(
                        """
                        INSERT INTO orders (
                            client_order_id, exchange, symbol, side, type, qty, price,
                            status, filled_qty, avg_fill_price, fee, mode
                        )
                        VALUES (
                            :client_order_id, :exchange, :symbol, :side, 'limit', :qty, :price,
                            :status, :filled_qty, :avg_fill_price, :fee, :mode
                        )
                        ON CONFLICT (client_order_id) DO UPDATE SET
                            status = EXCLUDED.status,
                            filled_qty = EXCLUDED.filled_qty,
                            avg_fill_price = EXCLUDED.avg_fill_price,
                            fee = EXCLUDED.fee,
                            updated_at = CURRENT_TIMESTAMP
                        """
                    ),
                    {
                        "client_order_id": intent.client_order_id,
                        "exchange": self._exchange,
                        "symbol": intent.symbol,
                        "side": intent.side,
                        "qty": intent.qty,
                        "price": intent.price,
                        "status": status,
                        "filled_qty": filled_qty,
                        "avg_fill_price": avg_fill_price,
                        "fee": fee,
                        "mode": intent.mode,
                    },
                )
                if isinstance(result, Fill):
                    await self._apply_paper_fill(session, result, plan)

    async def _apply_paper_fill(
        self,
        session: AsyncSession,
        fill: Fill,
        plan: ExecutionPlan | None,
    ) -> None:
        desired_side = "long" if fill.side == "buy" else "short"
        action = plan.action if plan is not None else "open"
        if action in {"close", "reverse"}:
            await self._close_opposite_position(session, fill, desired_side)
            if action == "close":
                return
        await self._upsert_paper_position(session, fill, desired_side, plan)

    async def _upsert_paper_position(
        self,
        session: AsyncSession,
        fill: Fill,
        side: str,
        plan: ExecutionPlan | None,
    ) -> None:
        result = await session.execute(
            text(
                """
                SELECT id, qty, avg_entry
                FROM positions
                WHERE symbol = :symbol AND mode = :mode AND status = 'open' AND side = :side
                ORDER BY opened_at ASC
                LIMIT 1
                """
            ),
            {"symbol": fill.symbol, "mode": fill.mode, "side": side},
        )
        existing = result.mappings().first()
        if existing is None:
            await session.execute(
                text(
                    """
                    INSERT INTO positions (
                        exchange, symbol, side, qty, avg_entry, current_price,
                        unrealized_pnl, realized_pnl, stop_loss, take_profit, status, mode
                    )
                    VALUES (
                        :exchange, :symbol, :side, :qty, :avg_entry, :current_price,
                        0, 0, :stop_loss, :take_profit, 'open', :mode
                    )
                    """
                ),
                {
                    "exchange": self._exchange,
                    "symbol": fill.symbol,
                    "side": side,
                    "qty": fill.qty,
                    "avg_entry": fill.price,
                    "current_price": fill.price,
                    "stop_loss": plan.stop_loss if plan is not None else None,
                    "take_profit": plan.take_profit if plan is not None else None,
                    "mode": fill.mode,
                },
            )
            return

        old_qty = float(cast(Decimal, existing["qty"]))
        old_avg = float(cast(Decimal, existing["avg_entry"]))
        new_qty = old_qty + fill.qty
        new_avg = ((old_qty * old_avg) + (fill.qty * fill.price)) / max(new_qty, 1e-12)
        await session.execute(
            text(
                """
                UPDATE positions
                SET qty = :qty,
                    avg_entry = :avg_entry,
                    current_price = :current_price,
                    stop_loss = COALESCE(:stop_loss, stop_loss),
                    take_profit = COALESCE(:take_profit, take_profit)
                WHERE id = :id
                """
            ),
            {
                "id": existing["id"],
                "qty": new_qty,
                "avg_entry": new_avg,
                "current_price": fill.price,
                "stop_loss": plan.stop_loss if plan is not None else None,
                "take_profit": plan.take_profit if plan is not None else None,
            },
        )

    async def _close_opposite_position(
        self,
        session: AsyncSession,
        fill: Fill,
        desired_side: str,
    ) -> None:
        result = await session.execute(
            text(
                """
                SELECT id, side, qty, avg_entry, realized_pnl
                FROM positions
                WHERE symbol = :symbol
                  AND mode = :mode
                  AND status = 'open'
                  AND side != :desired_side
                ORDER BY opened_at ASC
                LIMIT 1
                """
            ),
            {"symbol": fill.symbol, "mode": fill.mode, "desired_side": desired_side},
        )
        existing = result.mappings().first()
        if existing is None:
            return
        old_qty = float(cast(Decimal, existing["qty"]))
        close_qty = min(old_qty, fill.qty)
        avg_entry = float(cast(Decimal, existing["avg_entry"]))
        existing_side = str(existing["side"])
        direction = 1 if existing_side == "long" else -1
        gross_pnl = (fill.price - avg_entry) * close_qty * direction
        allocated_fee = fill.fee * (close_qty / max(fill.qty, 1e-12))
        realized = gross_pnl - allocated_fee
        previous_realized = float(cast(Decimal, existing["realized_pnl"]))
        if close_qty >= old_qty:
            await session.execute(
                text(
                    """
                    UPDATE positions
                    SET qty = 0,
                        current_price = :price,
                        unrealized_pnl = 0,
                        realized_pnl = :realized_pnl,
                        status = 'closed',
                        closed_at = :closed_at
                    WHERE id = :id
                    """
                ),
                {
                    "id": existing["id"],
                    "price": fill.price,
                    "realized_pnl": previous_realized + realized,
                    "closed_at": fill.ts,
                },
            )
            return
        remaining = old_qty - close_qty
        await session.execute(
            text(
                """
                UPDATE positions
                SET qty = :qty,
                    current_price = :price,
                    realized_pnl = :realized_pnl
                WHERE id = :id
                """
            ),
            {
                "id": existing["id"],
                "qty": remaining,
                "price": fill.price,
                "realized_pnl": previous_realized + realized,
            },
        )

    async def mark_to_market_and_exit(self, mode: TradingMode, taker_fee: float) -> int:
        async with self._session_factory() as session:
            closed = 0
            async with session.begin():
                result = await session.execute(
                    text(
                        """
                        SELECT id, symbol, side, qty, avg_entry, stop_loss, take_profit, opened_at
                        FROM positions
                        WHERE status = 'open' AND mode = :mode
                        """
                    ),
                    {"mode": mode},
                )
                rows = result.mappings().all()
                for row in rows:
                    closed += await self._mark_one_position(session, row, mode, taker_fee)
            return closed

    async def _mark_one_position(
        self,
        session: AsyncSession,
        row: object,
        mode: TradingMode,
        taker_fee: float,
    ) -> int:
        mapping = cast(dict[str, object], row)
        symbol = str(mapping["symbol"])
        side: PositionSide = "long" if str(mapping["side"]) == "long" else "short"
        market = await self.market_snapshot(symbol)
        if market is None:
            return 0
        qty = float(cast(Decimal, mapping["qty"]))
        avg_entry = float(cast(Decimal, mapping["avg_entry"]))
        opened_at = _datetime_utc(mapping["opened_at"])
        mark_price = market.best_bid if side == "long" else market.best_ask
        stop_loss = _optional_float(mapping["stop_loss"])
        take_profit = _optional_float(mapping["take_profit"])
        if stop_loss is None or take_profit is None:
            stop_loss, take_profit = protection_prices(
                entry=avg_entry,
                atr=market.atr,
                side=side,
                atr_multiplier=self._risk.atr_stop_multiplier,
                take_profit_r_multiple=self._risk.take_profit_r_multiple,
            )
        initial_risk = max(market.atr * self._risk.atr_stop_multiplier, 1e-12)
        stop_loss = adaptive_stop_loss(
            side=side,
            entry=avg_entry,
            mark_price=mark_price,
            atr=market.atr,
            current_stop_loss=stop_loss,
            initial_risk=initial_risk,
            breakeven_trigger_r=self._risk.breakeven_trigger_r,
            breakeven_buffer_atr=self._risk.breakeven_buffer_atr,
            trailing_stop_enabled=self._risk.trailing_stop_enabled,
            trailing_stop_activation_r=self._risk.trailing_stop_activation_r,
            trailing_stop_atr_multiplier=self._risk.trailing_stop_atr_multiplier,
        )
        pnl = unrealized_pnl(
            PositionState(
                symbol=symbol,
                side=side,
                qty=qty,
                avg_entry=avg_entry,
                current_price=mark_price,
                mode=mode,
            ),
            mark_price,
        )
        reason: str | None = exit_reason(
            side=side,
            mark_price=mark_price,
            stop_loss=stop_loss,
            take_profit=take_profit,
        )
        if reason is None and self._time_stop_triggered(opened_at, pnl, qty, initial_risk):
            reason = "time_stop"
        if reason is None:
            await session.execute(
                text(
                    """
                    UPDATE positions
                    SET current_price = :current_price,
                        unrealized_pnl = :unrealized_pnl,
                        stop_loss = :stop_loss,
                        take_profit = :take_profit
                    WHERE id = :id
                    """
                ),
                {
                    "id": mapping["id"],
                    "current_price": mark_price,
                    "unrealized_pnl": pnl,
                    "stop_loss": stop_loss,
                    "take_profit": take_profit,
                },
            )
            return 0
        if reason == "stop_loss":
            exit_price = stop_loss
        elif reason == "take_profit":
            exit_price = take_profit
        else:
            exit_price = mark_price
        await self._close_position_by_exit(
            session,
            position_id=str(mapping["id"]),
            symbol=symbol,
            side=side,
            qty=qty,
            avg_entry=avg_entry,
            exit_price=exit_price,
            mode=mode,
            taker_fee=taker_fee,
            reason=reason,
        )
        return 1

    def _time_stop_triggered(
        self,
        opened_at: datetime,
        pnl: float,
        qty: float,
        initial_risk: float,
    ) -> bool:
        if self._risk.time_stop_minutes <= 0:
            return False
        age_minutes = (datetime.now(tz=UTC) - opened_at).total_seconds() / 60
        if age_minutes < self._risk.time_stop_minutes:
            return False
        risk_amount = max(qty * initial_risk, 1e-12)
        return pnl / risk_amount < self._risk.time_stop_min_r

    async def _close_position_by_exit(
        self,
        session: AsyncSession,
        *,
        position_id: str,
        symbol: str,
        side: str,
        qty: float,
        avg_entry: float,
        exit_price: float,
        mode: TradingMode,
        taker_fee: float,
        reason: str,
    ) -> None:
        order_side = "sell" if side == "long" else "buy"
        fee = qty * exit_price * taker_fee
        direction = 1 if side == "long" else -1
        realized = (exit_price - avg_entry) * qty * direction - fee
        client_order_id = f"paper-exit-{uuid4().hex}"
        await session.execute(
            text(
                """
                INSERT INTO orders (
                    client_order_id, exchange, symbol, side, type, qty, price,
                    status, filled_qty, avg_fill_price, fee, mode, error_message
                )
                VALUES (
                    :client_order_id, :exchange, :symbol, :side, 'market', :qty, :price,
                    'filled', :qty, :price, :fee, :mode, :reason
                )
                """
            ),
            {
                "client_order_id": client_order_id,
                "exchange": self._exchange,
                "symbol": symbol,
                "side": order_side,
                "qty": qty,
                "price": exit_price,
                "fee": fee,
                "mode": mode,
                "reason": reason,
            },
        )
        await session.execute(
            text(
                """
                UPDATE positions
                SET qty = 0,
                    current_price = :exit_price,
                    unrealized_pnl = 0,
                    realized_pnl = :realized_pnl,
                    status = 'closed',
                    closed_at = CURRENT_TIMESTAMP
                WHERE id = :id
                """
            ),
            {"id": position_id, "exit_price": exit_price, "realized_pnl": realized},
        )

    async def close(self) -> None:
        await self._engine.dispose()


def _optional_float(value: object) -> float | None:
    if value is None:
        return None
    return float(cast(Decimal, value))


def _datetime_utc(value: object) -> datetime:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
    return datetime.fromisoformat(str(value)).astimezone(UTC)
