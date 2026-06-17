# Setup script for Windows (PowerShell)
# Creates a .venv virtual environment and installs dependencies.
#
# Usage (run in PowerShell from the project folder):
#   .\setup_windows.ps1
#
# If scripts are blocked, first run:
#   Set-ExecutionPolicy -Scope CurrentUser RemoteSigned

$ErrorActionPreference = "Stop"

Write-Host "=== Sediment Beam Analysis — Windows Setup ===" -ForegroundColor Cyan
Write-Host ""

# Check Python
$pythonCmd = $null
foreach ($cmd in @("py", "python")) {
    if (Get-Command $cmd -ErrorAction SilentlyContinue) {
        $pythonCmd = $cmd
        break
    }
}

if (-not $pythonCmd) {
    Write-Host "ERROR: Python not found." -ForegroundColor Red
    Write-Host "  Install Python 3.10-3.12 from https://www.python.org/downloads/"
    Write-Host "  During install, check 'Add Python to PATH'."
    exit 1
}

$pyVersion = & $pythonCmd --version
Write-Host "Python found: $pyVersion"

# Create virtual environment
if (Test-Path ".venv") {
    Write-Host ".venv already exists — skipping creation."
} else {
    Write-Host "Creating virtual environment..."
    & $pythonCmd -m venv .venv
    Write-Host "  .venv created."
}

Write-Host "Upgrading pip..."
& .\.venv\Scripts\python.exe -m pip install --upgrade pip --quiet

Write-Host "Installing dependencies from requirements.txt..."
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt

Write-Host ""
Write-Host "=== Setup complete! ===" -ForegroundColor Green
Write-Host "Run the app with:"
Write-Host "  .\run_windows.ps1"
Write-Host "Or activate the environment manually:"
Write-Host "  .\.venv\Scripts\Activate.ps1"
Write-Host "  python beam_signal_analysis.py --gui"
