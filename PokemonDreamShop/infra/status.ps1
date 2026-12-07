$state = Join-Path $env:LOCALAPPDATA 'PokemonDreamShopDelivery'
foreach ($tier in 'staging','production') {
    $dir = Join-Path $state $tier
    $config = Get-Content -Raw (Join-Path $dir 'config.json') | ConvertFrom-Json
    $url = "http://127.0.0.1:$($config.SHOP_PORT)/healthz"
    try {
        $health = Invoke-RestMethod $url -TimeoutSec 3
        $rows = @(Get-Content (Join-Path $dir 'service.log') -Tail 500 |
            ForEach-Object { if ($_ -match 'INFO (\{.*\})$') { $Matches[1] | ConvertFrom-Json } })
        $times = @($rows | ForEach-Object ms | Sort-Object)
        $p95 = if ($times.Count) { $times[[int][Math]::Ceiling($times.Count * 0.95) - 1] }
        [pscustomobject]@{ Environment=$tier; Health='OK'; Release=$health.release;
            Requests=$rows.Count; Errors5xx=@($rows | Where-Object status -ge 500).Count; P95ms=$p95 }
    } catch {
        [pscustomobject]@{ Environment=$tier; Health='DOWN'; Message=$_.Exception.Message }
    }
}
