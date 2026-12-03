. "$PSScriptRoot\common.ps1"
try {
    $Identity = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
    if (-not $Identity.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        $Elevated = Start-Process powershell.exe -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`"" -Wait -PassThru
        exit $Elevated.ExitCode
    }
    $Config = Get-Content -LiteralPath (Join-Path $AppRoot 'config.local.json') -Raw | ConvertFrom-Json
    $RuleName = 'LegalReviewLAN-8765'
    if (Get-NetFirewallRule -Name $RuleName -ErrorAction SilentlyContinue) {
        Set-NetFirewallRule -Name $RuleName -Enabled True -Profile Private,Domain -RemoteAddress LocalSubnet
    } else {
        New-NetFirewallRule -Name $RuleName -DisplayName 'Legal Review LAN - office browsers' -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Config.port -RemoteAddress LocalSubnet -Profile Private,Domain | Out-Null
    }
    Write-Host 'LAN browser access enabled on Private/Domain networks for the local subnet.' -ForegroundColor Green
    Write-Host 'The local AI port is not exposed. Keep your office network marked Private.'
    Read-Host 'Press Enter to close'
} catch { Write-Host $_.Exception.Message -ForegroundColor Red; Read-Host 'Press Enter to close'; exit 1 }
