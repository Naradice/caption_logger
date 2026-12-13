# GUI 版の exe を dist\caption-logger.exe にビルドする(PyInstaller, onefile)。
# 使い方: powershell -File scripts\build_exe.ps1
# 事前に: .\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-build.txt
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --windowed `
    --name caption-logger --paths src `
    --collect-submodules pywinauto --collect-submodules comtypes `
    --distpath dist --workpath build --specpath build `
    scripts\run_gui.py

$exe = "dist\caption-logger.exe"
$hash = (Get-FileHash $exe -Algorithm SHA256).Hash.ToLower()
Set-Content -Path "dist\caption-logger.exe.sha256" -Value "$hash  caption-logger.exe" -Encoding ascii
Write-Host "built: $exe"
Write-Host "sha256: $hash"
