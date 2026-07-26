SELECT add_retention_policy('ticks', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_retention_policy('orderbook_snapshots', INTERVAL '7 days', if_not_exists => TRUE);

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
