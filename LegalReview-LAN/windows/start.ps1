. "$PSScriptRoot\common.ps1"
try {
    if (-not (Test-Path -LiteralPath $PythonExe) -or -not (Test-Path -LiteralPath (Join-Path $AppRoot 'config.local.json'))) { throw 'Run SETUP_WINDOWS.cmd first.' }
    $Config = Get-Content -LiteralPath (Join-Path $AppRoot 'config.local.json') -Raw | ConvertFrom-Json
    try {
        $Health = Invoke-RestMethod -Uri "http://127.0.0.1:$($Config.port)/api/health" -TimeoutSec 2
    } catch { $Health = $null }
    if ($Health -and $Health.service -eq 'legal-review-lan') {
        Write-Host 'The portal is already running.'
        Start-Process "http://localhost:$($Config.port)"
        exit 0
    }
    Ensure-AI
    Write-Host "`nOFFICE BROWSER ADDRESSES:" -ForegroundColor Cyan
    Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notmatch '^(127\.|169\.254\.)' } | ForEach-Object { Write-Host "http://$($_.IPAddress):$($Config.port)" }
    Write-Host "Reports: $($Config.storage_dir)"
    Write-Host 'Keep this window open and keep the PC awake. Press Ctrl+C to stop the portal.'
    # Browser opens after a short delay while the foreground server starts.
    $OpenJob = Start-Job -ScriptBlock { param($Port) Start-Sleep -Seconds 3; Start-Process "http://localhost:$Port" } -ArgumentList $Config.port
    & $PythonExe (Join-Path $AppRoot 'run_portal.py')
    if ($LASTEXITCODE -ne 0) { throw 'Portal stopped with an error. Check logs\portal.log.' }
} catch {
    Write-Host "START FAILED: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
