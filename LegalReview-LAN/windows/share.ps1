. "$PSScriptRoot\common.ps1"
try {
    $Identity = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
    if (-not $Identity.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        $Elevated = Start-Process powershell.exe -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`"" -Wait -PassThru
        exit $Elevated.ExitCode
    }
    $Config = Get-Content -LiteralPath (Join-Path $AppRoot 'config.local.json') -Raw | ConvertFrom-Json
    $Folder = $Config.storage_dir
    if ($Folder.StartsWith('\\')) { Write-Host 'The report folder is already a network path. Configure its permissions on that file server.'; Read-Host 'Press Enter'; exit 0 }
    Write-Host "This creates a read-only Windows share for: $Folder"
    Write-Host 'Authenticated Windows users can read originals and reports. Uploads still go through the portal.'
    $Group = Read-Host 'Windows user/group to grant read access (e.g. PCNAME\Staff, or Enter for Authenticated Users)'
    if ([string]::IsNullOrWhiteSpace($Group)) {
        $Group = ([Security.Principal.SecurityIdentifier]'S-1-5-11').Translate([Security.Principal.NTAccount]).Value
    }
    $Existing = Get-SmbShare -Name 'LegalReviewReports' -ErrorAction SilentlyContinue
    if ($Existing -and $Existing.Path -ne $Folder) { throw 'A different LegalReviewReports share already exists. No changes made.' }
    if (-not $Existing) { New-SmbShare -Name 'LegalReviewReports' -Path $Folder -ReadAccess $Group | Out-Null }
    else { Grant-SmbShareAccess -Name 'LegalReviewReports' -AccountName $Group -AccessRight Read -Force | Out-Null }
    $Acl = Get-Acl -LiteralPath $Folder
    $AccessRule = New-Object Security.AccessControl.FileSystemAccessRule($Group,'ReadAndExecute','ContainerInherit,ObjectInherit','None','Allow')
    $Acl.AddAccessRule($AccessRule)
    Set-Acl -LiteralPath $Folder -AclObject $Acl
    if (-not (Get-NetFirewallRule -Name 'LegalReviewLAN-SMB' -ErrorAction SilentlyContinue)) {
        New-NetFirewallRule -Name 'LegalReviewLAN-SMB' -DisplayName 'Legal Review report folder - SMB' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 445 -RemoteAddress LocalSubnet -Profile Private,Domain | Out-Null
    }
    Write-Host "Staff folder: \\$env:COMPUTERNAME\LegalReviewReports" -ForegroundColor Green
    Write-Host 'Windows may ask staff for an authorized Windows username/password. Guest access is not enabled.'
    Read-Host 'Press Enter to close'
} catch { Write-Host $_.Exception.Message -ForegroundColor Red; Read-Host 'Press Enter to close'; exit 1 }
