#!/usr/bin/env bash
# Satellite Image Change Detection System - one-click setup + run (Linux/macOS)
set -euo pipefail
cd "$(dirname "$0")"

echo "============================================"
echo " Satellite Image Change Detection System"
echo "============================================"

PY="$(command -v python3 || command -v python || true)"
if [ -z "$PY" ]; then
    echo "[ERROR] Python was not found. Install Python 3.10 or newer"
    echo "from https://www.python.org/downloads/ and run this again."
    exit 1
fi
if ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
    echo "[ERROR] Python 3.10 or newer is required. Found: $("$PY" --version)"
    exit 1
fi
echo "Using $("$PY" --version)"

if [ ! -x ".venv/bin/python" ]; then
    echo "Creating virtual environment in .venv ..."
    "$PY" -m venv .venv
fi

echo "Installing / updating dependencies (first run can take a few minutes)..."
.venv/bin/python -m pip install --upgrade pip
if ! .venv/bin/python -m pip install -r requirements.txt; then
    echo
    echo "[ERROR] Dependency installation failed."
    echo "If rasterio failed to install, use conda instead:"
    echo "  conda create -n scd python=3.12"
    echo "  conda activate scd"
    echo "  conda install -c conda-forge rasterio"
    echo "  pip install -r requirements.txt"
    echo "  streamlit run app.py"
    echo "See INSTALL.md for details."
    exit 1
fi

echo
echo "Starting the app - open http://localhost:8501 in your browser."
echo "Press Ctrl+C in this terminal to stop."
echo
exec .venv/bin/python -m streamlit run app.py
