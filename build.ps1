$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    python -m venv .venv
}

& ".venv\Scripts\python.exe" -m pip install -r requirements-dev.txt
& ".venv\Scripts\python.exe" scripts\generate_icon.py
& ".venv\Scripts\python.exe" -m pytest
& ".venv\Scripts\pyinstaller.exe" --clean --noconfirm SpotLyrics.spec

Write-Host "Build complete: $root\dist\SpotLyrics.exe"

