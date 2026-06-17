#!/usr/bin/env python3
"""
check_setup.py — Sediment Beam Analysis environment checker.

Run with:  python check_setup.py
"""

import sys
import importlib
import tempfile
import os
from pathlib import Path

PASS = "  [PASS]"
FAIL = "  [FAIL]"
WARN = "  [WARN]"


def check(label, fn):
    try:
        result = fn()
        print(f"{PASS} {label}" + (f"  ({result})" if result else ""))
        return True
    except Exception as exc:
        print(f"{FAIL} {label}  — {exc}")
        return False


def _venv_pip_cmd() -> str:
    import platform
    if platform.system() == "Windows":
        return r".\.venv\Scripts\python.exe -m pip install -r requirements.txt"
    return "./.venv/bin/python -m pip install -r requirements.txt"


def try_import(pkg, display=None):
    display = display or pkg
    try:
        mod = importlib.import_module(pkg)
        ver = getattr(mod, "__version__", None)
        print(f"{PASS} import {display}" + (f"  ({ver})" if ver else ""))
        return True
    except ImportError as exc:
        print(f"{FAIL} import {display}  — {exc}")
        print(f"       Fix: {_venv_pip_cmd()}")
        return False


def main():
    all_ok = True

    print("=" * 52)
    print(" Sediment Beam Analysis — Setup Checker")
    print("=" * 52)

    # ── Python interpreter ───────────────────────────────
    print("\n[Python interpreter]")
    print(f"       Executable: {sys.executable}")

    # ── Python version ────────────────────────────────────
    print("\n[Python version]")
    major, minor = sys.version_info[:2]
    ver_str = f"{major}.{minor}.{sys.version_info[2]}"
    if (major, minor) >= (3, 10):
        print(f"{PASS} Python {ver_str}")
    elif (major, minor) >= (3, 8):
        print(f"{WARN} Python {ver_str}  (3.10–3.12 recommended)")
    else:
        print(f"{FAIL} Python {ver_str}  (3.10 or newer required)")
        all_ok = False

    # ── Third-party packages ──────────────────────────────
    print("\n[Packages]")
    for pkg, display in [
        ("cv2",         "cv2 (opencv-python)"),
        ("numpy",       "numpy"),
        ("PIL",         "PIL (Pillow)"),
        ("matplotlib",  "matplotlib"),
    ]:
        if not try_import(pkg, display):
            all_ok = False

    # ── tkinter (stdlib — bundled with standard installers) ──
    print("\n[Tkinter]")
    try:
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        root.destroy()
        print(f"{PASS} tkinter available")
    except Exception as exc:
        print(f"{FAIL} tkinter not available  — {exc}")
        print("       Fix: install Python from https://www.python.org/downloads/")
        print("            (official installer includes Tk/Tcl on Windows & macOS)")
        all_ok = False

    # ── Project files ─────────────────────────────────────
    print("\n[Project files]")
    here = Path(__file__).parent
    for fname in ["beam_signal_analysis.py", "run_ui.py", "requirements.txt"]:
        path = here / fname
        if path.exists():
            print(f"{PASS} {fname} found")
        else:
            print(f"{FAIL} {fname} missing")
            all_ok = False

    # Sample test video (optional — not shipped in all distributions)
    sample = here / "sample_test.mp4"
    if sample.exists():
        print(f"{PASS} sample_test.mp4 found  ({sample.stat().st_size // 1024} KB)")
    else:
        print(f"{WARN} sample_test.mp4 not found  (use 'Use Demo Video' in the app instead)")

    # ── Temp file write ───────────────────────────────────
    print("\n[Write access]")
    try:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=True) as f:
            f.write(b"\x89PNG\r\n\x1a\n")  # minimal PNG header
        print(f"{PASS} temp directory writable")
    except Exception as exc:
        print(f"{FAIL} cannot write temp file  — {exc}")
        all_ok = False

    # Check that project folder is writable (needed for beam_signal_trace.png)
    try:
        probe = here / "_write_probe.tmp"
        probe.write_text("ok")
        probe.unlink()
        print(f"{PASS} project folder writable")
    except Exception as exc:
        print(f"{WARN} project folder not writable  — {exc}")
        print("       Export and signal plot may fail.")

    # ── OpenCV video read smoke-test ──────────────────────
    print("\n[OpenCV video]")
    try:
        import cv2
        cap = cv2.VideoCapture(0 + cv2.CAP_ANY)  # open device 0 briefly
        cap.release()
        print(f"{PASS} cv2.VideoCapture initialised (device test)")
    except Exception as exc:
        print(f"{WARN} cv2.VideoCapture device test skipped  — {exc}")

    # ── Summary ───────────────────────────────────────────
    print("\n" + "=" * 52)
    if all_ok:
        print(" All checks passed. Ready to run the app.")
        print(" Launch:  python beam_signal_analysis.py --gui")
    else:
        print(" Some checks FAILED. Fix the issues above, then re-run.")
        print(f" Install dependencies:  {_venv_pip_cmd()}")
    print("=" * 52)
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
