# Local development launcher for the Kshetrapal Core API.
# Loads .env (KEY=VALUE lines) into this process, uses JDK 25 if present, then runs `mvn spring-boot:run`.
# Values are never printed. Requires PostGIS and Keycloak from `docker compose up -d` and the Python engine.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

if (-not (Test-Path '.env')) { throw '.env not found: copy .env.example to .env and set local values' }
foreach ($line in Get-Content '.env') {
    $t = $line.Trim()
    if ($t -eq '' -or $t.StartsWith('#') -or -not $t.Contains('=')) { continue }
    $i = $t.IndexOf('=')
    [Environment]::SetEnvironmentVariable($t.Substring(0, $i).Trim(), $t.Substring($i + 1).Trim(), 'Process')
}

$jdk = 'F:\All_SOFTWARE_EXE\Java\jdk-25.0.5.1'
if (Test-Path $jdk) {
    $env:JAVA_HOME = $jdk
    $env:Path = "$jdk\bin;$env:Path"
}

Write-Host "Starting Core API on http://127.0.0.1:$($env:SERVER_PORT) (issuer $($env:KSHETRAPAL_SECURITY_ISSUER_URI))"
mvn spring-boot:run
