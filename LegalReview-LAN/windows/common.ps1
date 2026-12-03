$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$AppRoot = Split-Path -Parent $PSScriptRoot
$PythonExe = Join-Path $AppRoot 'runtime\python\python.exe'
$OllamaExe = Join-Path $AppRoot 'runtime\ollama\ollama.exe'
$LogDir = Join-Path $AppRoot 'logs'
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

function Check-Windows {
    if (-not [Environment]::Is64BitOperatingSystem -or $env:PROCESSOR_ARCHITECTURE -eq 'ARM64') {
        throw 'This package requires an Intel/AMD 64-bit Windows PC.'
    }
    $Build = [int](Get-CimInstance Win32_OperatingSystem).BuildNumber
    if ($Build -lt 19045) { throw 'Windows 10 22H2 or Windows 11 is required.' }
}

function Get-VerifiedDownload([string]$Url, [string]$Destination, [string]$Sha256) {
    if (Test-Path -LiteralPath $Destination) {
        if ((Get-FileHash -LiteralPath $Destination -Algorithm SHA256).Hash -eq $Sha256) { return }
    }
    Write-Host "Downloading $Url"
    $Partial = $Destination + '.partial'
    if (Get-Command curl.exe -ErrorAction SilentlyContinue) {
        & curl.exe --fail --location --retry 3 --connect-timeout 30 --output $Partial $Url
        if ($LASTEXITCODE -ne 0) { throw 'Download failed. Check internet access and run setup again.' }
    } else {
        Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile $Partial
    }
    if ((Get-FileHash -LiteralPath $Partial -Algorithm SHA256).Hash -ne $Sha256) {
        throw 'Downloaded file checksum did not match. Setup stopped; run it again.'
    }
    Move-Item -LiteralPath $Partial -Destination $Destination -Force
}

function Ensure-AI {
    if (-not (Test-Path -LiteralPath $OllamaExe)) { throw 'Run SETUP_WINDOWS.cmd first.' }
    $PidFile = Join-Path $AppRoot 'runtime\ollama.pid'
    $Owned = $false
    if (Test-Path -LiteralPath $PidFile) {
        $ServicePid = 0
        if ([int]::TryParse((Get-Content -LiteralPath $PidFile -Raw).Trim(), [ref]$ServicePid)) {
            $Process = Get-Process -Id $ServicePid -ErrorAction SilentlyContinue
            if ($Process -and $Process.Path -eq $OllamaExe) { $Owned = $true }
        }
    }
    $Listening = $false
    try {
        $Response = Invoke-RestMethod -Uri 'http://127.0.0.1:11435/api/version' -TimeoutSec 3
        $Listening = $true
    } catch {}
    if ($Listening -and -not $Owned) { throw 'Port 11435 is occupied by another service. Stop that service before starting this portal.' }
    $env:OLLAMA_HOST = '127.0.0.1:11435'
    $env:OLLAMA_NO_CLOUD = '1'
    $env:OLLAMA_MODELS = Join-Path $AppRoot 'runtime\models'
    $env:OLLAMA_NUM_PARALLEL = '1'
    $env:OLLAMA_MAX_LOADED_MODELS = '1'
    $env:OLLAMA_CONTEXT_LENGTH = '16384'
    $env:OLLAMA_KEEP_ALIVE = '2m'
    if (-not $Owned) {
        $Process = Start-Process -FilePath $OllamaExe -ArgumentList 'serve' -WindowStyle Hidden -PassThru -WorkingDirectory $AppRoot -RedirectStandardOutput (Join-Path $LogDir 'ollama-out.log') -RedirectStandardError (Join-Path $LogDir 'ollama.log')
        Set-Content -LiteralPath $PidFile -Value $Process.Id -Encoding ASCII
    }
    for ($i=0; $i -lt 45; $i++) {
        try {
            $Response = Invoke-RestMethod -Uri 'http://127.0.0.1:11435/api/version' -TimeoutSec 2
            return
        } catch { Start-Sleep -Seconds 1 }
    }
    throw 'Local AI did not start. See logs\ollama.log.'
}
