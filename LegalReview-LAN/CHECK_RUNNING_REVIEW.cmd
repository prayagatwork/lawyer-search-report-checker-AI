@echo off
setlocal
set "LEGAL_REVIEW_CHECK_ROOT=%~dp0"
set "LEGAL_REVIEW_CHECK_FILE=%~f0"
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -Command "$body=[IO.File]::ReadAllText($env:LEGAL_REVIEW_CHECK_FILE); $marker='# LEGAL_REVIEW_EMBEDDED_POWERSHELL'; $position=$body.LastIndexOf($marker,[StringComparison]::Ordinal); if($position -lt 0){throw 'The checker is incomplete. Copy the complete CMD file again.'}; & ([ScriptBlock]::Create($body.Substring($position+$marker.Length)))"
set "LegalReviewStatusExit=%ERRORLEVEL%"
pause
exit /b %LegalReviewStatusExit%
# LEGAL_REVIEW_EMBEDDED_POWERSHELL
$ErrorActionPreference = 'Stop'
$Candidates = @()
if ($env:LEGAL_REVIEW_CHECK_ROOT) { $Candidates += $env:LEGAL_REVIEW_CHECK_ROOT }
if ($PSScriptRoot) { $Candidates += (Split-Path -Parent $PSScriptRoot) }
$DesktopFolder = [Environment]::GetFolderPath('Desktop')
if ($DesktopFolder) { $Candidates += (Join-Path $DesktopFolder 'LegalReview-LAN') }
if ($env:USERPROFILE) { $Candidates += (Join-Path $env:USERPROFILE 'Desktop\LegalReview-LAN') }
$AppRoot = $Candidates | Where-Object { Test-Path -LiteralPath (Join-Path $_ 'config.local.json') } | Select-Object -First 1
if (-not $AppRoot) {
    Write-Host 'The installed portal folder was not found. Copy this checker into the LegalReview-LAN folder containing config.local.json and run it again.'
    exit 1
}
$LogDir = Join-Path $AppRoot 'logs'
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$OutputFile = Join-Path $LogDir 'running-review-check.txt'
Set-Content -LiteralPath $OutputFile -Value 'LEGAL REVIEW LAN - LIVE HOST CHECK' -Encoding UTF8

function Write-Report([string]$Text) {
    Write-Host $Text
    Add-Content -LiteralPath $OutputFile -Value $Text -Encoding UTF8
}

function Get-OwnedAISample {
    $Runtime = [IO.Path]::GetFullPath((Join-Path $AppRoot 'runtime\ollama')) + '\'
    $Samples = @{}
    foreach ($Item in (Get-CimInstance Win32_Process)) {
        if ($Item.ExecutablePath -and $Item.ExecutablePath.StartsWith($Runtime, [StringComparison]::OrdinalIgnoreCase)) {
            $Process = Get-Process -Id $Item.ProcessId -ErrorAction SilentlyContinue
            if ($Process) {
                $Samples[[int]$Item.ProcessId] = @{
                    Name = $Process.ProcessName
                    CPU = [double]$Process.CPU
                    MemoryMB = [math]::Round($Process.WorkingSet64 / 1MB)
                }
            }
        }
    }
    return $Samples
}

try {
    Write-Report ('Host time: ' + (Get-Date).ToString('yyyy-MM-dd HH:mm:ss zzz'))
    Write-Report 'This check observes the current review. It does not restart the portal or submit an AI request.'
    $Config = Get-Content -LiteralPath (Join-Path $AppRoot 'config.local.json') -Raw | ConvertFrom-Json
    Write-Report ('Configured model: ' + $Config.model)
    Write-Report ('Reports folder: ' + $Config.storage_dir)
    try {
        $Response = Invoke-RestMethod -Uri ('http://127.0.0.1:' + $Config.port + '/api/health') -TimeoutSec 5
        Write-Report ('Portal: ' + $Response.status)
    } catch { Write-Report ('Portal health request failed: ' + $_.Exception.Message) }

    $Folders = @()
    try {
        $Folders = @(Get-ChildItem -LiteralPath $Config.storage_dir -Directory |
            Where-Object { $_.Name -match '^[0-9a-f]{32}$' } |
            Sort-Object LastWriteTime -Descending | Select-Object -First 10)
        foreach ($Folder in $Folders) {
            try {
                $Job = Get-Content -LiteralPath (Join-Path $Folder.FullName 'review.json') -Raw | ConvertFrom-Json
                Write-Report ('Review ' + $Job.id + ' | status=' + $Job.status)
                Write-Report ('  ' + $Job.message)
                Write-Report ('  created=' + $Job.created_at + ' | last stage update=' + $Job.updated_at + ' | pages=' + $Job.page_count)
                if ($Job.created_at) {
                    try {
                        if ($Job.created_at -is [DateTime]) { $Created = [DateTimeOffset]::new($Job.created_at) }
                        else { $Created = [DateTimeOffset]::Parse([string]$Job.created_at, [Globalization.CultureInfo]::InvariantCulture) }
                        $Age = [DateTimeOffset]::Now - $Created
                        Write-Report ('  Minutes since upload (host clock): ' + [math]::Round($Age.TotalMinutes, 1))
                    } catch { Write-Report '  Elapsed time could not be calculated; use the recorded timestamp above.' }
                }
            } catch { Write-Report ('Cannot read review ' + $Folder.Name + ': ' + $_.Exception.Message) }
        }
        if ($Folders.Count -eq 0) { Write-Report 'No review folders found.' }
    } catch { Write-Report ('Cannot list the reports folder: ' + $_.Exception.Message) }

    try {
        $Models = Invoke-RestMethod -Uri 'http://127.0.0.1:11435/api/ps' -TimeoutSec 5
        if (@($Models.models).Count -eq 0) { Write-Report 'AI engine responded; no model is currently loaded.' }
        foreach ($Model in $Models.models) {
            Write-Report ('Loaded AI: ' + $Model.name + ' | loaded allocation MB=' + [math]::Round($Model.size / 1MB) +
                ' | GPU allocation MB=' + [math]::Round($Model.size_vram / 1MB))
        }
        Write-Report 'A loaded model alone does not prove that generation is progressing.'
    } catch { Write-Report ('AI engine status request failed: ' + $_.Exception.Message) }

    try {
        $System = Get-CimInstance Win32_OperatingSystem
        Write-Report ('RAM: total MB=' + [math]::Round($System.TotalVisibleMemorySize / 1024) +
            ' | available MB=' + [math]::Round($System.FreePhysicalMemory / 1024))
        $Before = Get-OwnedAISample
        Write-Report 'Sampling AI process CPU activity for 5 seconds...'
        $Watch = [Diagnostics.Stopwatch]::StartNew()
        Start-Sleep -Seconds 5
        $After = Get-OwnedAISample
        $Watch.Stop()
        if ($After.Count -eq 0) { Write-Report 'No AI process in this application runtime was visible to the current account.' }
        foreach ($Key in $After.Keys) {
            $Item = $After[$Key]
            if ($Before.ContainsKey($Key)) {
                $Delta = [math]::Round($Item.CPU - $Before[$Key].CPU, 2)
                Write-Report ('AI process ' + $Key + ' (' + $Item.Name + ') | CPU seconds increased=' + $Delta +
                    ' over ' + [math]::Round($Watch.Elapsed.TotalSeconds, 1) + ' wall seconds | working RAM MB=' + $Item.MemoryMB)
            } else { Write-Report ('AI process ' + $Key + ' (' + $Item.Name + ') started during the sample.') }
        }
        Write-Report 'CPU growth is evidence of process activity; this snapshot cannot prove token progress or predict completion time.'
    } catch { Write-Report ('Process/memory sample unavailable: ' + $_.Exception.Message) }

    # The last few normal progress lines can hide the error from a previous run.
    $EngineLog = Join-Path $LogDir 'ollama.log'
    if (Test-Path -LiteralPath $EngineLog) {
        Write-Report '--- Earlier AI error/cancellation context (may refer to previous reviews) ---'
        try {
            $Matches = @(Get-Content -LiteralPath $EngineLog -Tail 10000 |
                Select-String -Pattern '\berror\b|failed|fatal|panic|out of memory|cancel|timed out|timeout|unexpected EOF|terminated|exited|abort|signal' -Context 3,6 |
                Select-Object -Last 6)
            if ($Matches.Count -eq 0) { Write-Report 'No matching error/cancellation lines in the last 10,000 AI log lines.' }
            foreach ($Match in $Matches) {
                Write-Report 'AI log context:'
                @($Match.Context.PreContext) + @($Match.Line) + @($Match.Context.PostContext) |
                    ForEach-Object { Write-Report $_ }
            }
        } catch { Write-Report ('Could not read earlier AI error context: ' + $_.Exception.Message) }
    }

    foreach ($Name in @('portal.log', 'ollama.log', 'ollama-out.log')) {
        $LogFile = Join-Path $LogDir $Name
        if (Test-Path -LiteralPath $LogFile) {
            Write-Report ('--- Recent ' + $Name + ' ---')
            Get-Content -LiteralPath $LogFile -Tail 30 | ForEach-Object { Write-Report $_ }
        }
    }
    Write-Report ('Saved to: ' + $OutputFile)
} catch {
    Write-Report ('Host check failed: ' + $_.Exception.Message)
    Write-Report ('Partial result: ' + $OutputFile)
    exit 1
}
