#!/usr/bin/env bash
# Keeps EcoLobby running: local server + live public tunnel when Render is not deployed.
set -uo pipefail
export PATH="/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:$PATH"
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
chmod +x "$DIR/tunnel.sh" 2>/dev/null || true
# shellcheck source=permanent-url.sh
source "$DIR/permanent-url.sh"
OFFICIAL_URL="$(locked_public_url "$DIR" 2>/dev/null || true)"
PORT="${PORT:-8080}"
LOG_DIR="$DIR/logs"
SERVER_LOG="$LOG_DIR/server.log"
STATUS_LOG="$LOG_DIR/status.log"
CHECK_SEC="${CHECK_SEC:-25}"
CLIENT_ERR_LOG="$LOG_DIR/client-errors.log"
_CLIENT_ERR_LINES=0

mkdir -p "$LOG_DIR"
python3 -c "import aiohttp" 2>/dev/null || python3 -m pip install -q -r requirements.txt

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$STATUS_LOG"; }

health_local() {
  curl -sf -o /dev/null --max-time 3 "http://127.0.0.1:${PORT}/api/health"
}

health_official() {
  local url="$1"
  local code
  [[ -z "$url" ]] && return 1
  code="$(curl -s -o /dev/null -w "%{http_code}" --max-time 20 "${url}/api/health" 2>/dev/null || echo "000")"
  [[ "$code" =~ ^[23][0-9][0-9]$ ]]
}

ensure_server() {
  if health_local; then
    return 0
  fi
  log "Starting chat server on port ${PORT}…"
  lsof -ti ":${PORT}" 2>/dev/null | xargs kill -9 2>/dev/null || true
  sleep 1
  PORT="$PORT" nohup python3 server.py >>"$SERVER_LOG" 2>&1 &
  for _ in $(seq 1 30); do
    if health_local; then
      return 0
    fi
    sleep 0.5
  done
  log "ERROR: chat server did not start (see logs/server.log)"
  return 1
}

ensure_public_access() {
  if health_official "$OFFICIAL_URL"; then
    export OFFICIAL_URL
    python3 - "$DIR" <<'PY' 2>/dev/null || true
import json, os, sys, time
from pathlib import Path
root = Path(sys.argv[1])
official = os.environ["OFFICIAL_URL"].rstrip("/")
(root / "live-public-url.json").write_text(
    json.dumps({
        "officialPublicUrl": official,
        "livePublicUrl": official,
        "shareUrl": official,
        "officialReachable": True,
        "updated": int(time.time()),
    }),
    encoding="utf-8",
)
PY
    return 0
  fi
  if "$DIR/tunnel.sh" ensure >>"$STATUS_LOG" 2>&1; then
    local share
    share="$(python3 -c "import json; print(json.load(open('$DIR/live-public-url.json')).get('shareUrl',''))" 2>/dev/null || true)"
    log "Live share URL (tunnel): ${share}"
    return 0
  fi
  log "WARN: no public URL yet — run ./go-live.sh or deploy Render (./deploy-now.sh)"
  return 1
}

check_client_errors() {
  [[ -f "$CLIENT_ERR_LOG" ]] || return 0
  local n
  n="$(wc -l <"$CLIENT_ERR_LOG" | tr -d ' ')"
  if [[ "$n" -gt "${_CLIENT_ERR_LINES:-0}" ]]; then
    tail -n $((n - _CLIENT_ERR_LINES)) "$CLIENT_ERR_LOG" 2>/dev/null | while read -r line; do
      local msg room user
      msg="$(echo "$line" | python3 -c "import json,sys; d=json.load(sys.stdin); print(d.get('message','?')[:120])" 2>/dev/null || echo "?")"
      room="$(echo "$line" | python3 -c "import json,sys; d=json.load(sys.stdin); print(d.get('room') or '-')" 2>/dev/null || echo "-")"
      user="$(echo "$line" | python3 -c "import json,sys; d=json.load(sys.stdin); print(d.get('user') or '-')" 2>/dev/null || echo "-")"
      log "USER ERROR [$user @ $room]: $msg"
    done
    _CLIENT_ERR_LINES="$n"
  fi
}

log "EcoLobby supervisor"
log "Official URL: ${OFFICIAL_URL:-unknown}"
ensure_server || true
ensure_public_access || true
_CLIENT_ERR_LINES="$(wc -l <"$CLIENT_ERR_LOG" 2>/dev/null | tr -d ' ' || echo 0)"

while true; do
  sleep "$CHECK_SEC"
  ensure_server || true
  ensure_public_access || true
  check_client_errors || true
done
