param(
    [string]$BaseUrl = "http://127.0.0.1:5000"
)

$ErrorActionPreference = "Stop"

$checks = @(
    @{ Name = "Health"; Path = "/api/health" },
    @{ Name = "Live Status"; Path = "/api/live-status" },
    @{ Name = "System Stats"; Path = "/api/system-stats" },
    @{ Name = "Incidents"; Path = "/api/incidents" },
    @{ Name = "Reports"; Path = "/api/reports" }
)

$results = @()

foreach ($check in $checks) {
    $uri = "$BaseUrl$($check.Path)"
    $start = Get-Date

    try {
        $response = Invoke-WebRequest -Uri $uri -Method GET -UseBasicParsing -TimeoutSec 8
        $elapsed = (Get-Date) - $start
        $results += [PSCustomObject]@{
            Endpoint = $check.Name
            Path = $check.Path
            Status = "PASS"
            HttpCode = $response.StatusCode
            LatencyMs = [Math]::Round($elapsed.TotalMilliseconds, 0)
            Notes = "OK"
        }
    }
    catch {
        $elapsed = (Get-Date) - $start
        $statusCode = "N/A"
        if ($_.Exception.Response -and $_.Exception.Response.StatusCode) {
            $statusCode = [int]$_.Exception.Response.StatusCode
        }

        $results += [PSCustomObject]@{
            Endpoint = $check.Name
            Path = $check.Path
            Status = "FAIL"
            HttpCode = $statusCode
            LatencyMs = [Math]::Round($elapsed.TotalMilliseconds, 0)
            Notes = $_.Exception.Message
        }
    }
}

$passCount = ($results | Where-Object { $_.Status -eq "PASS" }).Count
$failCount = ($results | Where-Object { $_.Status -eq "FAIL" }).Count

Write-Host ""
Write-Host "VIGIL Reliability Check" -ForegroundColor Cyan
Write-Host "Base URL: $BaseUrl"
Write-Host "Run Time: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
Write-Host ""

$results | Format-Table -AutoSize

Write-Host ""
if ($failCount -eq 0) {
    Write-Host "RESULT: PASS ($passCount/$($checks.Count) endpoints healthy)" -ForegroundColor Green
    exit 0
}
else {
    Write-Host "RESULT: DEGRADED ($passCount pass, $failCount fail)" -ForegroundColor Yellow
    exit 1
}
