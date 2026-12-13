param(
    [ValidateSet("demo_local", "customer_local", "pi_lite")]
    [string]$Mode = "customer_local"
)

$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$frontendPath = Join-Path $projectRoot "frontend"
$venvPython = Join-Path $projectRoot ".venv\\Scripts\\python.exe"
$launcherConfigScript = Join-Path $projectRoot "scripts\\launcher_config.ps1"

if (Test-Path $launcherConfigScript) {
    . $launcherConfigScript
    $launcherConfig = Get-LauncherConfig -ProjectRoot $projectRoot
    Apply-LauncherEnvironmentDefaults -Config $launcherConfig

    if (-not $PSBoundParameters.ContainsKey("Mode")) {
        $Mode = Get-LauncherConfiguredMode -Config $launcherConfig -Fallback $Mode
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
        Write-Host "Set AUTH_SECRET_KEY to a 16+ character secret and rerun bootstrap." -ForegroundColor Yellow
    }
    exit 1
}

$databaseError = Get-DatabaseValidationError -Mode $Mode
if ($databaseError) {
    Write-Host $databaseError -ForegroundColor Red
    exit 1
}

if ($Mode -eq "demo_local" -and [string]::IsNullOrWhiteSpace($authSecret)) {
    $env:AUTH_SECRET_KEY = [guid]::NewGuid().ToString("N")
    $authSecret = $env:AUTH_SECRET_KEY
    Write-Host "Generated temporary AUTH_SECRET_KEY for demo_local bootstrap." -ForegroundColor Yellow
} elseif (-not [string]::IsNullOrWhiteSpace($authSecret)) {
    $env:AUTH_SECRET_KEY = $authSecret
}

$env:VIGIL_MODE = $Mode

Write-Host "Installing backend dependencies..." -ForegroundColor Cyan
& $pythonCmd -m pip install -r (Join-Path $projectRoot "requirements.txt")
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

Write-Host "Installing frontend dependencies..." -ForegroundColor Cyan
$npmCmd = if ($env:OS -eq "Windows_NT" -and (Get-Command npm.cmd -ErrorAction SilentlyContinue)) { "npm.cmd" } else { "npm" }
Push-Location $frontendPath
& $npmCmd install
$npmExit = $LASTEXITCODE
if ($npmExit -eq 0) {
    Write-Host "Building frontend bundle for single-link serving..." -ForegroundColor Cyan
    & $npmCmd run build
    $npmExit = $LASTEXITCODE
}
Pop-Location
if ($npmExit -ne 0) {
    exit $npmExit
}

Write-Host "Running preflight..." -ForegroundColor Cyan
& $pythonCmd -m scripts.preflight run --mode $Mode
$preflightExit = $LASTEXITCODE
if ($preflightExit -ne 0) {
    Write-Host "Preflight failed. Fix the failing checks above, then rerun bootstrap." -ForegroundColor Red
    exit $preflightExit
}

Write-Host "Running database migrations..." -ForegroundColor Cyan
Push-Location $projectRoot
& $pythonCmd -m alembic upgrade head
$alembicExit = $LASTEXITCODE
Pop-Location
if ($alembicExit -ne 0) {
    exit $alembicExit
}
exit 0
