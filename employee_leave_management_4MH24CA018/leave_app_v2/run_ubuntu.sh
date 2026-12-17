#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 is not installed."
  exit 1
fi

PORT="${PORT:-8080}"
echo "Starting Cloud-Based Employee Leave Management on http://localhost:${PORT} ..."
python3 app.py
