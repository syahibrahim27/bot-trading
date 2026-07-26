# Trading Bot Database

Database layer for the trading bot monorepo. Prisma owns the initial schema for TypeScript, while SQLAlchemy mirrors the same tables and enums for Python analysis services. Alembic starts from an empty baseline and is reserved for additive Python-side migrations.

## Local Setup

```bash
cd packages/db
cp .env.example .env
docker compose --env-file .env up -d
pnpm install
pnpm prisma migrate dev --schema prisma/schema.prisma
psql "$DATABASE_URL" -f sql/001_timescale_setup.sql
psql "$DATABASE_URL" -f sql/002_indexes.sql
pnpm prisma db seed --schema prisma/schema.prisma
```

If local ports are already in use, override them before `docker compose up` and adjust `DATABASE_URL` / `REDIS_URL` accordingly:

```bash
POSTGRES_PORT=55432 REDIS_PORT=6380 docker compose --env-file .env up -d
```

Generate a libsodium secretbox key:

```bash
cd packages/db/python
python -c "from tradingbot_db.crypto import generate_key_b64; print(generate_key_b64())"
```

Install Python dependencies for local SQLAlchemy/Alembic work:

```bash
cd packages/db/python
python -m venv .venv
. .venv/bin/activate
pip install -e .
```

Run Alembic baseline:

```bash
cd packages/db/python
alembic upgrade head
```

## Verification

Hypertables:

```sql
SELECT hypertable_name
FROM timescaledb_information.hypertables
WHERE hypertable_name IN ('candles', 'ticks', 'orderbook_snapshots')
ORDER BY hypertable_name;
```

Compression and retention jobs:

```sql
SELECT application_name, hypertable_name, proc_name, schedule_interval
FROM timescaledb_information.jobs
WHERE hypertable_name IN ('candles', 'ticks', 'orderbook_snapshots')
   OR proc_name = 'apply_candles_retention'
ORDER BY application_name, proc_name;
```

Integration test:

```bash
cd packages/db
pnpm generate
pnpm test:integration
```

The integration test inserts one candle through SQLAlchemy and reads the same row through Prisma Client.

## Timescale Notes

`candles`, `ticks`, and `orderbook_snapshots` are converted after the Prisma migration because Prisma does not manage TimescaleDB hypertables. `candles` uses a one-day chunk interval, `ticks` and `orderbook_snapshots` use one-hour chunk intervals.

`candles` has mixed retention windows by timeframe. TimescaleDB built-in retention operates at hypertable/chunk level, so `sql/001_timescale_setup.sql` registers a custom job named `apply_candles_retention` to enforce:

- `1m`, `5m`, `15m`: 2 years
- `1h`, `4h`, `1d`: 5 years

`ticks` use built-in retention for 30 days. `orderbook_snapshots` use built-in retention for 7 days. Compression is enabled for chunks older than 7 days on `candles` and 1 day on granular market-data hypertables.

## Redis Key Schema

Defined in `python/tradingbot_db/redis_keys.py`.

Streams:

- `md:{exchange}:{symbol}:tick`
- `md:{exchange}:{symbol}:candle:{tf}`
- `md:{exchange}:{symbol}:depth`
- `signal:ta`
- `signal:ml`
- `signal:arb`
- `signal:sentiment`
- `signal:final`

Cache:

- `cache:indicator:{exchange}:{symbol}:{tf}` as a hash, TTL 5 minutes
- `cache:orderbook:{exchange}:{symbol}` as JSON string, TTL 2 seconds

Coordination:

- `rl:{exchange}:{key}:{window}` token-bucket counter
- `lock:executor:{exchange}:{symbol}` via `SET NX EX`

## Encryption

API key material must be encrypted before persistence with `tradingbot_db.crypto.encrypt_secret`. Store the returned `ciphertext` and `nonce` in the matching `*_encrypted` and `*_nonce` columns. Decrypt with `decrypt_secret`.
