param(
    [int]$LookbackEntries = 1000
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

function Get-StreamEntries {
    param(
        [string]$Stream,
        [int]$Count
    )

    $raw = @(docker exec trading-bot-redis redis-cli --raw XREVRANGE $Stream + - COUNT $Count)
    $entries = New-Object System.Collections.Generic.List[object]
    $i = 0
    while ($i -lt $raw.Count) {
        $id = $raw[$i]
        $i += 1
        $entry = [ordered]@{ id = $id }
        while ($i -lt $raw.Count -and $raw[$i] -notmatch '^\d+-\d+$') {
            if ($i + 1 -ge $raw.Count) {
                break
            }
            $entry[$raw[$i]] = $raw[$i + 1]
            $i += 2
        }
        $entries.Add([pscustomobject]$entry)
    }
    return $entries
}

function Get-LatestForSymbol {
    param(
        [object[]]$Entries,
        [string]$Symbol
    )

    foreach ($entry in $Entries) {
        if (($entry.PSObject.Properties.Name -contains "symbol") -and $entry.symbol -eq $Symbol) {
            return $entry
        }
    }
    return $null
}

function To-DoubleOrNull {
    param($Value)
    if ($null -eq $Value -or $Value -eq "") {
        return $null
    }
    try {
        return [double]$Value
    }
    catch {
        return $null
    }
}

function Format-Score {
    param($Value)
    $number = To-DoubleOrNull $Value
    if ($null -eq $number) {
        return "-"
    }
    return $number.ToString("0.000")
}

function Get-BlockReason {
    param(
        [object]$Ta,
        [object]$Ml
    )

    if ($null -eq $Ta) {
        return "waiting_ta"
    }
    if ($null -eq $Ml) {
        return "waiting_ml"
    }
    if ($Ta.side -eq "hold") {
        return "ta_hold"
    }
    if ($Ml.predicted_class -eq "hold") {
        return "ml_hold"
    }
    if ($Ta.side -ne $Ml.predicted_class) {
        return "ta_ml_direction_mismatch"
    }
    $mlConf = To-DoubleOrNull $Ml.ml_conf
    $mlScore = [Math]::Abs((To-DoubleOrNull $Ml.ml_signal))
    if ($null -eq $mlConf -or $mlConf -lt 0.50) {
        return "ml_conf_below_0.50"
    }
    if ($null -eq $mlScore -or $mlScore -lt 0.12) {
        return "ml_score_below_0.12"
    }
    return "ready_for_aggregator"
}

$taEntries = @(Get-StreamEntries -Stream "signal:ta" -Count $LookbackEntries)
$mlEntries = @(Get-StreamEntries -Stream "signal:ml" -Count $LookbackEntries)

Write-Host "Opportunity report - $((Get-Date).ToString('yyyy-MM-dd HH:mm:ss'))"
Write-Host ""
Write-Host ("{0,-9} {1,-5} {2,7} {3,-5} {4,7} {5,7} {6,-28} {7}" -f "symbol", "ta", "taScore", "ml", "mlScore", "mlConf", "block_reason", "latest_ts")
Write-Host ("{0,-9} {1,-5} {2,7} {3,-5} {4,7} {5,7} {6,-28} {7}" -f "------", "--", "-------", "--", "-------", "------", "------------", "---------")

foreach ($symbol in $symbols) {
    $ta = Get-LatestForSymbol -Entries $taEntries -Symbol $symbol
    $ml = Get-LatestForSymbol -Entries $mlEntries -Symbol $symbol
    $reason = Get-BlockReason -Ta $ta -Ml $ml
    $ts = if ($null -ne $ta) { $ta.ts } elseif ($null -ne $ml) { $ml.ts } else { "-" }
    $taSide = if ($null -ne $ta) { $ta.side } else { "-" }
    $mlSide = if ($null -ne $ml) { $ml.predicted_class } else { "-" }
    Write-Host ("{0,-9} {1,-5} {2,7} {3,-5} {4,7} {5,7} {6,-28} {7}" -f $symbol, $taSide, (Format-Score $ta.ta_signal), $mlSide, (Format-Score $ml.ml_signal), (Format-Score $ml.ml_conf), $reason, $ts)
}
