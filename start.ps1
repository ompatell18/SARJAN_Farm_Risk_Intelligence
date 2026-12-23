<#
.SYNOPSIS
    Starts the entire Kshetrapal Farm Risk Intelligence local stack with one command.

.DESCRIPTION
    Starts and health-checks all 5 components in dependency order:
      1. PostGIS (Docker)               - 127.0.0.1:55432 (or KSHETRAPAL_DB_PORT)
      2. Keycloak (Docker)              - http://localhost:8180
      3. AI & Geospatial Engine         - http://127.0.0.1:8000
      4. Core API (Spring Boot)         - http://127.0.0.1:8080
      5. Frontend (React + Vite)        - http://localhost:5173

    Logs are written to ./logs/ (gitignored). Press Ctrl+C to stop the local
    app processes cleanly.

.PARAMETER StopDocker
    Also stop the PostGIS and Keycloak Docker containers when exiting.
#>
[CmdletBinding()]
param(
    [switch]$StopDocker
)

$ErrorActionPreference = 'Stop'
$RepoRoot = $PSScriptRoot
$LogDir = Join-Path $RepoRoot 'logs'
New-Item -ItemType Directory -Path $LogDir -Force | Out-Null

$CoreApiDir = Join-Path $RepoRoot 'services\core-api'
$AiEngineDir = Join-Path $RepoRoot 'services\ai-geo-engine'
$FrontendDir = Join-Path $RepoRoot 'frontend'

$ManagedProcesses = [System.Collections.Generic.List[hashtable]]::new()

function Write-Step([string]$Message) {
    Write-Host "`n==> $Message" -ForegroundColor Cyan
}

function Write-Ok([string]$Message) {
    Write-Host "    [OK] $Message" -ForegroundColor Green
}

function Write-Warn([string]$Message) {
    Write-Host "    [WARN] $Message" -ForegroundColor Yellow
}

function Test-PortInUse([int]$Port) {
    $conn = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    return ($null -ne $conn)
}

function Test-DockerReady {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $null = docker info --format '{{.ServerVersion}}' 2>&1
        return ($LASTEXITCODE -eq 0)
    } finally {
        $ErrorActionPreference = $prev
    }
}

function Wait-DockerHealthy([string]$ContainerName, [int]$TimeoutSeconds = 120) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        while ((Get-Date) -lt $deadline) {
            $status = (docker inspect --format '{{.State.Health.Status}}' $ContainerName 2>$null)
            if ($LASTEXITCODE -eq 0 -and $status -eq 'healthy') {
                Write-Ok "$ContainerName is healthy"
                return
            }
            if ($status -eq 'unhealthy') {
                throw "$ContainerName reported unhealthy. Check: docker logs $ContainerName"
            }
            Start-Sleep -Seconds 2
        }
        throw "Timed out waiting for $ContainerName to become healthy after ${TimeoutSeconds}s."
    } finally {
        $ErrorActionPreference = $prev
    }
}

function Wait-HttpReady([string]$Name, [string]$Url, [System.Diagnostics.Process]$Process, [string]$LogFile, [int]$TimeoutSeconds = 120) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        if ($Process.HasExited) {
            $tail = if (Test-Path $LogFile) { (Get-Content $LogFile -Tail 25) -join "`n" } else { '(no log output)' }
            throw "$Name exited unexpectedly (code $($Process.ExitCode)). Last log lines:`n$tail"
        }
        try {
            $resp = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
            if ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 400) {
                Write-Ok "$Name is ready ($Url)"
                return
            }
        } catch {
            # Not ready yet
        }
        Start-Sleep -Seconds 2
    }
    throw "Timed out waiting for $Name at $Url after ${TimeoutSeconds}s. Check $LogFile"
}

function Start-ManagedProcess([string]$Name, [string]$FilePath, [string]$ArgumentList, [string]$WorkingDirectory, [string]$LogBaseName) {
    $stdoutLog = Join-Path $LogDir "$LogBaseName.log"
    $stderrLog = Join-Path $LogDir "$LogBaseName.err.log"
    Remove-Item $stdoutLog, $stderrLog -Force -ErrorAction SilentlyContinue

    $proc = Start-Process -FilePath $FilePath `
        -ArgumentList $ArgumentList `
        -WorkingDirectory $WorkingDirectory `
        -RedirectStandardOutput $stdoutLog `
        -RedirectStandardError $stderrLog `
        -WindowStyle Hidden `
        -PassThru

    $ManagedProcesses.Add(@{
        Name      = $Name
        Process   = $proc
        StdoutLog = $stdoutLog
        StderrLog = $stderrLog
    })
    return $proc
}

function Stop-AllManagedProcesses {
    if ($ManagedProcesses.Count -eq 0) { return }
    Write-Step "Stopping local services..."
    for ($i = $ManagedProcesses.Count - 1; $i -ge 0; $i--) {
        $entry = $ManagedProcesses[$i]
        $proc = $entry.Process
        if ($null -ne $proc -and -not $proc.HasExited) {
            & taskkill /PID $proc.Id /T /F 2>$null | Out-Null
            Write-Ok "Stopped $($entry.Name) (PID $($proc.Id))"
        }
    }
    if ($StopDocker) {
        Write-Step "Stopping Docker containers..."
        Push-Location $CoreApiDir
        $prev = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            docker compose stop | Out-Null
            Write-Ok "Docker containers stopped"
        } finally {
            $ErrorActionPreference = $prev
            Pop-Location
        }
    }
}

try {
    # --- Preflight checks ---
    Write-Step "Running preflight checks..."
    if (-not (Test-DockerReady)) {
        $dockerCandidates = @(
            (Join-Path $env:LOCALAPPDATA 'Programs\DockerDesktop\Docker Desktop.exe'),
            'C:\Program Files\Docker\Docker\Docker Desktop.exe'
        )
        $dockerDesktop = $dockerCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
        if ($dockerDesktop) {
            Write-Warn "Docker is not running. Starting Docker Desktop..."
            Start-Process -FilePath $dockerDesktop | Out-Null
            $dockerDeadline = (Get-Date).AddSeconds(90)
            while ((Get-Date) -lt $dockerDeadline -and -not (Test-DockerReady)) {
                Start-Sleep -Seconds 3
            }
        }
        if (-not (Test-DockerReady)) {
            throw "Docker is not running. Start Docker Desktop and try again."
        }
    }
    Write-Ok "Docker daemon is running"

    $coreEnv = Join-Path $CoreApiDir '.env'
    $coreEnvExample = Join-Path $CoreApiDir '.env.example'
    if (-not (Test-Path $coreEnv)) {
        if (Test-Path $coreEnvExample) {
            Copy-Item $coreEnvExample $coreEnv
            Write-Warn "Copied services/core-api/.env.example -> .env"
        } else {
            throw "Missing $coreEnv"
        }
    }

    $aiPython = Join-Path $AiEngineDir '.venv\Scripts\python.exe'
    if (-not (Test-Path $aiPython)) {
        throw "Python venv not found at $aiPython. Create it and install requirements.txt first."
    }

    $frontendModules = Join-Path $FrontendDir 'node_modules'
    if (-not (Test-Path $frontendModules)) {
        Write-Step "Installing frontend dependencies (npm ci)..."
        Push-Location $FrontendDir
        try {
            npm ci
            if ($LASTEXITCODE -ne 0) { throw "npm ci failed" }
        } finally {
            Pop-Location
        }
    }

    foreach ($p in @(
        @{ Port = 8000; Name = 'AI Engine' },
        @{ Port = 8080; Name = 'Core API' },
        @{ Port = 5173; Name = 'Frontend' }
    )) {
        if (Test-PortInUse $p.Port) {
            throw "Port $($p.Port) ($($p.Name)) is already in use. Stop the existing process and retry."
        }
    }
    Write-Ok "Ports 8000, 8080, 5173 are free"

    # --- 1 & 2. PostGIS + Keycloak ---
    Write-Step "Starting PostGIS & Keycloak (Docker Compose)..."
    Push-Location $CoreApiDir
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        docker compose up -d
        if ($LASTEXITCODE -ne 0) { throw "docker compose up -d failed" }
    } finally {
        $ErrorActionPreference = $prev
        Pop-Location
    }
    Wait-DockerHealthy -ContainerName 'kshetrapal-postgis' -TimeoutSeconds 90
    Wait-DockerHealthy -ContainerName 'kshetrapal-keycloak' -TimeoutSeconds 150

    # --- 3. AI & Geospatial Engine ---
    Write-Step "Starting AI & Geospatial Engine (port 8000)..."
    $aiProc = Start-ManagedProcess `
        -Name 'AI & Geospatial Engine' `
        -FilePath $aiPython `
        -ArgumentList '-m uvicorn main:app --reload --port 8000' `
        -WorkingDirectory $AiEngineDir `
        -LogBaseName 'ai-engine'
    Wait-HttpReady -Name 'AI Engine' -Url 'http://127.0.0.1:8000/health' -Process $aiProc -LogFile (Join-Path $LogDir 'ai-engine.err.log') -TimeoutSeconds 60

    # --- 4. Core API ---
    Write-Step "Starting Core API (port 8080)..."
    $coreProc = Start-ManagedProcess `
        -Name 'Core API' `
        -FilePath 'powershell.exe' `
        -ArgumentList '-NoProfile -ExecutionPolicy Bypass -File .\run-local.ps1' `
        -WorkingDirectory $CoreApiDir `
        -LogBaseName 'core-api'
    Wait-HttpReady -Name 'Core API' -Url 'http://127.0.0.1:8080/actuator/health' -Process $coreProc -LogFile (Join-Path $LogDir 'core-api.log') -TimeoutSeconds 120

    # --- 5. Frontend ---
    Write-Step "Starting Frontend (port 5173)..."
    $feProc = Start-ManagedProcess `
        -Name 'Frontend' `
        -FilePath 'cmd.exe' `
        -ArgumentList '/c npm run dev' `
        -WorkingDirectory $FrontendDir `
        -LogBaseName 'frontend'
    Wait-HttpReady -Name 'Frontend' -Url 'http://localhost:5173/' -Process $feProc -LogFile (Join-Path $LogDir 'frontend.log') -TimeoutSeconds 60

    # --- Summary ---
    Write-Host "`n============================================================" -ForegroundColor Green
    Write-Host " Kshetrapal Farm Risk Intelligence is UP" -ForegroundColor Green
    Write-Host "============================================================" -ForegroundColor Green
    Write-Host "  Frontend:   http://localhost:5173/"
    Write-Host "  Core API:   http://127.0.0.1:8080/actuator/health"
    Write-Host "  AI Engine:  http://127.0.0.1:8000/docs"
    Write-Host "  Keycloak:   http://localhost:8180/"
    Write-Host "  Logs:       $LogDir"
    Write-Host "------------------------------------------------------------"
    Write-Host " Press Ctrl+C to stop local services (AI Engine, Core API, Frontend)."
    Write-Host "============================================================`n"

    # Keep script alive and monitor child processes
    while ($true) {
        foreach ($entry in $ManagedProcesses) {
            if ($entry.Process.HasExited) {
                throw "$($entry.Name) stopped unexpectedly (exit code $($entry.Process.ExitCode)). Check $($entry.StdoutLog) and $($entry.StderrLog)"
            }
        }
        Start-Sleep -Seconds 3
    }
}
finally {
    Stop-AllManagedProcesses
}
