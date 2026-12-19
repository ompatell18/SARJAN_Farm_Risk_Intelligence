# Kshetrapal · Phase 9 (H1) · Switch the Core API to the least-privilege database role "kshetrapal_runtime".
#
# Run it yourself, in a terminal, from services/core-api (PostGIS must be running; stop the Core API first):
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\activate-runtime-role.ps1
#
# What it does (nothing is printed, logged or passed on a command line in clear text):
#   1. applies src/main/resources/db/roles/least_privilege_runtime_role.sql as the database owner (idempotent);
#   2. asks you for a NEW password for kshetrapal_runtime (hidden input, typed twice);
#   3. hashes it locally into a SCRAM-SHA-256 verifier and sends only that verifier to PostgreSQL over stdin,
#      so the clear-text password never reaches the server, its logs or the process list; enables LOGIN;
#   4. updates .env in place: the current owner credentials move to KSHETRAPAL_DB_MIGRATION_USERNAME/_PASSWORD
#      (used by Flyway and docker-compose; values unchanged) and KSHETRAPAL_DB_USERNAME/_PASSWORD become
#      kshetrapal_runtime and the new password.
# Undo: in .env set KSHETRAPAL_DB_USERNAME/_PASSWORD back to the KSHETRAPAL_DB_MIGRATION_* values.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$container = 'kshetrapal-postgis'
$role = 'kshetrapal_runtime'

# SCRAM-SHA-256 verifier in PostgreSQL's format: SCRAM-SHA-256$<iterations>:<salt>$<StoredKey>:<ServerKey>
function New-ScramVerifier([string] $password) {
    $salt = [byte[]]::new(16)
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($salt)
    $kdf = [Security.Cryptography.Rfc2898DeriveBytes]::new([Text.Encoding]::UTF8.GetBytes($password), $salt, 4096,
            [Security.Cryptography.HashAlgorithmName]::SHA256)
    $hmac = [Security.Cryptography.HMACSHA256]::new($kdf.GetBytes(32))
    $clientKey = $hmac.ComputeHash([Text.Encoding]::ASCII.GetBytes('Client Key'))
    $serverKey = $hmac.ComputeHash([Text.Encoding]::ASCII.GetBytes('Server Key'))
    $storedKey = [Security.Cryptography.SHA256]::Create().ComputeHash($clientKey)
    'SCRAM-SHA-256$4096:' + [Convert]::ToBase64String($salt) + '$' + [Convert]::ToBase64String($storedKey) + ':' +
        [Convert]::ToBase64String($serverKey)
}
if ($env:KSHETRAPAL_SCRAM_SELFTEST) { return }   # lets a test dot-source the function without side effects

if (-not (Test-Path '.env')) { throw '.env not found' }
if (-not (docker ps --filter "name=^$container$" --format '{{.Names}}')) { throw "container $container is not running" }
if (Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue) {
    throw 'Something is listening on port 8080 (the Core API?). Stop it first, then run this script again.'
}

function Invoke-Psql([string] $sql) {
    $sql | docker exec -i $container sh -c 'psql -X -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
    if ($LASTEXITCODE -ne 0) { throw "psql failed (exit $LASTEXITCODE)" }
}

# 1 · role and privileges
Write-Host '1/4 Applying the least-privilege role script as the database owner...'
Invoke-Psql ([IO.File]::ReadAllText((Join-Path $PSScriptRoot 'src\main\resources\db\roles\least_privilege_runtime_role.sql')))

# 2 · new password (hidden)
function Read-Plain([string] $prompt) {
    $secure = Read-Host -Prompt $prompt -AsSecureString
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
}
$pw = Read-Plain "2/4 New password for $role (at least 16 characters; letters, digits and symbols, no spaces or quotes)"
if ($pw.Length -lt 16 -or $pw -notmatch '^[\x21-\x7E]+$' -or $pw -match "[`"'#\\]") {
    throw 'Rejected: use 16+ printable ASCII characters without spaces, quotes, # or backslash.'
}
if ((Read-Plain 'Type it again') -cne $pw) { throw 'The two entries differ; nothing was changed.' }

# 3 · SCRAM-SHA-256 verifier computed locally (RFC 7677 / PostgreSQL format), then LOGIN
$verifier = New-ScramVerifier $pw
Write-Host '3/4 Setting the password (as a SCRAM verifier) and enabling login...'
Invoke-Psql "ALTER ROLE $role LOGIN PASSWORD '$verifier';"

# 4 · .env (values never printed)
$lines = [Collections.Generic.List[string]]([IO.File]::ReadAllLines((Join-Path $PSScriptRoot '.env')))
function Get-EnvValue([string] $key) {
    foreach ($l in $lines) { $t = $l.Trim(); if ($t.StartsWith("$key=")) { return $t.Substring($key.Length + 1).Trim() } }
    return $null
}
function Set-EnvValue([string] $key, [string] $value) {
    for ($i = 0; $i -lt $lines.Count; $i++) { if ($lines[$i].Trim().StartsWith("$key=")) { $lines[$i] = "$key=$value"; return } }
    $lines.Add("$key=$value")
}
$user = Get-EnvValue 'KSHETRAPAL_DB_USERNAME'
if (-not (Get-EnvValue 'KSHETRAPAL_DB_MIGRATION_USERNAME')) {
    if (-not $user -or $user -eq $role) { throw '.env has no owner credentials to keep for migrations; nothing written.' }
    Set-EnvValue 'KSHETRAPAL_DB_MIGRATION_USERNAME' $user
    Set-EnvValue 'KSHETRAPAL_DB_MIGRATION_PASSWORD' (Get-EnvValue 'KSHETRAPAL_DB_PASSWORD')
}
Set-EnvValue 'KSHETRAPAL_DB_USERNAME' $role
Set-EnvValue 'KSHETRAPAL_DB_PASSWORD' $pw
[IO.File]::WriteAllLines((Join-Path $PSScriptRoot '.env'), $lines, (New-Object Text.UTF8Encoding($false)))
$pw = $null
Write-Host '4/4 .env updated: runtime = kshetrapal_runtime, migrations/docker-compose = the previous owner account.'
Write-Host 'Done. Start the Core API with .\run-local.ps1'
