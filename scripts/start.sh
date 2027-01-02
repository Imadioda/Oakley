#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/.oakley/runtime/bin:$PATH"
exec .venv/bin/python scripts/launch.py

