function Get-LauncherConfigPath {
    param(
        [string]$ProjectRoot
    )

    return Join-Path $ProjectRoot "start-vigil.local.psd1"
}

function Get-LauncherConfig {
    param(
        [string]$ProjectRoot
    )

    $configPath = Get-LauncherConfigPath -ProjectRoot $ProjectRoot
    if (-not (Test-Path $configPath)) {
        return @{}
    }

    $config = Import-PowerShellDataFile -Path $configPath
    if ($config -is [hashtable]) {
        return $config
    }

    return @{}
}

function Get-LauncherConfigString {
    param(
        [hashtable]$Config,
        [string]$Key
    )

    if ($null -eq $Config -or -not $Config.ContainsKey($Key)) {
        return ""
    }

    $value = $Config[$Key]
    if ($null -eq $value) {
        return ""
    }

    return ([string]$value).Trim()
}

function Get-LauncherConfigBoolean {
    param(
        [hashtable]$Config,
        [string]$Key,
        [bool]$Fallback = $false
    )

    if ($null -eq $Config -or -not $Config.ContainsKey($Key)) {
        return $Fallback
    }

    $value = $Config[$Key]
    if ($value -is [bool]) {
        return $value
    }

    if ($null -eq $value) {
        return $Fallback
    }

    $normalized = [string]$value
    switch ($normalized.Trim().ToLowerInvariant()) {
        "1" { return $true }
        "true" { return $true }
        "yes" { return $true }
        "on" { return $true }
        "0" { return $false }
        "false" { return $false }
        "no" { return $false }
        "off" { return $false }
        default { return $Fallback }
    }
}

function Get-LauncherConfiguredMode {
    param(
        [hashtable]$Config,
        [string]$Fallback = "customer_local"
    )

    $configured = Get-LauncherConfigString -Config $Config -Key "DefaultMode"
    switch ($configured.ToLowerInvariant()) {
        "demo_local" { return "demo_local" }
        "customer_local" { return "customer_local" }
        "pi_lite" { return "pi_lite" }
        default { return $Fallback }
    }
}

function Apply-LauncherEnvironmentDefaults {
    param(
        [hashtable]$Config
    )

    $authSecret = Get-LauncherConfigString -Config $Config -Key "AuthSecretKey"
    if ([string]::IsNullOrWhiteSpace($env:AUTH_SECRET_KEY) -and -not [string]::IsNullOrWhiteSpace($authSecret)) {
        $env:AUTH_SECRET_KEY = $authSecret
    }

    $databaseUrl = Get-LauncherConfigString -Config $Config -Key "DatabaseUrl"
    if ([string]::IsNullOrWhiteSpace($env:DATABASE_URL) -and -not [string]::IsNullOrWhiteSpace($databaseUrl)) {
        $env:DATABASE_URL = $databaseUrl
    }
}
