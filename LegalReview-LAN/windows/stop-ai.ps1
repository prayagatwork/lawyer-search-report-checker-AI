. "$PSScriptRoot\common.ps1"
try {
    Write-Host 'Close the portal window first. This stops only the AI instance started by this package.'
    $PidFile = Join-Path $AppRoot 'runtime\ollama.pid'
    if (Test-Path -LiteralPath $PidFile) {
        $ServicePid = 0
        if ([int]::TryParse((Get-Content -LiteralPath $PidFile -Raw).Trim(), [ref]$ServicePid)) {
            $Process = Get-Process -Id $ServicePid -ErrorAction SilentlyContinue
            if ($Process -and $Process.Path -eq $OllamaExe) {
                Stop-Process -Id $ServicePid
                Write-Host 'Local AI stopped.'
            } else { Write-Host 'The package AI process is not running.' }
        }
    } else { Write-Host 'No package AI process is recorded.' }
} catch { Write-Host $_.Exception.Message -ForegroundColor Red; exit 1 }
