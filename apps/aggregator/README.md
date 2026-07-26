# Aggregator

Final trading brain for the bot. It consumes:

- `signal:ta`
- `signal:ml`
- `signal:arb`
- `signal:sentiment`

It caches latest strategy signals in `cache:latest_signal:{symbol}`, computes `signal:final`,
passes the final signal through the risk manager, then routes execution to paper or live mode.

```powershell
$env:AGGREGATOR_DATABASE_URL="postgresql://trader:trader@localhost:55432/trading_bot?schema=public"
$env:AGGREGATOR_REDIS_URL="redis://localhost:6380/0"
$env:AGGREGATOR_MODE="paper"
python -m tradingbot_aggregator.main
```

`AGGREGATOR_DRY_RUN=true` forces paper mode even if live is configured.

Risk checks implemented in the core decision path:

- Global kill switch `kill_switch:active`
- Max daily loss
- Max drawdown
- Max concurrent positions
- Per-symbol exposure
- Loss streak pause
- Spread/slippage budget
- Live balance gate hook
- Fixed fractional position sizing with ATR stop and 1:2 take profit

Live execution is isolated behind `live_executor.py`; the current implementation creates
idempotent order intents and slippage guards, with the ccxt submission boundary ready for exchange
credential wiring.
