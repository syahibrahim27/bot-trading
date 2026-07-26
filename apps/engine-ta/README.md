# TA Engine

Consumes closed candle streams from Redis with consumer group `engine-ta`, keeps a rolling 500-candle window per symbol/timeframe, computes technical indicators and patterns, emits `signal:ta`, and inserts rows into the `signals` table with `strategy='ta'`.

## Run

```bash
cd apps/engine-ta
python -m venv .venv
. .venv/bin/activate
pip install -e ../../packages/db/python
pip install -e ".[dev]"

ENGINE_TA_DATABASE_URL="postgresql://trader:trader@localhost:55432/trading_bot?schema=public" \
ENGINE_TA_REDIS_URL="redis://localhost:6380/0" \
ENGINE_TA_SUBSCRIPTION__SYMBOLS='["BTCUSDT"]' \
ENGINE_TA_SUBSCRIPTION__TIMEFRAMES='["1m"]' \
python -m tradingbot_engine_ta.main
```

Metrics are exposed on `:9091`.

## Verify

```bash
redis-cli -p 6380 XRANGE signal:ta - + COUNT 5
psql "$DATABASE_URL" -c "SELECT * FROM signals WHERE strategy='ta' ORDER BY ts DESC LIMIT 10;"
```

## Backtest

```bash
python -m tradingbot_engine_ta.backtest \
  --exchange binance --symbol BTCUSDT --timeframe 1m \
  --start 2026-01-01T00:00:00+00:00 \
  --end 2026-01-02T00:00:00+00:00
```

## Tests

```bash
ruff check .
mypy
pytest --cov=tradingbot_engine_ta
```
