#!/usr/bin/env bash
# Everything that proves Geo works, in one go:
#   1. backend unit tests (no network)
#   2. smoke test of every live service with your .env keys
#   3. browser tests: real Chrome against a real server (onboarding, search, preview, navigation,
#      reload mid-trip, offline, demo conversation, a spoken request through the real mic path)
# Usage: scripts/check.sh            (all)      scripts/check.sh --fast   (unit tests only)
set -euo pipefail
cd "$(dirname "$0")/.."
PY=backend/.venv/bin/python
[ -x "$PY" ] || { echo "run ./run.sh once first to create backend/.venv"; exit 1; }
echo "== unit tests"; (cd backend && .venv/bin/python -m pytest -q)
[ "${1:-}" = "--fast" ] && exit 0
echo "== live services"; $PY scripts/smoke.py
if ! $PY -c "import playwright" 2>/dev/null; then
  if command -v uv >/dev/null; then uv pip install -q -p backend/.venv playwright pytest
  else backend/.venv/bin/pip install -q playwright pytest; fi
  $PY -m playwright install chromium >/dev/null 2>&1 || true   # only used if Google Chrome isn't installed
fi
echo "== browser tests (screenshots in tests/ui/out/)"; $PY -m pytest tests/ui -q -p no:cacheprovider
