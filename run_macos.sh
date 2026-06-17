#!/usr/bin/env bash
# Run the Sediment Beam Analysis app (macOS / Linux)
# Requires: ./setup_macos.sh to have been run first.

set -e

if [ ! -f ".venv/bin/python" ]; then
    echo "ERROR: .venv not found. Run ./setup_macos.sh first."
    exit 1
fi

./.venv/bin/python beam_signal_analysis.py --gui
