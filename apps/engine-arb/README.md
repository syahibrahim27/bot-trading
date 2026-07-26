# Engine Arb

Realtime arbitrage and market-making signal engine.

The service consumes ingestor depth snapshots from:

```text
md:{exchange}:{symbol}:depth
```

It maintains top-of-book state in memory, checks cross-exchange spreads, checks simple
3-leg triangular cycles, emits basic market-making quote intents, publishes to `signal:arb`,
and inserts rows into `signals` with `strategy='arb'`.

## Run

```powershell
$env:ENGINE_ARB_DATABASE_URL="postgresql://trader:trader@localhost:55432/trading_bot?schema=public"
$env:ENGINE_ARB_REDIS_URL="redis://localhost:6380/0"
python -m tradingbot_engine_arb.main
```

Default monitoring covers Binance and Bybit for `BTCUSDT`, `ETHUSDT`, `BNBUSDT`,
`SOLUSDT`, and `XRPUSDT`. Metrics are exposed on `ENGINE_ARB_METRICS_PORT`, default `9093`.

Set Redis key `kill_switch:active` to `true` or `1` to stop signal emission.

## Warnings

- Cross-exchange arbitrage needs capital pre-allocated on both exchanges. Do not assume
  realtime withdrawals can settle fast enough.
- Triangular arbitrage is highly slippage-sensitive. Simulate with orderbook depth before
  sending orders; top-of-book detection is only a first-pass trigger.
- Market making needs maker rebates or very tight fee tiers. Check each exchange fee tier
  before enabling live execution downstream.

## Notes

- Fee metadata is fetched with CCXT at startup and cached in Redis hash
  `cache:fees:{exchange}` with a 24 hour TTL.
- Transfer arbitrage is intentionally skipped in this phase; emitted cross-exchange payloads
  are marked `mode='spot_only'`.
- Executor/risk manager remains responsible for order placement, cancel/replace, and final
  inventory/risk checks.
