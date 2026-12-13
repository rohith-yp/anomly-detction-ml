param(
    [ValidateSet("demo_local", "customer_local", "pi_lite")]
    [string]$Mode = "customer_local",
    [switch]$SkipBootstrap,
    [string]$AdminEmail = "",
    [string]$AdminPassword = "",
    [string]$AdminName = "Local Admin",
    [string]$AdminPhone = "",
    [switch]$UpdateAdminPassword,
    [switch]$SyncDefaultUsers
)

$ErrorActionPreference = "Stop"

$projectRoot = $PSScriptRoot
$frontendPath = Join-Path $projectRoot "frontend"
$bootstrapScript = Join-Path $projectRoot "scripts\\bootstrap.ps1"
$venvPython = Join-Path $projectRoot ".venv\\Scripts\\python.exe"
$launcherConfigScript = Join-Path $projectRoot "scripts\\launcher_config.ps1"

if (Test-Path $launcherConfigScript) {
    . $launcherConfigScript
    $launcherConfig = Get-LauncherConfig -ProjectRoot $projectRoot
    Apply-LauncherEnvironmentDefaults -Config $launcherConfig

    if (-not $PSBoundParameters.ContainsKey("Mode")) {
        $Mode = Get-LauncherConfiguredMode -Config $launcherConfig -Fallback $Mode
    }
    if (-not $PSBoundParameters.ContainsKey("SyncDefaultUsers")) {
        $SyncDefaultUsers = Get-LauncherConfigBoolean -Config $launcherConfig -Key "SyncDefaultUsers" -Fallback:$SyncDefaultUsers
    }
}

function Get-ConfiguredAuthSecret {
    if (-not [string]::IsNullOrWhiteSpace($env:AUTH_SECRET_KEY)) {
        return $env:AUTH_SECRET_KEY.Trim()
    }
    if (-not [string]::IsNullOrWhiteSpace($env:FLASK_SECRET_KEY)) {
        return $env:FLASK_SECRET_KEY.Trim()
    }
    return ""
}

function Get-AuthSecretValidationError {
    param(
        [string]$Secret,
        [switch]$RequireCustomerStrength
    )

    if ([string]::IsNullOrWhiteSpace($Secret)) {
        if ($RequireCustomerStrength) {
            return "AUTH_SECRET_KEY is required for customer_local. Demo-only temporary secrets are not allowed."
        }
        return $null
    }

    $normalized = $Secret.Trim()
    $lowered = $normalized.ToLowerInvariant()
    $weakValues = @(
        "123456",
        "12345678",
        "change-me",
        "changeme",
        "customer-secret",
        "demo-secret",
        "dev-change-me",
        "letmein",
        "my-secret-key",
        "password",
        "qwerty",
        "replace-with-a-real-secret",
        "secret",
        "temp-secret",
        "temporary-secret",
        "test-secret",
        "your-secret-here"
    )

    if ($lowered -eq "dev-change-me") {
        return "AUTH_SECRET_KEY must not use the insecure placeholder value 'dev-change-me'."
    }

    if (-not $RequireCustomerStrength) {
        return $null
    }

    if ($weakValues -contains $lowered) {
        return "AUTH_SECRET_KEY must not use a placeholder or guessable value for customer_local."
    }
    if ($normalized.Length -lt 16) {
        return "AUTH_SECRET_KEY must be at least 16 characters for customer_local."
    }
    if ($normalized -match '^\d+$') {
        return "AUTH_SECRET_KEY must not be numeric-only for customer_local."
    }
    $uniqueChars = @($normalized.ToCharArray() | Select-Object -Unique).Count
    if ($uniqueChars -lt 4) {
        return "AUTH_SECRET_KEY must contain enough variation to avoid trivial guessing for customer_local."
    }

    return $null
}

function Get-DatabaseValidationError {
    param(
        [string]$Mode
    )

    $databaseUrl = ""
    if (-not [string]::IsNullOrWhiteSpace($env:DATABASE_URL)) {
        $databaseUrl = $env:DATABASE_URL.Trim()
    }

    if ($Mode -ne "customer_local") {
        return $null
    }

    if ([string]::IsNullOrWhiteSpace($databaseUrl)) {
        return "customer_local requires DATABASE_URL to point to PostgreSQL. SQLite is reserved for demo_local and test-only boot paths."
    }

    $lowered = $databaseUrl.ToLowerInvariant()
    if (
        -not $lowered.StartsWith("postgres://") -and
        -not $lowered.StartsWith("postgresql://") -and
        -not $lowered.StartsWith("postgresql+psycopg://")
    ) {
        return "customer_local requires a PostgreSQL DATABASE_URL. SQLite is reserved for demo_local and test-only boot paths."
    }

    return $null
}

if (Test-Path $venvPython) {
    $pythonCmd = $venvPython
} else {
    $pythonCmd = "python"
}

$authSecret = Get-ConfiguredAuthSecret
$authSecretError = Get-AuthSecretValidationError -Secret $authSecret -RequireCustomerStrength:($Mode -ne "demo_local")
if ($authSecretError) {
    Write-Host $authSecretError -ForegroundColor Red
    if ($Mode -ne "demo_local") {
        Write-Host "Set AUTH_SECRET_KEY to a 16+ character secret, then rerun start-vigil.ps1." -ForegroundColor Yellow
    }
    exit 1
}

$databaseError = Get-DatabaseValidationError -Mode $Mode
if ($databaseError) {
    Write-Host $databaseError -ForegroundColor Red
    exit 1
}

if (-not [string]::IsNullOrWhiteSpace($AdminEmail) -and [string]::IsNullOrWhiteSpace($AdminPassword)) {
    Write-Host "AdminEmail was provided without AdminPassword. Pass both values or omit both." -ForegroundColor Red
    exit 1
}

if (-not [string]::IsNullOrWhiteSpace($AdminPassword) -and [string]::IsNullOrWhiteSpace($AdminEmail)) {
    Write-Host "AdminPassword was provided without AdminEmail. Pass both values or omit both." -ForegroundColor Red
    exit 1
}

if ($SyncDefaultUsers -and (-not [string]::IsNullOrWhiteSpace($AdminEmail) -or -not [string]::IsNullOrWhiteSpace($AdminPassword))) {
    Write-Host "Use either -SyncDefaultUsers or -AdminEmail/-AdminPassword, not both." -ForegroundColor Red
    exit 1
}

if ($Mode -eq "demo_local" -and [string]::IsNullOrWhiteSpace($authSecret)) {
    $env:AUTH_SECRET_KEY = [guid]::NewGuid().ToString("N")
    $authSecret = $env:AUTH_SECRET_KEY
    Write-Host "Generated temporary AUTH_SECRET_KEY for demo_local." -ForegroundColor Yellow
} elseif (-not [string]::IsNullOrWhiteSpace($authSecret)) {
    $env:AUTH_SECRET_KEY = $authSecret
}

$modeEnv = if ($Mode -eq "demo_local") {
    @{
        VIGIL_MODE = "demo_local"
        DEMO_MODE = "1"
        DEMO_AUTH_ENABLED = "1"
        DEMO_FEATURES_ENABLED = "1"
        SEED_DEMO_USERS = "1"
        ALLOW_SELF_REGISTER = "1"
        PROTECT_DEMO_BOOKING_CREATE = "0"
        OFFLINE_MODE_DEFAULT = "0"
        ONLINE_MODE_LOCKED = "0"
        SIMULATOR_ENABLED = "1"
    }
} elseif ($Mode -eq "pi_lite") {
    @{
        VIGIL_MODE = "pi_lite"
        DEMO_MODE = "0"
        DEMO_AUTH_ENABLED = "0"
        DEMO_FEATURES_ENABLED = "0"
        SEED_DEMO_USERS = "0"
        ALLOW_SELF_REGISTER = "0"
        PROTECT_DEMO_BOOKING_CREATE = "1"
        OFFLINE_MODE_DEFAULT = "0"
        ONLINE_MODE_LOCKED = "0"
        SIMULATOR_ENABLED = "0"
    }
} else {
    @{
        VIGIL_MODE = "customer_local"
        DEMO_MODE = "0"
        DEMO_AUTH_ENABLED = "0"
        DEMO_FEATURES_ENABLED = "0"
        SEED_DEMO_USERS = "0"
        ALLOW_SELF_REGISTER = "0"
        PROTECT_DEMO_BOOKING_CREATE = "1"
        OFFLINE_MODE_DEFAULT = "0"
        ONLINE_MODE_LOCKED = "0"
        SIMULATOR_ENABLED = "0"
    }
}

foreach ($entry in $modeEnv.GetEnumerator()) {
    Set-Item -Path ("Env:" + $entry.Key) -Value $entry.Value
}

Write-Host "Starting VIGIL ($Mode)..." -ForegroundColor Cyan
Write-Host "Single Link (Combined App): http://127.0.0.1:5000" -ForegroundColor Green
Write-Host "Dev Proxy (Hot Reload):     http://localhost:3000" -ForegroundColor Gray
if ($launcherConfig -and $launcherConfig.Count -gt 0) {
    Write-Host "Loaded local launcher defaults from start-vigil.local.psd1" -ForegroundColor DarkGray
}
Write-Host ""

if (-not $SkipBootstrap) {
    Write-Host "Running bootstrap..." -ForegroundColor Cyan
    & $bootstrapScript -Mode $Mode
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
    Write-Host ""
}

if ($Mode -eq "demo_local") {
    Write-Host "Seeding supported demo users..." -ForegroundColor Cyan
    & $pythonCmd -m scripts.demo_data --mode demo_local seed
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
    Write-Host ""
} elseif ($SyncDefaultUsers) {
    Write-Host "Syncing default local pilot users..." -ForegroundColor Cyan
    & $pythonCmd -m scripts.user_admin --mode $Mode sync-defaults
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
    Write-Host ""
} elseif (-not [string]::IsNullOrWhiteSpace($AdminEmail)) {
    Write-Host "Ensuring customer admin user..." -ForegroundColor Cyan
    $adminArgs = @(
        "-m", "scripts.user_admin",
        "--mode", $Mode,
        "ensure",
        "--email", $AdminEmail,
        "--password", $AdminPassword,
        "--name", $AdminName
    )
    if (-not [string]::IsNullOrWhiteSpace($AdminPhone)) {
        $adminArgs += @("--phone", $AdminPhone)
    }
    if ($UpdateAdminPassword) {
        $adminArgs += "--update-password"
    }
    & $pythonCmd @adminArgs
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
    Write-Host ""
} elseif ($Mode -eq "customer_local") {
    Write-Host "customer_local does not auto-seed local pilot users." -ForegroundColor Yellow
    Write-Host "For the supported Vigil starter accounts, rerun with -SyncDefaultUsers or run:" -ForegroundColor Yellow
    Write-Host "  python -m scripts.user_admin --mode customer_local sync-defaults" -ForegroundColor Gray
    Write-Host "For a custom strong admin instead, run:" -ForegroundColor Yellow
    Write-Host "  python -m scripts.user_admin --mode customer_local ensure --email you@example.com --password 'YourStrongPassword123!' --name 'Local Admin'" -ForegroundColor Gray
    Write-Host ""
}

$backendEnvLines = @(
    "`$env:VIGIL_MODE='$($modeEnv.VIGIL_MODE)'",
    "`$env:DEMO_MODE='$($modeEnv.DEMO_MODE)'",
    "`$env:DEMO_AUTH_ENABLED='$($modeEnv.DEMO_AUTH_ENABLED)'",
    "`$env:DEMO_FEATURES_ENABLED='$($modeEnv.DEMO_FEATURES_ENABLED)'",
    "`$env:SEED_DEMO_USERS='$($modeEnv.SEED_DEMO_USERS)'",
    "`$env:ALLOW_SELF_REGISTER='$($modeEnv.ALLOW_SELF_REGISTER)'",
    "`$env:PROTECT_DEMO_BOOKING_CREATE='$($modeEnv.PROTECT_DEMO_BOOKING_CREATE)'",
    "`$env:OFFLINE_MODE_DEFAULT='$($modeEnv.OFFLINE_MODE_DEFAULT)'",
    "`$env:ONLINE_MODE_LOCKED='$($modeEnv.ONLINE_MODE_LOCKED)'",
    "`$env:SIMULATOR_ENABLED='$($modeEnv.SIMULATOR_ENABLED)'",
    "`$env:AUTH_SECRET_KEY='$($authSecret)'"
)

$backendCmdParts = @("Set-Location '$projectRoot'") + $backendEnvLines + @(
    "Write-Host 'VIGIL Backend ($Mode)' -ForegroundColor Green",
    "& '$pythonCmd' -m backend.app"
)
$backendCmd = $backendCmdParts -join "; "

$npmCmd = if ($env:OS -eq "Windows_NT" -and (Get-Command npm.cmd -ErrorAction SilentlyContinue)) { "npm.cmd" } else { "npm" }
$frontendCmd = @(
    "Set-Location '$frontendPath'",
    "Remove-Item Env:VITE_API_BASE_URL -ErrorAction SilentlyContinue",
    "Write-Host 'VIGIL Frontend ($Mode)' -ForegroundColor Green",
    "$npmCmd run dev"
) -join "; "

Write-Host "Launching backend window..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", $backendCmd -WindowStyle Normal

Write-Host "Waiting for backend health..." -ForegroundColor Yellow
Start-Sleep -Seconds 5

try {
    Invoke-WebRequest -Uri "http://127.0.0.1:5000/api/health" -Method GET -UseBasicParsing -TimeoutSec 3 | Out-Null
    Write-Host "Backend is reachable at http://127.0.0.1:5000" -ForegroundColor Green
} catch {
    Write-Host "Backend may still be starting; check the spawned backend window." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "Launching frontend window..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", $frontendCmd -WindowStyle Normal

Write-Host ""
Write-Host "VIGIL launcher complete." -ForegroundColor Green
Write-Host "Mode: $Mode" -ForegroundColor Cyan
Write-Host "Press Ctrl+C to stop the launcher. Close the spawned windows to stop the services." -ForegroundColor Gray

while ($true) {
    Start-Sleep -Seconds 10
}
