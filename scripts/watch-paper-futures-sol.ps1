param(
    [int]$IntervalSeconds = 30,
    [int]$ClosedCandleStaleMinutes = 12,
    [switch]$Beep,
    [switch]$Once
)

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
$lastClosedCounts = @{}
$lastClosedChangeAt = @{}
$lastOrderId = $null
$lastRiskId = $null
$lastPositionSnapshot = $null
$isFirstLoop = $true

function Get-RedisXLen {
    param([string]$Stream)

    $value = docker exec trading-bot-redis redis-cli XLEN $Stream
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to read Redis stream length for $Stream"
    }
    return [int64]$value
}

function Get-LatestStreamEntry {
    param([string]$Stream)

    $raw = @(docker exec trading-bot-redis redis-cli --raw XREVRANGE $Stream + - COUNT 1)
    if ($LASTEXITCODE -ne 0 -or $raw.Count -lt 3) {
        return $null
    }

    $entry = [ordered]@{ id = $raw[0] }
    for ($i = 1; $i -lt ($raw.Count - 1); $i += 2) {
        $entry[$raw[$i]] = $raw[$i + 1]
    }

    return [pscustomobject]$entry
}

function Invoke-PsqlRows {
    param([string]$Sql)

    $rows = @(docker exec trading-bot-postgres psql -U trader -d trading_bot -At -F "|" -c $Sql)
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to query Postgres"
    }

    return $rows
}

function Write-Alert {
    param([string]$Message)

    Write-Host ""
    Write-Host "ALERT: $Message" -ForegroundColor Yellow
    if ($Beep) {
        [console]::beep(880, 250)
    }
}

function Format-Score {
    param($Value)

    if ($null -eq $Value -or $Value -eq "") {
        return "-"
    }
    return ([double]$Value).ToString("0.000")
}

function Get-EntryUtcAgeSeconds {
    param(
        [object]$Entry,
        [string]$TimestampField
    )

    if ($null -eq $Entry -or -not ($Entry.PSObject.Properties.Name -contains $TimestampField)) {
        return $null
    }

    try {
        $ts = [DateTimeOffset]::Parse($Entry.$TimestampField).UtcDateTime
        return ([DateTime]::UtcNow - $ts).TotalSeconds
    }
    catch {
        return $null
    }
}

while ($true) {
    Clear-Host
    $now = Get-Date
    Write-Host "Futures-paper auto watch - $($now.ToString('yyyy-MM-dd HH:mm:ss'))"
    Write-Host "Symbols: $($symbols -join ', ') | interval=${IntervalSeconds}s | Ctrl+C to stop"
    Write-Host ""

    $statusLines = New-Object System.Collections.Generic.List[string]

    foreach ($symbol in $symbols) {
        $closedStream = "md:binance:${symbol}:candle:5m"
        $liveStream = "md:binance:${symbol}:candle:5m:live"
        $tickStream = "md:binance:${symbol}:tick"

        $closed = Get-RedisXLen $closedStream
        $live = Get-RedisXLen $liveStream
        $ticks = Get-RedisXLen $tickStream
        $latestTick = Get-LatestStreamEntry $tickStream
        $tickAgeSeconds = Get-EntryUtcAgeSeconds $latestTick "ts"

        if (-not $lastClosedCounts.ContainsKey($symbol)) {
            $lastClosedCounts[$symbol] = $closed
            $lastClosedChangeAt[$symbol] = $now
        }
        elseif ($closed -ne $lastClosedCounts[$symbol]) {
            $lastClosedCounts[$symbol] = $closed
            $lastClosedChangeAt[$symbol] = $now
        }

        $ageMinutes = ($now - $lastClosedChangeAt[$symbol]).TotalMinutes
        $tickStatus = "tick=?"
        if ($null -ne $tickAgeSeconds) {
            $tickStatus = "tick_age={0:0}s" -f $tickAgeSeconds
        }
        $freshness = if (
            $ageMinutes -gt $ClosedCandleStaleMinutes -or
            ($null -ne $tickAgeSeconds -and $tickAgeSeconds -gt 120)
        ) { "STALE" } else { "ok" }
        $statusLines.Add(("{0,-8} closed={1,-5} live={2,-5} ticks={3,-7} {4,-12} {5}" -f $symbol, $closed, $live, $ticks, $tickStatus, $freshness))
    }

    Write-Host "Market data"
    foreach ($line in $statusLines) {
        if ($line.EndsWith("STALE")) {
            Write-Host $line -ForegroundColor Yellow
        }
        else {
            Write-Host $line
        }
    }

    $taLen = Get-RedisXLen "signal:ta"
    $mlLen = Get-RedisXLen "signal:ml"
    $arbLen = Get-RedisXLen "signal:arb"
    $sentLen = Get-RedisXLen "signal:sentiment"
    $finalLen = Get-RedisXLen "signal:final"
    $latestTa = Get-LatestStreamEntry "signal:ta"
    $latestMl = Get-LatestStreamEntry "signal:ml"
    $latestArb = Get-LatestStreamEntry "signal:arb"
    $latestSent = Get-LatestStreamEntry "signal:sentiment"
    $latestFinal = Get-LatestStreamEntry "signal:final"

    Write-Host ""
    Write-Host "Signals"
    Write-Host "signal:ta=$taLen signal:ml=$mlLen signal:arb=$arbLen signal:sentiment=$sentLen signal:final=$finalLen"
    if ($null -ne $latestTa) {
        Write-Host ("Latest TA    {0} {1} {2} score={3} side={4}" -f $latestTa.ts, $latestTa.symbol, $latestTa.timeframe, (Format-Score $latestTa.ta_signal), $latestTa.side)
    }
    if ($null -ne $latestMl) {
        Write-Host ("Latest ML    {0} {1} {2} score={3} side={4} conf={5}" -f $latestMl.ts, $latestMl.symbol, $latestMl.timeframe, (Format-Score $latestMl.ml_signal), $latestMl.predicted_class, (Format-Score $latestMl.ml_conf))
    }
    if ($null -ne $latestArb) {
        Write-Host ("Latest ARB   {0} {1} kind={2} score={3} side={4} conf={5}" -f $latestArb.ts, $latestArb.symbol, $latestArb.kind, (Format-Score $latestArb.score), $latestArb.side, (Format-Score $latestArb.confidence))
    }
    if ($null -ne $latestSent) {
        Write-Host ("Latest SENT  {0} {1} score={2} side={3} conf={4} items={5}" -f $latestSent.ts, $latestSent.symbol, (Format-Score $latestSent.sentiment_score), $latestSent.side, (Format-Score $latestSent.sentiment_conf), $latestSent.item_count)
    }
    if ($null -ne $latestFinal) {
        Write-Host ("Latest FINAL {0} {1} score={2} side={3}" -f $latestFinal.ts, $latestFinal.symbol, (Format-Score $latestFinal.final_score), $latestFinal.side)
    }

    $orderRows = @(Invoke-PsqlRows "SELECT id, created_at, symbol, side, type, qty, price, status FROM orders WHERE mode='paper' ORDER BY created_at DESC LIMIT 1;")
    if ($orderRows.Count -gt 0 -and $orderRows[0] -ne "") {
        $order = $orderRows[0].Split("|")
        Write-Host ""
        Write-Host ("Latest order  #{0} {1} {2} {3} {4} qty={5} price={6} status={7}" -f $order[0], $order[1], $order[2], $order[3], $order[4], $order[5], $order[6], $order[7])

        if ($isFirstLoop) {
            $lastOrderId = $order[0]
        }
        elseif ($order[0] -ne $lastOrderId) {
            $lastOrderId = $order[0]
            Write-Alert ("new paper order #{0}: {1} {2} {3} qty={4} price={5} status={6}" -f $order[0], $order[2], $order[3], $order[4], $order[5], $order[6], $order[7])
        }
    }

    $positionRows = @(Invoke-PsqlRows "SELECT symbol, side, qty, avg_entry, current_price, unrealized_pnl, stop_loss, take_profit, realized_pnl, status FROM positions WHERE mode='paper' ORDER BY opened_at DESC LIMIT 10;")
    Write-Host ""
    Write-Host "Paper positions"
    if ($positionRows.Count -eq 0 -or $positionRows[0] -eq "") {
        Write-Host "none"
    }
    else {
        foreach ($row in $positionRows) {
            $p = $row.Split("|")
            Write-Host ("{0,-8} {1,-5} qty={2} entry={3} now={4} uPnL={5} SL={6} TP={7} rPnL={8} {9}" -f $p[0], $p[1], $p[2], $p[3], $p[4], $p[5], $p[6], $p[7], $p[8], $p[9])
        }

        $snapshot = ($positionRows -join "`n")
        if ($isFirstLoop) {
            $lastPositionSnapshot = $snapshot
        }
        elseif ($snapshot -ne $lastPositionSnapshot) {
            $lastPositionSnapshot = $snapshot
            Write-Alert "paper position changed"
        }
    }

    $riskRows = @(Invoke-PsqlRows "SELECT id, ts, event_type, severity, payload FROM risk_events ORDER BY ts DESC LIMIT 1;")
    if ($riskRows.Count -gt 0 -and $riskRows[0] -ne "") {
        $risk = $riskRows[0].Split("|", 5)
        Write-Host ""
        Write-Host ("Latest risk   #{0} {1} {2} severity={3}" -f $risk[0], $risk[1], $risk[2], $risk[3])

        if ($isFirstLoop) {
            $lastRiskId = $risk[0]
        }
        elseif ($risk[0] -ne $lastRiskId) {
            $lastRiskId = $risk[0]
            Write-Alert ("new risk event #{0}: {1} severity={2}" -f $risk[0], $risk[2], $risk[3])
        }
    }

    foreach ($symbol in $symbols) {
        $staleMinutes = ($now - $lastClosedChangeAt[$symbol]).TotalMinutes
        if (-not $isFirstLoop -and $staleMinutes -gt $ClosedCandleStaleMinutes) {
            Write-Alert ("closed candle stream stale for {0}; no new 5m candle for {1:0.0} minutes" -f $symbol, $staleMinutes)
        }
    }

    $isFirstLoop = $false

    if ($Once) {
        break
    }

    Start-Sleep -Seconds $IntervalSeconds
}
