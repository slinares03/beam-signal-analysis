@echo off
:: Sediment Beam Analysis — one-shot setup and launch for Windows.
::
:: Usage: double-click this file, or run in Command Prompt:
::   start.bat
::
:: On subsequent runs the venv is reused and the app launches immediately.

setlocal EnableExtensions
cd /d "%~dp0"

set "VENV_PY=.venv\Scripts\python.exe"

:: ── Fast path: valid venv + all deps already present ────────────────────────
if exist "%VENV_PY%" (
    "%VENV_PY%" -c "import cv2, numpy, PIL, matplotlib" >nul 2>&1
    if not errorlevel 1 goto :launch
)

echo === Sediment Beam Analysis - First-time Setup ===
echo.

:: ── Find Python ──────────────────────────────────────────────────────────────
set "PYTHON_EXE="

where py >nul 2>&1
if not errorlevel 1 set "PYTHON_EXE=py"

if not defined PYTHON_EXE (
    where python >nul 2>&1
    if not errorlevel 1 set "PYTHON_EXE=python"
)

if not defined PYTHON_EXE (
    where python3 >nul 2>&1
    if not errorlevel 1 set "PYTHON_EXE=python3"
)

if not defined PYTHON_EXE (
    echo ERROR: Python not found.
    echo.
    echo   1. Download Python 3.11 from: https://www.python.org/downloads/
    echo   2. Run the installer and check "Add Python to PATH".
    echo   3. Restart this file.
    echo.
    pause
    exit /b 1
)

:: Check Python version is 3.10+
"%PYTHON_EXE%" -c "import sys; exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python 3.10 or newer is required.
    echo.
    echo   Download the latest Python from: https://www.python.org/downloads/
    echo.
    pause
    exit /b 1
)

for /f "tokens=*" %%V in ('"%PYTHON_EXE%" --version 2^>^&1') do echo   Found: %%V

:: ── Create virtual environment ────────────────────────────────────────────────
if exist ".venv" rmdir /s /q ".venv"
"%PYTHON_EXE%" -m venv .venv
if errorlevel 1 (
    echo ERROR: Could not create virtual environment.
    pause
    exit /b 1
)
echo   Virtual environment created.

:: ── Install dependencies (once) ───────────────────────────────────────────────
echo   Installing dependencies - this takes about a minute on first run...
"%VENV_PY%" -m pip install --quiet --upgrade pip
"%VENV_PY%" -m pip install --quiet -r requirements.txt
if errorlevel 1 (
    echo.
    echo ERROR: Failed to install dependencies.
    echo   Check your internet connection and try again.
    echo.
    pause
    exit /b 1
)
echo   Done.
echo.
echo === Launching app ===
echo.

:launch
"%VENV_PY%" beam_signal_analysis.py --gui
if errorlevel 1 (
    echo.
    echo The app exited with an error. Press any key to close this window.
    pause >nul
)
