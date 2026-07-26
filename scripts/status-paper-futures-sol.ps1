$ErrorActionPreference = "Stop"

$symbols = @(
    "SOLUSDT",
    "BTCUSDT",
    "ETHUSDT",
    "BNBUSDT",
    "XRPUSDT",
    "ADAUSDT",
    "DOGEUSDT",
    "AVAXUSDT",
    "LINKUSDT",
    "PAXGUSDT",
    "XAUUSDT"
)

Write-Host "Futures-paper expanded universe status"
Write-Host ""
Write-Host "Redis stream lengths by symbol"
foreach ($symbol in $symbols) {
    Write-Host ""
    Write-Host $symbol
    Write-Host "  closed candles:"
    docker exec trading-bot-redis redis-cli XLEN "md:binance:${symbol}:candle:5m"
    Write-Host "  live candles:"
    docker exec trading-bot-redis redis-cli XLEN "md:binance:${symbol}:candle:5m:live"
    Write-Host "  depth:"
    docker exec trading-bot-redis redis-cli XLEN "md:binance:${symbol}:depth"
    Write-Host "  ticks:"
    docker exec trading-bot-redis redis-cli XLEN "md:binance:${symbol}:tick"
}

Write-Host ""
Write-Host "Signal stream lengths"
Write-Host "signal:ta"
docker exec trading-bot-redis redis-cli XLEN signal:ta
Write-Host "signal:ml"
docker exec trading-bot-redis redis-cli XLEN signal:ml
Write-Host "signal:arb"
docker exec trading-bot-redis redis-cli XLEN signal:arb
Write-Host "signal:sentiment"
docker exec trading-bot-redis redis-cli XLEN signal:sentiment
Write-Host "signal:final"
docker exec trading-bot-redis redis-cli XLEN signal:final

Write-Host ""
Write-Host "Latest TA signals"
docker exec trading-bot-redis redis-cli XREVRANGE signal:ta + - COUNT 10

Write-Host ""
Write-Host "Latest ML signals"
docker exec trading-bot-redis redis-cli XREVRANGE signal:ml + - COUNT 10

Write-Host ""
Write-Host "Latest ARB signals"
docker exec trading-bot-redis redis-cli XREVRANGE signal:arb + - COUNT 10

Write-Host ""
Write-Host "Latest sentiment signals"
docker exec trading-bot-redis redis-cli XREVRANGE signal:sentiment + - COUNT 10

Write-Host ""
Write-Host "Latest final signals"
docker exec trading-bot-redis redis-cli XREVRANGE signal:final + - COUNT 10

Write-Host ""
Write-Host "Recent paper orders"
docker exec trading-bot-postgres psql -U trader -d trading_bot -c "SELECT created_at, symbol, side, type, qty, price, status, mode FROM orders WHERE mode='paper' ORDER BY created_at DESC LIMIT 10;"

Write-Host ""
Write-Host "Recent paper positions"
docker exec trading-bot-postgres psql -U trader -d trading_bot -c "SELECT symbol, side, qty, avg_entry, current_price, unrealized_pnl, stop_loss, take_profit, realized_pnl, status, mode FROM positions WHERE mode='paper' ORDER BY opened_at DESC LIMIT 10;"

Write-Host ""
Write-Host "Recent risk events"
docker exec trading-bot-postgres psql -U trader -d trading_bot -c "SELECT ts, event_type, severity, payload FROM risk_events ORDER BY ts DESC LIMIT 5;"

Write-Host ""
Write-Host "Futures-paper config"
Write-Host "symbols=SOLUSDT,BTCUSDT,ETHUSDT,BNBUSDT,XRPUSDT,ADAUSDT,DOGEUSDT,AVAXUSDT,LINKUSDT,PAXGUSDT,XAUUSDT; account_type=futures; leverage=2x; max_leverage=3x; sides=buy/sell"
