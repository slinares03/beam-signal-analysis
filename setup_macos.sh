#!/usr/bin/env bash
# Setup script for macOS / Linux
# Creates a .venv virtual environment and installs dependencies.
# Usage:
#   chmod +x setup_macos.sh
#   ./setup_macos.sh

set -e

PYTHON=python3

echo "=== Sediment Beam Analysis — macOS/Linux Setup ==="
echo

# Check Python
if ! command -v "$PYTHON" &>/dev/null; then
    echo "ERROR: python3 not found."
    echo "  Install Python 3.10–3.12 from https://www.python.org/downloads/"
    exit 1
fi

PY_VERSION=$("$PYTHON" -c "import sys; print(sys.version_info[:2])")
echo "Python found: $("$PYTHON" --version)"

# Create virtual environment
if [ -d ".venv" ]; then
    echo ".venv already exists — skipping creation."
else
    echo "Creating virtual environment..."
    "$PYTHON" -m venv .venv
    echo "  .venv created."
fi

echo "Upgrading pip..."
./.venv/bin/python -m pip install --upgrade pip --quiet

echo "Installing dependencies from requirements.txt..."
./.venv/bin/python -m pip install -r requirements.txt

echo
echo "=== Setup complete! ==="
echo "Run the app with:"
echo "  ./run_macos.sh"
echo "Or activate the environment manually:"
echo "  source .venv/bin/activate"
echo "  python beam_signal_analysis.py --gui"
