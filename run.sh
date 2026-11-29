#!/usr/bin/env bash
# One-command start: creates the venv on first run, then serves http://localhost:8000
# Usage: ./run.sh            (http://localhost:8000; Drive + Demo tabs)
#        ./run.sh --tunnel   (also opens a free HTTPS tunnel: phones need HTTPS for GPS + mic)
set -euo pipefail
cd "$(dirname "$0")/backend"
if [ ! -d .venv ]; then
  if command -v uv >/dev/null; then uv venv -q .venv && uv pip install -q -p .venv -r requirements.txt
  else python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt; fi
fi
[ -f ../.env ] || cp ../.env.example ../.env
if [ "${1:-}" = "--tunnel" ]; then
  command -v cloudflared >/dev/null || { echo "install cloudflared: brew install cloudflared"; exit 1; }
  # cloudflared logs to a file: piping it into `head` would kill the tunnel (SIGPIPE) on its next log line
  LOG="${TMPDIR:-/tmp}/geo-tunnel.log"; : > "$LOG"
  cloudflared tunnel --no-autoupdate --url http://localhost:8000 >>"$LOG" 2>&1 &
  TUNNEL_PID=$!
  trap 'kill $TUNNEL_PID 2>/dev/null' EXIT
  (for _ in $(seq 60); do u=$(grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' "$LOG" | head -1 || true); \
     [ -n "$u" ] && { echo "Phone URL: $u"; break; }; sleep 1; done) &
fi
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
