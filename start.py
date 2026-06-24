#!/usr/bin/env python3
"""
Sediment Beam Analysis — universal launcher.

macOS / Linux:   python3 start.py
Windows:         python start.py

No prior setup needed. On the first run this script creates a virtual
environment, installs all dependencies, then launches the app. Every
subsequent run skips setup and launches immediately.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent


def _venv_python():
    if sys.platform == "win32":
        return ROOT / ".venv" / "Scripts" / "python.exe"
    return ROOT / ".venv" / "bin" / "python"


def _run(exe, code):
    """Run a short Python snippet and return True if it exits 0."""
    try:
        return subprocess.run(
            [str(exe), "-c", code],
            capture_output=True, timeout=8,
        ).returncode == 0
    except Exception:
        return False


def _venv_ready(py):
    """True if py is Python 3.10+ with Tk 8.6+ and all required packages."""
    return (
        py.exists()
        and _run(py, "import sys,tkinter\nassert sys.version_info>=(3,10)\nassert float(tkinter.TkVersion)>=8.6")
        and _run(py, "import cv2, numpy, PIL, matplotlib")
    )


def _find_compatible_python():
    """Return the path to a Python 3.10+ interpreter with Tk 8.6+, or None."""
    home = Path.home()

    # On Windows just need PATH; on macOS system python3 may have Tk 8.5
    if sys.platform == "win32":
        names = ["py", "python", "python3",
                 "python3.13", "python3.12", "python3.11", "python3.10"]
        absolutes = []
    else:
        names = ["python3.13", "python3.12", "python3.11", "python3.10", "python3"]
        absolutes = [
            Path("/opt/anaconda3/bin/python3.13"),
            Path("/opt/anaconda3/bin/python3.12"),
            Path("/opt/anaconda3/bin/python3.11"),
            Path("/opt/anaconda3/bin/python3.10"),
            home / "anaconda3/bin/python3.12",
            home / "anaconda3/bin/python3.11",
            home / "opt/anaconda3/bin/python3.12",
            home / "opt/anaconda3/bin/python3.11",
            Path("/opt/homebrew/bin/python3.12"),
            Path("/opt/homebrew/bin/python3.11"),
            Path("/opt/homebrew/bin/python3.10"),
            Path("/usr/local/bin/python3.11"),
            Path("/usr/local/bin/python3.10"),
        ]

    check = (
        "import sys, tkinter\n"
        "assert sys.version_info >= (3, 10)\n"
        "assert float(tkinter.TkVersion) >= 8.6\n"
    )

    # Search PATH names first
    which_cmd = "where" if sys.platform == "win32" else "which"
    for name in names:
        try:
            exe = Path(subprocess.check_output(
                [which_cmd, name], stderr=subprocess.DEVNULL, text=True
            ).splitlines()[0].strip())
            if exe.exists() and _run(exe, check):
                return exe
        except Exception:
            continue

    # Then absolute paths (macOS Anaconda / Homebrew)
    for exe in absolutes:
        if exe.exists() and _run(exe, check):
            return exe

    return None


def main():
    venv_py = _venv_python()

    # ── Fast path ────────────────────────────────────────────────────────────
    if _venv_ready(venv_py):
        if sys.platform == "win32":
            sys.exit(subprocess.call(
                [str(venv_py), str(ROOT / "beam_signal_analysis.py"), "--gui"]
            ))
        else:
            os.execv(str(venv_py),
                     [str(venv_py), str(ROOT / "beam_signal_analysis.py"), "--gui"])

    # ── First-time setup ─────────────────────────────────────────────────────
    print("=== Sediment Beam Analysis — Setting up (first run only) ===\n")

    best_py = _find_compatible_python()
    if best_py is None:
        print("ERROR: No compatible Python found (Python 3.10+ with Tk 8.6+ required).\n")
        if sys.platform == "win32":
            print("  Install Python from: https://www.python.org/downloads/")
            print("  During install, check 'Add Python to PATH'.")
        else:
            print("  Option 1 — Homebrew:   brew install python@3.11")
            print("  Option 2 — python.org: https://www.python.org/downloads/")
        sys.exit(1)

    ver = subprocess.run(
        [str(best_py), "--version"], capture_output=True, text=True
    ).stdout.strip()
    print(f"  Using: {ver} ({best_py})")

    # Recreate venv with the right interpreter
    venv_dir = ROOT / ".venv"
    if venv_dir.exists():
        shutil.rmtree(venv_dir)
    subprocess.check_call([str(best_py), "-m", "venv", str(venv_dir)])
    print("  Virtual environment created.")

    # Install packages
    req = ROOT / "requirements.txt"
    print("  Installing dependencies — takes ~1 min on first run...")
    subprocess.check_call(
        [str(venv_py), "-m", "pip", "install", "--quiet", "--upgrade", "pip"]
    )
    subprocess.check_call(
        [str(venv_py), "-m", "pip", "install", "--quiet", "-r", str(req)]
    )
    print("  Done.\n")
    print("=== Launching app ===\n")

    if sys.platform == "win32":
        sys.exit(subprocess.call(
            [str(venv_py), str(ROOT / "beam_signal_analysis.py"), "--gui"]
        ))
    else:
        os.execv(str(venv_py),
                 [str(venv_py), str(ROOT / "beam_signal_analysis.py"), "--gui"])


if __name__ == "__main__":
    main()
