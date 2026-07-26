from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import TypeAlias
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

JsonPrimitive: TypeAlias = str | int | float | bool | None
JsonValue: TypeAlias = JsonPrimitive | list["JsonValue"] | dict[str, "JsonValue"]
Timestamptz = DateTime(timezone=True)
Numeric38 = Numeric(38, 18)
NumericScore = Numeric(5, 4)
NumericPercent = Numeric(10, 4)
SERVER_NOW = text("CURRENT_TIMESTAMP")


class Base(DeclarativeBase):
    pass


def enum_values(enum_class: type[StrEnum]) -> list[str]:
    return [member.value for member in enum_class]


class UserRole(StrEnum):
    admin = "admin"
    viewer = "viewer"


class Exchange(StrEnum):
    binance = "binance"
    bybit = "bybit"
    okx = "okx"


class Timeframe(StrEnum):
    one_minute = "1m"
    five_minutes = "5m"
    fifteen_minutes = "15m"
    one_hour = "1h"
    four_hours = "4h"
    one_day = "1d"


class TradeSide(StrEnum):
    buy = "buy"
    sell = "sell"


class SignalStrategy(StrEnum):
    ta = "ta"
    ml = "ml"
    arb = "arb"
    sentiment = "sentiment"
    final = "final"


class SignalSide(StrEnum):
    buy = "buy"
    sell = "sell"
    hold = "hold"


class OrderType(StrEnum):
    limit = "limit"
    market = "market"
    stop = "stop"


class OrderStatus(StrEnum):
    pending = "pending"
    submitted = "submitted"
    partial = "partial"
    filled = "filled"
    cancelled = "cancelled"
    rejected = "rejected"
    error = "error"


class TradingMode(StrEnum):
    paper = "paper"
    live = "live"


class PositionSide(StrEnum):
    long = "long"
    short = "short"


class PositionStatus(StrEnum):
    open = "open"
    closed = "closed"


class RiskEventType(StrEnum):
    max_daily_loss = "max_daily_loss"
    max_drawdown = "max_drawdown"
    cooldown = "cooldown"
    kill_switch_manual = "kill_switch_manual"
    api_error = "api_error"


user_role_enum = Enum(UserRole, name="user_role", values_callable=enum_values)
exchange_enum = Enum(Exchange, name="exchange", values_callable=enum_values)
timeframe_enum = Enum(Timeframe, name="timeframe", values_callable=enum_values)
trade_side_enum = Enum(TradeSide, name="trade_side", values_callable=enum_values)
signal_strategy_enum = Enum(SignalStrategy, name="signal_strategy", values_callable=enum_values)
signal_side_enum = Enum(SignalSide, name="signal_side", values_callable=enum_values)
order_type_enum = Enum(OrderType, name="order_type", values_callable=enum_values)
order_status_enum = Enum(OrderStatus, name="order_status", values_callable=enum_values)
trading_mode_enum = Enum(TradingMode, name="trading_mode", values_callable=enum_values)
position_side_enum = Enum(PositionSide, name="position_side", values_callable=enum_values)
position_status_enum = Enum(PositionStatus, name="position_status", values_callable=enum_values)
risk_event_type_enum = Enum(RiskEventType, name="risk_event_type", values_callable=enum_values)


class User(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(Text, unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[UserRole] = mapped_column(user_role_enum, default=UserRole.viewer)
    created_at: Mapped[datetime] = mapped_column(Timestamptz, server_default=SERVER_NOW)
    updated_at: Mapped[datetime] = mapped_column(Timestamptz, server_default=SERVER_NOW)

    api_keys: Mapped[list[ApiKey]] = relationship(back_populates="user")
    strategy_configs: Mapped[list[StrategyConfig]] = relationship(back_populates="updater")
    audit_logs: Mapped[list[AuditLog]] = relationship(back_populates="user")


class ApiKey(Base):
    __tablename__ = "api_keys"
    __table_args__ = (
        Index("idx_api_keys_user_exchange_active", "user_id", "exchange", "is_active"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    exchange: Mapped[Exchange] = mapped_column(exchange_enum)
    label: Mapped[str] = mapped_column(Text)
    key_encrypted: Mapped[str] = mapped_column(Text)
    key_nonce: Mapped[str] = mapped_column(Text)
    secret_encrypted: Mapped[str] = mapped_column(Text)
    secret_nonce: Mapped[str] = mapped_column(Text)
    passphrase_encrypted: Mapped[str | None] = mapped_column(Text)
    passphrase_nonce: Mapped[str | None] = mapped_column(Text)
    permissions: Mapped[JsonValue] = mapped_column(JSONB, default=dict)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(Timestamptz, server_default=SERVER_NOW)

    user: Mapped[User] = relationship(back_populates="api_keys")


class Candle(Base):
    __tablename__ = "candles"
    __table_args__ = (
        Index("idx_candles_symbol_open_time_desc", "symbol", text("open_time DESC")),
    )

    exchange: Mapped[Exchange] = mapped_column(exchange_enum, primary_key=True)
    symbol: Mapped[str] = mapped_column(Text, primary_key=True)
    timeframe: Mapped[Timeframe] = mapped_column(timeframe_enum, primary_key=True)
    open_time: Mapped[datetime] = mapped_column(Timestamptz, primary_key=True)
    close_time: Mapped[datetime] = mapped_column(Timestamptz)
    open: Mapped[Decimal] = mapped_column(Numeric38)
    high: Mapped[Decimal] = mapped_column(Numeric38)
    low: Mapped[Decimal] = mapped_column(Numeric38)
    close: Mapped[Decimal] = mapped_column(Numeric38)
    volume: Mapped[Decimal] = mapped_column(Numeric38)
    quote_volume: Mapped[Decimal] = mapped_column(Numeric38)
    trades_count: Mapped[int]


class Tick(Base):
    __tablename__ = "ticks"
    __table_args__ = (Index("idx_ticks_symbol_ts_desc", "symbol", text("ts DESC")),)

    exchange: Mapped[Exchange] = mapped_column(exchange_enum, primary_key=True)
    symbol: Mapped[str] = mapped_column(Text, primary_key=True)
    ts: Mapped[datetime] = mapped_column(Timestamptz, primary_key=True)
    price: Mapped[Decimal] = mapped_column(Numeric38)
    qty: Mapped[Decimal] = mapped_column(Numeric38)
    side: Mapped[TradeSide] = mapped_column(trade_side_enum)
    trade_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)


class OrderbookSnapshot(Base):
    __tablename__ = "orderbook_snapshots"
    __table_args__ = (Index("idx_orderbook_symbol_ts_desc", "symbol", text("ts DESC")),)

    exchange: Mapped[Exchange] = mapped_column(exchange_enum, primary_key=True)
    symbol: Mapped[str] = mapped_column(Text, primary_key=True)
    ts: Mapped[datetime] = mapped_column(Timestamptz, primary_key=True)
    bids: Mapped[JsonValue] = mapped_column(JSONB)
    asks: Mapped[JsonValue] = mapped_column(JSONB)
    depth_level: Mapped[int] = mapped_column(Integer, primary_key=True)


class Signal(Base):
    __tablename__ = "signals"
    __table_args__ = (
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="signals_confidence_check"),
        CheckConstraint("score >= -1 AND score <= 1", name="signals_score_check"),
        Index("idx_signals_ts", "ts"),
        Index("idx_signals_symbol_ts_desc", "symbol", text("ts DESC")),
        Index("idx_signals_strategy_ts_desc", "strategy", text("ts DESC")),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    ts: Mapped[datetime] = mapped_column(Timestamptz)
    strategy: Mapped[SignalStrategy] = mapped_column(signal_strategy_enum)
    symbol: Mapped[str] = mapped_column(Text)
    timeframe: Mapped[Timeframe] = mapped_column(timeframe_enum)
    side: Mapped[SignalSide] = mapped_column(signal_side_enum)
    confidence: Mapped[Decimal] = mapped_column(NumericScore)
    score: Mapped[Decimal] = mapped_column(NumericScore)
    features: Mapped[JsonValue] = mapped_column(JSONB, default=dict)
    raw_output: Mapped[JsonValue] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(Timestamptz, server_default=SERVER_NOW)

    orders: Mapped[list[Order]] = relationship(back_populates="signal")


class StrategyConfig(Base):
    __tablename__ = "strategy_config"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(Text, unique=True)
    enabled: Mapped[bool] = mapped_column(default=True)
    weights: Mapped[JsonValue] = mapped_column(JSONB)
    threshold_buy: Mapped[Decimal] = mapped_column(NumericScore)
    threshold_sell: Mapped[Decimal] = mapped_column(NumericScore)
    risk_params: Mapped[JsonValue] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(Timestamptz, server_default=SERVER_NOW)
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))

    updater: Mapped[User] = relationship(back_populates="strategy_configs")


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        Index("idx_orders_status_created_at", "status", "created_at"),
        Index("idx_orders_symbol_created_at_desc", "symbol", text("created_at DESC")),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    client_order_id: Mapped[str] = mapped_column(Text, unique=True)
    exchange: Mapped[Exchange] = mapped_column(exchange_enum)
    symbol: Mapped[str] = mapped_column(Text)
    side: Mapped[TradeSide] = mapped_column(trade_side_enum)
    type: Mapped[OrderType] = mapped_column(order_type_enum)
    qty: Mapped[Decimal] = mapped_column(Numeric38)
    price: Mapped[Decimal | None] = mapped_column(Numeric38)
    stop_price: Mapped[Decimal | None] = mapped_column(Numeric38)
    status: Mapped[OrderStatus] = mapped_column(order_status_enum, default=OrderStatus.pending)
    ext_order_id: Mapped[str | None] = mapped_column(Text)
    filled_qty: Mapped[Decimal] = mapped_column(Numeric38, default=Decimal("0"))
    avg_fill_price: Mapped[Decimal | None] = mapped_column(Numeric38)
    fee: Mapped[Decimal] = mapped_column(Numeric38, default=Decimal("0"))
    fee_asset: Mapped[str | None] = mapped_column(Text)
    signal_id: Mapped[UUID | None] = mapped_column(ForeignKey("signals.id", ondelete="SET NULL"))
    mode: Mapped[TradingMode] = mapped_column(trading_mode_enum)
    created_at: Mapped[datetime] = mapped_column(Timestamptz, server_default=SERVER_NOW)
    updated_at: Mapped[datetime] = mapped_column(Timestamptz, server_default=SERVER_NOW)
    error_message: Mapped[str | None] = mapped_column(Text)

    signal: Mapped[Signal | None] = relationship(back_populates="orders")
    fills: Mapped[list[TradeExecuted]] = relationship(back_populates="order")


class Position(Base):
    __tablename__ = "positions"
    __table_args__ = (
        Index("idx_positions_exchange_symbol_mode_status", "exchange", "symbol", "mode", "status"),
        Index(
            "positions_open_unique",
            "exchange",
            "symbol",
            "mode",
            unique=True,
            postgresql_where=text("status = 'open'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    exchange: Mapped[Exchange] = mapped_column(exchange_enum)
    symbol: Mapped[str] = mapped_column(Text)
    side: Mapped[PositionSide] = mapped_column(position_side_enum)
    qty: Mapped[Decimal] = mapped_column(Numeric38)
    avg_entry: Mapped[Decimal] = mapped_column(Numeric38)
    current_price: Mapped[Decimal] = mapped_column(Numeric38)
    unrealized_pnl: Mapped[Decimal] = mapped_column(Numeric38, default=Decimal("0"))
    realized_pnl: Mapped[Decimal] = mapped_column(Numeric38, default=Decimal("0"))
    stop_loss: Mapped[Decimal | None] = mapped_column(Numeric38)
    take_profit: Mapped[Decimal | None] = mapped_column(Numeric38)
    opened_at: Mapped[datetime] = mapped_column(Timestamptz, server_default=SERVER_NOW)
    closed_at: Mapped[datetime | None] = mapped_column(Timestamptz)
    status: Mapped[PositionStatus] = mapped_column(
        position_status_enum,
        default=PositionStatus.open,
    )
    mode: Mapped[TradingMode] = mapped_column(trading_mode_enum)


class TradeExecuted(Base):
    __tablename__ = "trades_executed"
    __table_args__ = (
        Index("idx_trades_executed_order_ts", "order_id", "ts"),
        Index("idx_trades_executed_symbol_ts_desc", "symbol", text("ts DESC")),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"))
    exchange: Mapped[Exchange] = mapped_column(exchange_enum)
    symbol: Mapped[str] = mapped_column(Text)
    side: Mapped[TradeSide] = mapped_column(trade_side_enum)
    qty: Mapped[Decimal] = mapped_column(Numeric38)
    price: Mapped[Decimal] = mapped_column(Numeric38)
    fee: Mapped[Decimal] = mapped_column(Numeric38, default=Decimal("0"))
    fee_asset: Mapped[str | None] = mapped_column(Text)
    ts: Mapped[datetime] = mapped_column(Timestamptz)
    is_maker: Mapped[bool] = mapped_column(default=False)

    order: Mapped[Order] = relationship(back_populates="fills")


class PnlDaily(Base):
    __tablename__ = "pnl_daily"

    date: Mapped[date] = mapped_column(Date, primary_key=True)
    mode: Mapped[TradingMode] = mapped_column(trading_mode_enum, primary_key=True)
    realized_pnl: Mapped[Decimal] = mapped_column(Numeric38, default=Decimal("0"))
    unrealized_pnl: Mapped[Decimal] = mapped_column(Numeric38, default=Decimal("0"))
    fees_paid: Mapped[Decimal] = mapped_column(Numeric38, default=Decimal("0"))
    max_equity: Mapped[Decimal] = mapped_column(Numeric38, default=Decimal("0"))
    min_equity: Mapped[Decimal] = mapped_column(Numeric38, default=Decimal("0"))
    drawdown_pct: Mapped[Decimal] = mapped_column(NumericPercent, default=Decimal("0"))
    trades_count: Mapped[int] = mapped_column(default=0)
    win_count: Mapped[int] = mapped_column(default=0)
    loss_count: Mapped[int] = mapped_column(default=0)


class RiskEvent(Base):
    __tablename__ = "risk_events"
    __table_args__ = (
        Index("idx_risk_events_type_ts_desc", "event_type", text("ts DESC")),
        Index("idx_risk_events_resolved_at", "resolved_at"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    ts: Mapped[datetime] = mapped_column(Timestamptz)
    event_type: Mapped[RiskEventType] = mapped_column(risk_event_type_enum)
    severity: Mapped[int]
    payload: Mapped[JsonValue] = mapped_column(JSONB, default=dict)
    resolved_at: Mapped[datetime | None] = mapped_column(Timestamptz)


class AuditLog(Base):
    __tablename__ = "audit_log"
    __table_args__ = (
        Index("idx_audit_log_target_ts_desc", "target_table", "target_id", text("ts DESC")),
        Index("idx_audit_log_user_ts_desc", "user_id", text("ts DESC")),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    ts: Mapped[datetime] = mapped_column(Timestamptz)
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(Text)
    target_table: Mapped[str] = mapped_column(Text)
    target_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    before: Mapped[JsonValue | None] = mapped_column(JSONB)
    after: Mapped[JsonValue | None] = mapped_column(JSONB)

    user: Mapped[User | None] = relationship(back_populates="audit_logs")
