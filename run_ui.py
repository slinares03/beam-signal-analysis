#!/usr/bin/env python
"""Fast launcher for the beam signal analysis UI."""

import os
import subprocess
import sys
from pathlib import Path


def _find_python() -> str:
    """Return the best Python executable available.

    Prefers a Python whose Tk version is >= 8.6 because Tk 8.5 (the macOS
    system Python) does not render the TTK clam theme correctly on Sonoma/
    Ventura with dark mode enabled.  Falls back to sys.executable if no
    better interpreter is found.
    """
    import tkinter as _tk
    if float(_tk.TkVersion) >= 8.6:
        return sys.executable  # current Python is already good

    # Search common locations for a Python 3 with Tk 8.6+
    candidates = [
        "/opt/anaconda3/bin/python3.11",
        "/opt/anaconda3/bin/python3.10",
        "/opt/anaconda3/bin/python3.9",
        "/opt/anaconda3/bin/python3",
        os.path.expanduser("~/anaconda3/bin/python3.11"),
        os.path.expanduser("~/anaconda3/bin/python3.10"),
        os.path.expanduser("~/anaconda3/bin/python3"),
        os.path.expanduser("~/opt/anaconda3/bin/python3.11"),
        os.path.expanduser("~/opt/anaconda3/bin/python3"),
        "/opt/homebrew/bin/python3.11",
        "/opt/homebrew/bin/python3.10",
        "/opt/homebrew/bin/python3",
        "/usr/local/bin/python3.11",
        "/usr/local/bin/python3.10",
        "/usr/local/bin/python3",
    ]

    for candidate in candidates:
        if not os.path.isfile(candidate):
            continue
        try:
            result = subprocess.run(
                [candidate, "-c",
                 "import tkinter; print(tkinter.TkVersion)"],
                capture_output=True, text=True, timeout=5,
            )
            if result.returncode == 0:
                version = float(result.stdout.strip())
                if version >= 8.6:
                    print(f"  Using {candidate}  (Tk {version})")
                    return candidate
        except Exception:
            continue

    print("  Warning: could not find Python with Tk >= 8.6; using current interpreter.")
    return sys.executable


def main() -> None:
    print(f"Launcher Python: {sys.executable}")

    python_exe = _find_python()
    print(f"GUI Python:      {python_exe}")

    script = Path(__file__).with_name("beam_signal_analysis.py")
    cmd = [python_exe, str(script), "--gui"]
    print("Launching beam signal analysis UI...")
    print("Command:", " ".join(cmd))
    raise SystemExit(subprocess.call(cmd))


if __name__ == "__main__":
    main()
