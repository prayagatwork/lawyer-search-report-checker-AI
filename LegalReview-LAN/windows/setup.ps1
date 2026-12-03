. "$PSScriptRoot\common.ps1"
try {
    Check-Windows
    Write-Host "`nLEGAL REVIEW LAN - FIRST SETUP`n" -ForegroundColor Cyan
    Write-Host 'Copy/extract this entire folder onto the host PC before setup. Keep 20 GB free.'
    Write-Host 'Internet is used now to download the local AI engine and model (about 5 GB).'
    Write-Host 'Daily document review runs locally. No API key or paid account is required.'
    $MemoryGB = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1)
    Write-Host "Detected RAM: $MemoryGB GB. Configured for one review at a time."
    if ($MemoryGB -lt 7) { throw 'At least 8 GB installed RAM is recommended for this package.' }
    $Manifest = Get-Content -LiteralPath (Join-Path $AppRoot 'vendor\manifest.json') -Raw | ConvertFrom-Json
    Write-Host 'Checking bundled files...'
    foreach ($Item in $Manifest.files) {
        $File = Join-Path $AppRoot $Item.path
        if (-not (Test-Path -LiteralPath $File) -or (Get-FileHash -LiteralPath $File -Algorithm SHA256).Hash -ne $Item.sha256) {
            throw "A bundled file is missing or damaged: $($Item.path). Extract the ZIP again."
        }
    }
    $PythonDir = Join-Path $AppRoot 'runtime\python'
    New-Item -ItemType Directory -Force -Path $PythonDir | Out-Null
    Expand-Archive -LiteralPath (Join-Path $AppRoot 'vendor\downloads\python-3.14.7-embed-amd64.zip') -DestinationPath $PythonDir -Force
    # Private embedded Python; no global Python install or PATH change.
    Set-Content -LiteralPath (Join-Path $PythonDir 'python314._pth') -Encoding ASCII -Value @('python314.zip','.','Lib\site-packages','..\..','import site')
    & $PythonExe (Join-Path $AppRoot 'tools\install_wheels.py')
    if ($LASTEXITCODE -ne 0) { throw 'Bundled package installation failed.' }
    & $PythonExe (Join-Path $AppRoot 'tools\diagnose.py') --packages-only
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'A Microsoft Visual C++ runtime may be missing. Opening the official installer.'
        $Redistributable = Join-Path $AppRoot 'vendor\downloads\vc_redist.x64.exe'
        Invoke-WebRequest -UseBasicParsing 'https://aka.ms/vs/17/release/vc_redist.x64.exe' -OutFile $Redistributable
        $Signature = Get-AuthenticodeSignature -LiteralPath $Redistributable
        if ($Signature.Status -ne 'Valid' -or $Signature.SignerCertificate.Subject -notmatch 'Microsoft Corporation') { throw 'Microsoft runtime signature verification failed.' }
        $Install = Start-Process -FilePath $Redistributable -ArgumentList '/install','/passive','/norestart' -Wait -PassThru
        if ($Install.ExitCode -notin @(0,3010,1638)) { throw "Microsoft runtime setup failed: $($Install.ExitCode)" }
        & $PythonExe (Join-Path $AppRoot 'tools\diagnose.py') --packages-only
        if ($LASTEXITCODE -ne 0) { throw 'Package/OCR self-check failed. See the error above; restart Windows if requested.' }
    }
    & $PythonExe (Join-Path $AppRoot 'tools\configure.py')
    if ($LASTEXITCODE -ne 0) { throw 'Configuration failed.' }
    $OllamaZip = Join-Path $AppRoot 'vendor\downloads\ollama-windows-amd64.zip'
    if (-not (Test-Path -LiteralPath $OllamaExe)) {
        Get-VerifiedDownload 'https://github.com/ollama/ollama/releases/download/v0.34.2/ollama-windows-amd64.zip' $OllamaZip '8f3fd071a2a2f9497b562f43502c77c2b701a99d1ee5dfda28da8c786373063b'
        Write-Host 'Extracting local AI runtime. This may take several minutes...'
        Expand-Archive -LiteralPath $OllamaZip -DestinationPath (Join-Path $AppRoot 'runtime\ollama') -Force
    }
    Ensure-AI
    $Config = Get-Content -LiteralPath (Join-Path $AppRoot 'config.local.json') -Raw | ConvertFrom-Json
    if ($Config.model -notin @('qwen3.5:4b','qwen3.5:2b','qwen3.5:9b','qwen3:4b','qwen3:4b-instruct-2507-q4_K_M')) { throw 'Select a supported local model in config.local.json.' }
    Write-Host "Downloading $($Config.model). Keep the internet connected until it finishes."
    & $OllamaExe pull $Config.model
    if ($LASTEXITCODE -ne 0) { throw 'Model download failed. Run setup again to resume.' }
    & $PythonExe (Join-Path $AppRoot 'tools\diagnose.py') --inference
    if ($LASTEXITCODE -ne 0) { throw 'Final readiness check failed.' }
    $Shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Legal Review LAN.lnk'))
    $Shortcut.TargetPath = Join-Path $AppRoot 'START_PORTAL.cmd'
    $Shortcut.WorkingDirectory = $AppRoot
    $Shortcut.Description = 'Start the office legal report review portal'
    $Shortcut.Save()
    Write-Host "`nSETUP COMPLETE" -ForegroundColor Green
    Write-Host '1. Run ENABLE_LAN_ACCESS.cmd once for office browser access (Windows asks for admin approval).'
    Write-Host '2. Run START_PORTAL.cmd, or the desktop shortcut. Keep that window open.'
    Write-Host '3. Staff use the LAN address shown in the start window.'
    Write-Host 'For direct file access, use your existing shared folder or SHARE_REPORT_FOLDER.cmd.'
} catch {
    Write-Host "`nSETUP STOPPED: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
