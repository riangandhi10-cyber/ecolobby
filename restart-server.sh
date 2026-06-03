#!/usr/bin/env bash
# Restart chat server. EcoLobby name + link are locked in ecolobby-brand.json.
set -euo pipefail
export PATH="/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:$PATH"
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
# shellcheck source=permanent-url.sh
source "$DIR/permanent-url.sh"
PORT="${PORT:-8080}"
LOG_DIR="$DIR/logs"
mkdir -p "$LOG_DIR"

pkill -f "cloudflared tunnel --url http://127.0.0.1:${PORT}" 2>/dev/null || true

echo "Stopping old server on port ${PORT}…"
lsof -ti ":${PORT}" 2>/dev/null | while read -r pid; do
  cmd="$(ps -p "$pid" -o command= 2>/dev/null || true)"
  if [[ "$cmd" == *"private-chat"* ]] || [[ "$cmd" == *"server.py"* ]]; then
    kill "$pid" 2>/dev/null || true
  fi
done
sleep 1
lsof -ti ":${PORT}" 2>/dev/null | xargs kill -9 2>/dev/null || true
sleep 1

python3 -c "import aiohttp" 2>/dev/null || python3 -m pip install -q -r requirements.txt
set_permanent_url_in_env "$DIR/.env" "$DIR"
write_public_url_files "$DIR"
PORT="$PORT" nohup python3 server.py >>"$LOG_DIR/server.log" 2>&1 &
for _ in $(seq 1 30); do
  if curl -sf -o /dev/null --max-time 2 "http://127.0.0.1:${PORT}/api/health"; then
    break
  fi
  sleep 0.5
done
if ! curl -sf -o /dev/null --max-time 2 "http://127.0.0.1:${PORT}/api/health"; then
  echo "Server did not start — see logs/server.log"
  exit 1
fi

URL="$(locked_public_url "$DIR")"
echo ""
echo "Server OK — local:  http://127.0.0.1:${PORT}"
echo "EcoLobby link (locked):  ${URL}"
if ! curl -sf --max-time 8 "${URL}/api/health" >/dev/null 2>&1; then
  echo ""
  echo "⚠  Official Render link not live yet. Starting public tunnel…"
  chmod +x "$DIR/tunnel.sh" 2>/dev/null || true
  if "$DIR/tunnel.sh" ensure 2>&1; then
    LIVE="$(python3 -c "import json; print(json.load(open('$DIR/live-public-url.json')).get('shareUrl',''))" 2>/dev/null || true)"
    echo "✓  Working link now:  ${LIVE}"
    echo "   Official (after deploy):  ${URL}"
  else
    echo "   Run:  ./go-live.sh"
  fi
fi
