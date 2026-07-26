CREATE INDEX IF NOT EXISTS idx_candles_exchange_symbol_tf_time_desc
    ON candles (exchange, symbol, timeframe, open_time DESC);

CREATE INDEX IF NOT EXISTS idx_ticks_exchange_symbol_ts_desc
    ON ticks (exchange, symbol, ts DESC);

CREATE INDEX IF NOT EXISTS idx_orderbook_exchange_symbol_ts_desc
    ON orderbook_snapshots (exchange, symbol, ts DESC);

CREATE INDEX IF NOT EXISTS idx_signals_features_gin
    ON signals USING GIN (features);

CREATE INDEX IF NOT EXISTS idx_signals_raw_output_gin
    ON signals USING GIN (raw_output);

CREATE INDEX IF NOT EXISTS idx_risk_events_payload_gin
    ON risk_events USING GIN (payload);

CREATE INDEX IF NOT EXISTS idx_audit_log_ts_desc
    ON audit_log (ts DESC);
