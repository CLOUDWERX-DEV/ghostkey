#!/bin/bash
set -euo pipefail
APP_DIR="$(dirname "$0")"
VENV="$APP_DIR/.venv"

# Ensure venv exists and has system site packages (for gi)
if [[ ! -d "$VENV" ]]; then
  python3 -m venv --system-site-packages "$VENV"
fi

"$VENV/bin/python" -m pip -q install --upgrade pip >/dev/null
# Install Python deps (gi comes from system site packages)
"$VENV/bin/pip" -q install -r "$APP_DIR/requirements.txt" >/dev/null || true

# Run using module path for local src
PYTHONPATH="$APP_DIR/src" "$VENV/bin/python" -m ghostkey
