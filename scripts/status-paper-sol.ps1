$ErrorActionPreference = "Stop"

Write-Host "Redis stream lengths"
docker exec trading-bot-redis redis-cli XLEN md:binance:SOLUSDT:candle:5m
docker exec trading-bot-redis redis-cli XLEN md:binance:SOLUSDT:depth
docker exec trading-bot-redis redis-cli XLEN signal:ta
docker exec trading-bot-redis redis-cli XLEN signal:final

Write-Host ""
Write-Host "Latest TA signal"
docker exec trading-bot-redis redis-cli XREVRANGE signal:ta + - COUNT 1

Write-Host ""
Write-Host "Latest final signal"
docker exec trading-bot-redis redis-cli XREVRANGE signal:final + - COUNT 1

Write-Host ""
Write-Host "Recent paper orders"
docker exec trading-bot-postgres psql -U trader -d trading_bot -c "SELECT created_at, symbol, side, type, qty, price, status, mode FROM orders WHERE mode='paper' ORDER BY created_at DESC LIMIT 5;"

Write-Host ""
Write-Host "Recent paper positions"
docker exec trading-bot-postgres psql -U trader -d trading_bot -c "SELECT symbol, side, qty, avg_entry, current_price, unrealized_pnl, stop_loss, take_profit, realized_pnl, status, mode FROM positions WHERE mode='paper' ORDER BY opened_at DESC LIMIT 5;"

Write-Host ""
Write-Host "Recent risk events"
docker exec trading-bot-postgres psql -U trader -d trading_bot -c "SELECT ts, event_type, severity, payload FROM risk_events ORDER BY ts DESC LIMIT 5;"
