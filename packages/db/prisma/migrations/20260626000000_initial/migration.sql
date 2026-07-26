CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TYPE "user_role" AS ENUM ('admin', 'viewer');
CREATE TYPE "exchange" AS ENUM ('binance', 'bybit', 'okx');
CREATE TYPE "timeframe" AS ENUM ('1m', '5m', '15m', '1h', '4h', '1d');
CREATE TYPE "trade_side" AS ENUM ('buy', 'sell');
CREATE TYPE "signal_strategy" AS ENUM ('ta', 'ml', 'arb', 'sentiment', 'final');
CREATE TYPE "signal_side" AS ENUM ('buy', 'sell', 'hold');
CREATE TYPE "order_type" AS ENUM ('limit', 'market', 'stop');
CREATE TYPE "order_status" AS ENUM ('pending', 'submitted', 'partial', 'filled', 'cancelled', 'rejected', 'error');
CREATE TYPE "trading_mode" AS ENUM ('paper', 'live');
CREATE TYPE "position_side" AS ENUM ('long', 'short');
CREATE TYPE "position_status" AS ENUM ('open', 'closed');
CREATE TYPE "risk_event_type" AS ENUM ('max_daily_loss', 'max_drawdown', 'cooldown', 'kill_switch_manual', 'api_error');

CREATE TABLE "users" (
    "id" UUID NOT NULL DEFAULT gen_random_uuid(),
    "email" TEXT NOT NULL,
    "password_hash" TEXT NOT NULL,
    "role" "user_role" NOT NULL DEFAULT 'viewer',
    "created_at" TIMESTAMPTZ(6) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMPTZ(6) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "users_pkey" PRIMARY KEY ("id")
);

CREATE TABLE "api_keys" (
    "id" UUID NOT NULL DEFAULT gen_random_uuid(),
    "user_id" UUID NOT NULL,
    "exchange" "exchange" NOT NULL,
    "label" TEXT NOT NULL,
    "key_encrypted" TEXT NOT NULL,
    "key_nonce" TEXT NOT NULL,
    "secret_encrypted" TEXT NOT NULL,
    "secret_nonce" TEXT NOT NULL,
    "passphrase_encrypted" TEXT,
    "passphrase_nonce" TEXT,
    "permissions" JSONB NOT NULL DEFAULT '{}',
    "is_active" BOOLEAN NOT NULL DEFAULT true,
    "created_at" TIMESTAMPTZ(6) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "api_keys_pkey" PRIMARY KEY ("id")
);

CREATE TABLE "candles" (
    "exchange" "exchange" NOT NULL,
    "symbol" TEXT NOT NULL,
    "timeframe" "timeframe" NOT NULL,
    "open_time" TIMESTAMPTZ(6) NOT NULL,
    "close_time" TIMESTAMPTZ(6) NOT NULL,
    "open" DECIMAL(38,18) NOT NULL,
    "high" DECIMAL(38,18) NOT NULL,
    "low" DECIMAL(38,18) NOT NULL,
    "close" DECIMAL(38,18) NOT NULL,
    "volume" DECIMAL(38,18) NOT NULL,
    "quote_volume" DECIMAL(38,18) NOT NULL,
    "trades_count" INTEGER NOT NULL,
    CONSTRAINT "candles_pkey" PRIMARY KEY ("exchange", "symbol", "timeframe", "open_time")
);

CREATE TABLE "ticks" (
    "exchange" "exchange" NOT NULL,
    "symbol" TEXT NOT NULL,
    "ts" TIMESTAMPTZ(6) NOT NULL,
    "price" DECIMAL(38,18) NOT NULL,
    "qty" DECIMAL(38,18) NOT NULL,
    "side" "trade_side" NOT NULL,
    "trade_id" BIGINT NOT NULL,
    CONSTRAINT "ticks_pkey" PRIMARY KEY ("exchange", "symbol", "ts", "trade_id")
);

CREATE TABLE "orderbook_snapshots" (
    "exchange" "exchange" NOT NULL,
    "symbol" TEXT NOT NULL,
    "ts" TIMESTAMPTZ(6) NOT NULL,
    "bids" JSONB NOT NULL,
    "asks" JSONB NOT NULL,
    "depth_level" INTEGER NOT NULL,
    CONSTRAINT "orderbook_snapshots_pkey" PRIMARY KEY ("exchange", "symbol", "ts", "depth_level")
);

CREATE TABLE "signals" (
    "id" UUID NOT NULL DEFAULT gen_random_uuid(),
    "ts" TIMESTAMPTZ(6) NOT NULL,
    "strategy" "signal_strategy" NOT NULL,
    "symbol" TEXT NOT NULL,
    "timeframe" "timeframe" NOT NULL,
    "side" "signal_side" NOT NULL,
    "confidence" DECIMAL(5,4) NOT NULL,
    "score" DECIMAL(5,4) NOT NULL,
    "features" JSONB NOT NULL DEFAULT '{}',
    "raw_output" JSONB NOT NULL DEFAULT '{}',
    "created_at" TIMESTAMPTZ(6) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "signals_pkey" PRIMARY KEY ("id"),
    CONSTRAINT "signals_confidence_check" CHECK ("confidence" >= 0 AND "confidence" <= 1),
    CONSTRAINT "signals_score_check" CHECK ("score" >= -1 AND "score" <= 1)
);

CREATE TABLE "strategy_config" (
    "id" UUID NOT NULL DEFAULT gen_random_uuid(),
    "name" TEXT NOT NULL,
    "enabled" BOOLEAN NOT NULL DEFAULT true,
    "weights" JSONB NOT NULL,
    "threshold_buy" DECIMAL(5,4) NOT NULL,
    "threshold_sell" DECIMAL(5,4) NOT NULL,
    "risk_params" JSONB NOT NULL,
    "updated_at" TIMESTAMPTZ(6) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_by" UUID NOT NULL,
    CONSTRAINT "strategy_config_pkey" PRIMARY KEY ("id")
);

CREATE TABLE "orders" (
    "id" UUID NOT NULL DEFAULT gen_random_uuid(),
    "client_order_id" TEXT NOT NULL,
    "exchange" "exchange" NOT NULL,
    "symbol" TEXT NOT NULL,
    "side" "trade_side" NOT NULL,
    "type" "order_type" NOT NULL,
    "qty" DECIMAL(38,18) NOT NULL,
    "price" DECIMAL(38,18),
    "stop_price" DECIMAL(38,18),
    "status" "order_status" NOT NULL DEFAULT 'pending',
    "ext_order_id" TEXT,
    "filled_qty" DECIMAL(38,18) NOT NULL DEFAULT 0,
    "avg_fill_price" DECIMAL(38,18),
    "fee" DECIMAL(38,18) NOT NULL DEFAULT 0,
    "fee_asset" TEXT,
    "signal_id" UUID,
    "mode" "trading_mode" NOT NULL,
    "created_at" TIMESTAMPTZ(6) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMPTZ(6) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "error_message" TEXT,
    CONSTRAINT "orders_pkey" PRIMARY KEY ("id")
);

CREATE TABLE "positions" (
    "id" UUID NOT NULL DEFAULT gen_random_uuid(),
    "exchange" "exchange" NOT NULL,
    "symbol" TEXT NOT NULL,
    "side" "position_side" NOT NULL,
    "qty" DECIMAL(38,18) NOT NULL,
    "avg_entry" DECIMAL(38,18) NOT NULL,
    "current_price" DECIMAL(38,18) NOT NULL,
    "unrealized_pnl" DECIMAL(38,18) NOT NULL DEFAULT 0,
    "realized_pnl" DECIMAL(38,18) NOT NULL DEFAULT 0,
    "stop_loss" DECIMAL(38,18),
    "take_profit" DECIMAL(38,18),
    "opened_at" TIMESTAMPTZ(6) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "closed_at" TIMESTAMPTZ(6),
    "status" "position_status" NOT NULL DEFAULT 'open',
    "mode" "trading_mode" NOT NULL,
    CONSTRAINT "positions_pkey" PRIMARY KEY ("id")
);

CREATE TABLE "trades_executed" (
    "id" UUID NOT NULL DEFAULT gen_random_uuid(),
    "order_id" UUID NOT NULL,
    "exchange" "exchange" NOT NULL,
    "symbol" TEXT NOT NULL,
    "side" "trade_side" NOT NULL,
    "qty" DECIMAL(38,18) NOT NULL,
    "price" DECIMAL(38,18) NOT NULL,
    "fee" DECIMAL(38,18) NOT NULL DEFAULT 0,
    "fee_asset" TEXT,
    "ts" TIMESTAMPTZ(6) NOT NULL,
    "is_maker" BOOLEAN NOT NULL DEFAULT false,
    CONSTRAINT "trades_executed_pkey" PRIMARY KEY ("id")
);

CREATE TABLE "pnl_daily" (
    "date" DATE NOT NULL,
    "mode" "trading_mode" NOT NULL,
    "realized_pnl" DECIMAL(38,18) NOT NULL DEFAULT 0,
    "unrealized_pnl" DECIMAL(38,18) NOT NULL DEFAULT 0,
    "fees_paid" DECIMAL(38,18) NOT NULL DEFAULT 0,
    "max_equity" DECIMAL(38,18) NOT NULL DEFAULT 0,
    "min_equity" DECIMAL(38,18) NOT NULL DEFAULT 0,
    "drawdown_pct" DECIMAL(10,4) NOT NULL DEFAULT 0,
    "trades_count" INTEGER NOT NULL DEFAULT 0,
    "win_count" INTEGER NOT NULL DEFAULT 0,
    "loss_count" INTEGER NOT NULL DEFAULT 0,
    CONSTRAINT "pnl_daily_pkey" PRIMARY KEY ("date", "mode")
);

CREATE TABLE "risk_events" (
    "id" UUID NOT NULL DEFAULT gen_random_uuid(),
    "ts" TIMESTAMPTZ(6) NOT NULL,
    "event_type" "risk_event_type" NOT NULL,
    "severity" INTEGER NOT NULL,
    "payload" JSONB NOT NULL DEFAULT '{}',
    "resolved_at" TIMESTAMPTZ(6),
    CONSTRAINT "risk_events_pkey" PRIMARY KEY ("id")
);

CREATE TABLE "audit_log" (
    "id" UUID NOT NULL DEFAULT gen_random_uuid(),
    "ts" TIMESTAMPTZ(6) NOT NULL,
    "user_id" UUID,
    "action" TEXT NOT NULL,
    "target_table" TEXT NOT NULL,
    "target_id" UUID,
    "before" JSONB,
    "after" JSONB,
    CONSTRAINT "audit_log_pkey" PRIMARY KEY ("id")
);

CREATE UNIQUE INDEX "users_email_key" ON "users"("email");
CREATE INDEX "idx_api_keys_user_exchange_active" ON "api_keys"("user_id", "exchange", "is_active");
CREATE INDEX "idx_candles_symbol_open_time_desc" ON "candles"("symbol", "open_time" DESC);
CREATE INDEX "idx_ticks_symbol_ts_desc" ON "ticks"("symbol", "ts" DESC);
CREATE INDEX "idx_orderbook_symbol_ts_desc" ON "orderbook_snapshots"("symbol", "ts" DESC);
CREATE INDEX "idx_signals_ts" ON "signals"("ts");
CREATE INDEX "idx_signals_symbol_ts_desc" ON "signals"("symbol", "ts" DESC);
CREATE INDEX "idx_signals_strategy_ts_desc" ON "signals"("strategy", "ts" DESC);
CREATE UNIQUE INDEX "strategy_config_name_key" ON "strategy_config"("name");
CREATE UNIQUE INDEX "orders_client_order_id_key" ON "orders"("client_order_id");
CREATE INDEX "idx_orders_status_created_at" ON "orders"("status", "created_at");
CREATE INDEX "idx_orders_symbol_created_at_desc" ON "orders"("symbol", "created_at" DESC);
CREATE INDEX "idx_positions_exchange_symbol_mode_status" ON "positions"("exchange", "symbol", "mode", "status");
CREATE UNIQUE INDEX "positions_open_unique" ON "positions"("exchange", "symbol", "mode") WHERE "status" = 'open';
CREATE INDEX "idx_trades_executed_order_ts" ON "trades_executed"("order_id", "ts");
CREATE INDEX "idx_trades_executed_symbol_ts_desc" ON "trades_executed"("symbol", "ts" DESC);
CREATE INDEX "idx_risk_events_type_ts_desc" ON "risk_events"("event_type", "ts" DESC);
CREATE INDEX "idx_risk_events_resolved_at" ON "risk_events"("resolved_at");
CREATE INDEX "idx_audit_log_target_ts_desc" ON "audit_log"("target_table", "target_id", "ts" DESC);
CREATE INDEX "idx_audit_log_user_ts_desc" ON "audit_log"("user_id", "ts" DESC);

ALTER TABLE "api_keys" ADD CONSTRAINT "api_keys_user_id_fkey" FOREIGN KEY ("user_id") REFERENCES "users"("id") ON DELETE CASCADE ON UPDATE CASCADE;
ALTER TABLE "strategy_config" ADD CONSTRAINT "strategy_config_updated_by_fkey" FOREIGN KEY ("updated_by") REFERENCES "users"("id") ON DELETE RESTRICT ON UPDATE CASCADE;
ALTER TABLE "orders" ADD CONSTRAINT "orders_signal_id_fkey" FOREIGN KEY ("signal_id") REFERENCES "signals"("id") ON DELETE SET NULL ON UPDATE CASCADE;
ALTER TABLE "trades_executed" ADD CONSTRAINT "trades_executed_order_id_fkey" FOREIGN KEY ("order_id") REFERENCES "orders"("id") ON DELETE CASCADE ON UPDATE CASCADE;
ALTER TABLE "audit_log" ADD CONSTRAINT "audit_log_user_id_fkey" FOREIGN KEY ("user_id") REFERENCES "users"("id") ON DELETE SET NULL ON UPDATE CASCADE;
