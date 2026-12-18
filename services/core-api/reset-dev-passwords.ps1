# Sets the Keycloak passwords of the four SARJAN dev users (realm "sarjan") to the values in .env.
# Local development only. Passwords are passed to the container as environment variables and never printed.
# Usage (from services/core-api):  powershell -NoProfile -ExecutionPolicy Bypass -File .\reset-dev-passwords.ps1
$ErrorActionPreference = 'Stop'
$envFile = Join-Path $PSScriptRoot '.env'
if (-not (Test-Path $envFile)) { throw ".env not found next to this script" }

$vars = @{}
foreach ($line in Get-Content $envFile) {
    if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*)$') { $vars[$Matches[1]] = $Matches[2].Trim() }
}
foreach ($k in 'SARJAN_KC_ADMIN_USERNAME', 'SARJAN_KC_ADMIN_PASSWORD') {
    if (-not $vars[$k]) { throw "$k is missing in .env" }
}

$users = [ordered]@{
    'dev-admin'   = 'SARJAN_DEV_ADMIN_PASSWORD'
    'dev-officer' = 'SARJAN_DEV_OFFICER_PASSWORD'
    'dev-manager' = 'SARJAN_DEV_MANAGER_PASSWORD'
    'dev-analyst' = 'SARJAN_DEV_ANALYST_PASSWORD'
}

$kcadm = '/opt/keycloak/bin/kcadm.sh'
$cfg = '/tmp/sarjan-kcadm.config'
$login = "$kcadm config credentials --config $cfg --server http://localhost:8080 --realm master --user `"`$KCU`" --password `"`$KCP`" >/dev/null"

foreach ($u in $users.Keys) {
    $pw = $vars[$users[$u]]
    if (-not $pw) { Write-Host "skip $u ($($users[$u]) missing in .env)"; continue }
    $script = "$login && $kcadm set-password --config $cfg -r sarjan --username $u --new-password `"`$NEWPW`""
    docker exec -e "KCU=$($vars['SARJAN_KC_ADMIN_USERNAME'])" -e "KCP=$($vars['SARJAN_KC_ADMIN_PASSWORD'])" -e "NEWPW=$pw" `
        sarjan-keycloak sh -c $script
    if ($LASTEXITCODE -ne 0) { throw "Failed to set the password for $u (is the sarjan-keycloak container running?)" }
    Write-Host "password set for $u"
}
docker exec sarjan-keycloak rm -f $cfg | Out-Null
Write-Host 'Done. Sign in with the passwords from .env.'
