CREATE EXTENSION IF NOT EXISTS timescaledb;

SELECT create_hypertable('candles', 'open_time', chunk_time_interval => INTERVAL '1 day', if_not_exists => TRUE);
SELECT create_hypertable('ticks', 'ts', chunk_time_interval => INTERVAL '1 hour', if_not_exists => TRUE);
SELECT create_hypertable('orderbook_snapshots', 'ts', chunk_time_interval => INTERVAL '1 hour', if_not_exists => TRUE);

ALTER TABLE candles SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'exchange,symbol,timeframe',
    timescaledb.compress_orderby = 'open_time DESC'
);

ALTER TABLE ticks SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'exchange,symbol',
    timescaledb.compress_orderby = 'ts DESC'
);

ALTER TABLE orderbook_snapshots SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'exchange,symbol,depth_level',
    timescaledb.compress_orderby = 'ts DESC'
);

SELECT add_compression_policy('candles', INTERVAL '7 days', if_not_exists => TRUE);
SELECT add_compression_policy('ticks', INTERVAL '1 day', if_not_exists => TRUE);
SELECT add_compression_policy('orderbook_snapshots', INTERVAL '1 day', if_not_exists => TRUE);

SELECT add_retention_policy('ticks', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_retention_policy('orderbook_snapshots', INTERVAL '7 days', if_not_exists => TRUE);

-- A single candles hypertable cannot use different built-in drop-chunk retention
-- windows per timeframe, so this job applies the requested per-timeframe policy.
CREATE OR REPLACE PROCEDURE apply_candles_retention(job_id INTEGER, config JSONB)
LANGUAGE plpgsql
AS $$
BEGIN
    DELETE FROM candles
    WHERE timeframe IN ('1m', '5m', '15m')
      AND open_time < now() - INTERVAL '2 years';

    DELETE FROM candles
    WHERE timeframe IN ('1h', '4h', '1d')
      AND open_time < now() - INTERVAL '5 years';
END;
$$;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM timescaledb_information.jobs
        WHERE proc_name = 'apply_candles_retention'
    ) THEN
        PERFORM add_job('apply_candles_retention', INTERVAL '1 day');
    END IF;
END;
$$;
