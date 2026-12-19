# Sets the Keycloak passwords of the four Kshetrapal dev users (realm "kshetrapal") to the values in .env.
# Local development only. Passwords are passed to the container as environment variables and never printed.
# Usage (from services/core-api):  powershell -NoProfile -ExecutionPolicy Bypass -File .\reset-dev-passwords.ps1
$ErrorActionPreference = 'Stop'
$envFile = Join-Path $PSScriptRoot '.env'
if (-not (Test-Path $envFile)) { throw ".env not found next to this script" }

$vars = @{}
foreach ($line in Get-Content $envFile) {
    if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*)$') { $vars[$Matches[1]] = $Matches[2].Trim() }
}
foreach ($k in 'KSHETRAPAL_KC_ADMIN_USERNAME', 'KSHETRAPAL_KC_ADMIN_PASSWORD') {
    if (-not $vars[$k]) { throw "$k is missing in .env" }
}

$users = [ordered]@{
    'dev-admin'   = 'KSHETRAPAL_DEV_ADMIN_PASSWORD'
    'dev-officer' = 'KSHETRAPAL_DEV_OFFICER_PASSWORD'
    'dev-manager' = 'KSHETRAPAL_DEV_MANAGER_PASSWORD'
    'dev-analyst' = 'KSHETRAPAL_DEV_ANALYST_PASSWORD'
}

$kcadm = '/opt/keycloak/bin/kcadm.sh'
$cfg = '/tmp/kshetrapal-kcadm.config'
$login = "$kcadm config credentials --config $cfg --server http://localhost:8080 --realm master --user `"`$KCU`" --password `"`$KCP`" >/dev/null"

foreach ($u in $users.Keys) {
    $pw = $vars[$users[$u]]
    if (-not $pw) { Write-Host "skip $u ($($users[$u]) missing in .env)"; continue }
    $script = "$login && $kcadm set-password --config $cfg -r kshetrapal --username $u --new-password `"`$NEWPW`""
    docker exec -e "KCU=$($vars['KSHETRAPAL_KC_ADMIN_USERNAME'])" -e "KCP=$($vars['KSHETRAPAL_KC_ADMIN_PASSWORD'])" -e "NEWPW=$pw" `
        kshetrapal-keycloak sh -c $script
    if ($LASTEXITCODE -ne 0) { throw "Failed to set the password for $u (is the kshetrapal-keycloak container running?)" }
    Write-Host "password set for $u"
}
docker exec kshetrapal-keycloak rm -f $cfg | Out-Null
Write-Host 'Done. Sign in with the passwords from .env.'
