#!/bin/bash
# Sediment Beam Analysis — macOS launcher (double-click to run)

# Remove the macOS quarantine flag from the whole project folder so that
# subsequent double-clicks work without a security warning.
xattr -rd com.apple.quarantine "$(dirname "$0")" 2>/dev/null || true

cd "$(dirname "$0")"
python3 start.py
