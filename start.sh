#!/usr/bin/env bash
# Sediment Beam Analysis — one-shot setup and launch for macOS / Linux.
#
# Usage (no prior setup needed):
#   bash start.sh
#
# On subsequent runs the venv is reused and the app launches immediately.

cd "$(dirname "${BASH_SOURCE[0]}")"

VENV_PY=".venv/bin/python"

# ── Fast path: valid venv + all deps already present ────────────────────────
if [ -f "$VENV_PY" ] \
   && "$VENV_PY" -c "import tkinter; exit(0 if float(tkinter.TkVersion)>=8.6 else 1)" 2>/dev/null \
   && "$VENV_PY" -c "import cv2, numpy, PIL, matplotlib" 2>/dev/null; then
    exec "$VENV_PY" beam_signal_analysis.py --gui
fi

echo "=== Sediment Beam Analysis — First-time Setup ==="
echo

# ── Find Python 3.10+ with Tk 8.6+ ──────────────────────────────────────────
_ok_python() {
    "$1" -c "
import sys, tkinter
if sys.version_info < (3, 10): exit(1)
exit(0 if float(tkinter.TkVersion) >= 8.6 else 1)
" 2>/dev/null
}

BEST_PY=""
for PY in \
    python3.13 python3.12 python3.11 python3.10 \
    /opt/anaconda3/bin/python3.13 /opt/anaconda3/bin/python3.12 \
    /opt/anaconda3/bin/python3.11 /opt/anaconda3/bin/python3.10 \
    "$HOME/anaconda3/bin/python3.13" "$HOME/anaconda3/bin/python3.12" \
    "$HOME/anaconda3/bin/python3.11" "$HOME/anaconda3/bin/python3.10" \
    "$HOME/opt/anaconda3/bin/python3.12" "$HOME/opt/anaconda3/bin/python3.11" \
    /opt/homebrew/bin/python3.13 /opt/homebrew/bin/python3.12 \
    /opt/homebrew/bin/python3.11 /opt/homebrew/bin/python3.10 \
    /usr/local/bin/python3.12 /usr/local/bin/python3.11 /usr/local/bin/python3.10 \
    python3
do
    if [[ "$PY" == /* ]]; then
        [ -x "$PY" ] || continue
        EXE="$PY"
    else
        EXE=$(command -v "$PY" 2>/dev/null) || continue
    fi
    if _ok_python "$EXE"; then
        BEST_PY="$EXE"
        break
    fi
done

if [ -z "$BEST_PY" ]; then
    echo "ERROR: No compatible Python found (need Python 3.10+ with Tk 8.6+)."
    echo
    echo "  Install options:"
    echo "    Homebrew:   brew install python@3.11"
    echo "    python.org: https://www.python.org/downloads/"
    exit 1
fi

PY_VER=$("$BEST_PY" -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
TK_VER=$("$BEST_PY" -c "import tkinter; print(tkinter.TkVersion)")
echo "  Python $PY_VER  (Tk $TK_VER)  →  $BEST_PY"

# ── Create virtual environment ───────────────────────────────────────────────
[ -d ".venv" ] && rm -rf ".venv"
"$BEST_PY" -m venv .venv
echo "  Virtual environment created."

# ── Install dependencies (once) ──────────────────────────────────────────────
echo "  Installing dependencies — this takes about a minute on first run..."
"$VENV_PY" -m pip install --quiet --upgrade pip
"$VENV_PY" -m pip install --quiet -r requirements.txt
echo "  Done."
echo

echo "=== Launching app ==="
exec "$VENV_PY" beam_signal_analysis.py --gui
