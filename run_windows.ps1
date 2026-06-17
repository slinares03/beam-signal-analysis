# Run the Sediment Beam Analysis app (Windows)
# Requires: .\setup_windows.ps1 to have been run first.

$ErrorActionPreference = "Stop"

if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
    Write-Host "ERROR: .venv not found. Run .\setup_windows.ps1 first." -ForegroundColor Red
    exit 1
}

& .\.venv\Scripts\python.exe beam_signal_analysis.py --gui
