# Trading Bot Ingestor

Async market-data ingestor for Binance, Bybit, and OKX. It consumes realtime websocket data through `ccxt.pro`, publishes normalized events to Redis Streams, and persists closed candles, trades, and depth snapshots into TimescaleDB.

## Local Run

From the repo root:

```bash
cd packages/db
POSTGRES_PORT=55432 REDIS_PORT=6380 docker compose up -d
```

Install and run the ingestor:

```bash
cd apps/ingestor
python -m venv .venv
. .venv/bin/activate
pip install -e ../../packages/db/python
pip install -e ".[dev]"

INGESTOR_DATABASE_URL="postgresql://trader:trader@localhost:55432/trading_bot?schema=public" \
INGESTOR_REDIS_URL="redis://localhost:6380/0" \
INGESTOR_YAML_CONFIG="config.example.yaml" \
python -m tradingbot_ingestor.main
```

Metrics and health:

```bash
curl http://localhost:9090/healthz
curl http://localhost:9090/metrics
```

## Example YAML

```yaml
mode: testnet
metrics_port: 9090
exchanges:
  - name: binance
    enabled: true
    testnet: true
    subscription:
      symbols: ["BTCUSDT"]
      timeframes: ["1m"]
      trades: true
      depth: true
      book_ticker: true
      depth_level: 20
batch:
  candle_size: 200
  trade_size: 1000
  depth_size: 250
  flush_interval_ms: 500
retention:
  candle_maxlen: 10000
  live_candle_maxlen: 5000
  tick_maxlen: 50000
  depth_maxlen: 1000
watchdog:
  candle_seconds: 90
  trade_seconds: 30
  depth_seconds: 10
  book_ticker_seconds: 10
```

## Redis Streams

Closed candles only:

```bash
redis-cli -p 6380 XRANGE md:binance:BTCUSDT:candle:1m - + COUNT 5
```

Partial candles:

```bash
redis-cli -p 6380 XRANGE md:binance:BTCUSDT:candle:1m:live - + COUNT 5
```

Trades and depth:

```bash
redis-cli -p 6380 XRANGE md:binance:BTCUSDT:tick - + COUNT 5
redis-cli -p 6380 XRANGE md:binance:BTCUSDT:depth - + COUNT 5
```

## Tests

```bash
cd apps/ingestor
pytest --cov=tradingbot_ingestor
ruff check .
mypy
```

The live connector requires `ccxt.pro` availability and exchange websocket access. Unit tests mock external systems and cover normalizer, gap detection, and publisher behavior.
