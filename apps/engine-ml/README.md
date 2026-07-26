# Engine ML

Realtime ML inference service for the trading bot.

## Runtime

The service consumes closed candles from:

```text
md:{exchange}:{symbol}:candle:{timeframe}
```

It keeps a rolling 500-candle window, computes the shared feature set from
`tradingbot_engine_ml.features`, loads the latest registered model from
`ENGINE_ML_MODEL_ROOT`, publishes predictions to `signal:ml`, and inserts rows into
`signals` with `strategy='ml'`.

```powershell
$env:ENGINE_ML_DATABASE_URL="postgresql://trader:trader@localhost:55432/trading_bot?schema=public"
$env:ENGINE_ML_REDIS_URL="redis://localhost:6380/0"
$env:ENGINE_ML_MODEL_ROOT="D:\bot-trading\ml\models"
python -m tradingbot_engine_ml.main
```

FastAPI endpoints:

- `GET /health`
- `POST /predict`
- `POST /reload-model`

Prometheus metrics are exposed on `ENGINE_ML_METRICS_PORT`, default `9092`.

## Training

Run from the repository `ml` directory with the engine package on `PYTHONPATH`:

```powershell
cd D:\bot-trading\ml
$env:PYTHONPATH="D:\bot-trading\apps\engine-ml\src;D:\bot-trading\ml"
$env:DATABASE_URL="postgresql://trader:trader@localhost:55432/trading_bot?schema=public"
python -m training.train_xgb --symbol BTCUSDT --tf 5m --since 2026-01-01T00:00:00Z --until 2026-02-01T00:00:00Z --model-root models --mlflow-uri mlruns
```

Optional Optuna tuning:

```powershell
python -m training.train_xgb --symbol BTCUSDT --tf 5m --since 2026-01-01T00:00:00Z --until 2026-02-01T00:00:00Z --optuna-trials 50
```

Walk-forward and dummy equity evaluation:

```powershell
python -m training.walk_forward --symbol BTCUSDT --tf 5m --since 2026-01-01T00:00:00Z --until 2026-03-01T00:00:00Z
python -m training.evaluate --symbol BTCUSDT --tf 5m --since 2026-02-01T00:00:00Z --until 2026-03-01T00:00:00Z
```

## Retraining Cron

Schedule retraining outside the service process so inference remains stateless. Example daily cron:

```cron
10 1 * * * cd /app/ml && PYTHONPATH=/app/apps/engine-ml/src:/app/ml python -m training.train_xgb --symbol BTCUSDT --tf 5m --since "$(date -u -d '90 days ago' +\%FT\%TZ)" --until "$(date -u +\%FT\%TZ)" --model-root models --mlflow-uri mlruns
```

After training, call `POST /reload-model` or restart the service.
