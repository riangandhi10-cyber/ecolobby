#!/usr/bin/env bash
# Start Cloudflare quick tunnel when https://ecolobby.onrender.com is not deployed yet.
set -euo pipefail
export PATH="/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:$PATH"
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
# shellcheck source=permanent-url.sh
source "$DIR/permanent-url.sh"

PORT="${PORT:-8080}"
LOG_DIR="$DIR/logs"
TUNNEL_LOG="$LOG_DIR/tunnel.log"
LIVE_FILE="$DIR/live-public-url.json"
OFFICIAL="$(locked_public_url "$DIR")"

mkdir -p "$LOG_DIR"

tunnel_pid_running() {
  pgrep -f "cloudflared tunnel --url http://127.0.0.1:${PORT}" >/dev/null 2>&1
}

parse_tunnel_url() {
  [[ -f "$TUNNEL_LOG" ]] || return 1
  python3 - "$TUNNEL_LOG" <<'PY'
import re, sys
from pathlib import Path
text = Path(sys.argv[1]).read_text(encoding="utf-8", errors="ignore")
for pat in (
    r"https://[a-z0-9-]+\.trycloudflare\.com",
    r"https://[a-z0-9-]+\.cfargotunnel\.com",
):
    m = re.findall(pat, text, flags=re.I)
    if m:
        print(m[-1].rstrip("/"))
        raise SystemExit(0)
raise SystemExit(1)
PY
}

write_live_url() {
  local url="$1"
  local reachable="${2:-false}"
  OFFICIAL="$OFFICIAL" LIVE="$url" REACH="$reachable" python3 - "$DIR" <<'PY'
import json, os, sys, time
from pathlib import Path
root = Path(sys.argv[1])
official = os.environ["OFFICIAL"].rstrip("/")
live = os.environ["LIVE"].rstrip("/")
reach = os.environ["REACH"] == "true"
(root / "live-public-url.json").write_text(
    json.dumps({
        "officialPublicUrl": official,
        "livePublicUrl": live,
        "shareUrl": live if not reach else official,
        "officialReachable": reach,
        "updated": int(time.time()),
    }),
    encoding="utf-8",
)
PY
  echo "$url"
}

start_tunnel() {
  if tunnel_pid_running; then
    return 0
  fi
  command -v cloudflared >/dev/null 2>&1 || return 1
  : >"$TUNNEL_LOG"
  nohup cloudflared tunnel --url "http://127.0.0.1:${PORT}" >>"$TUNNEL_LOG" 2>&1 &
  for _ in $(seq 1 40); do
    sleep 0.5
    if url="$(parse_tunnel_url 2>/dev/null || true)" && [[ -n "$url" ]]; then
      write_live_url "$url" "false" >/dev/null
      return 0
    fi
  done
  return 1
}

ensure_live_access() {
  local code url
  code="$(curl -s -o /dev/null -w "%{http_code}" --max-time 12 "${OFFICIAL}/api/health" 2>/dev/null || echo "000")"
  if [[ "$code" =~ ^[23][0-9][0-9]$ ]]; then
    write_live_url "$OFFICIAL" "true" >/dev/null
    return 0
  fi
  start_tunnel || return 1
  url="$(parse_tunnel_url 2>/dev/null || true)"
  [[ -n "$url" ]] || return 1
  write_live_url "$url" "false" >/dev/null
  python3 - "$DIR" "$url" <<'PY'
import sys
from pathlib import Path
root, url = Path(sys.argv[1]), sys.argv[2].rstrip("/")
(root / "CURRENT_LINK.txt").write_text(
    "EcoLobby — share this link now (works immediately)\n"
    f"{url}\n\n"
    "Official link (after Render deploy — never changes)\n"
    "https://ecolobby.onrender.com\n",
    encoding="utf-8",
)
PY
  for _ in $(seq 1 30); do
    code="$(curl -s -o /dev/null -w "%{http_code}" --max-time 15 "${url}/api/health" 2>/dev/null || echo "000")"
    if [[ "$code" =~ ^[23][0-9][0-9]$ ]]; then
      return 0
    fi
    sleep 1
  done
  # Tunnel URL was created; DNS may need a minute — still success for sharing
  return 0
}

case "${1:-ensure}" in
  start) start_tunnel ;;
  ensure) ensure_live_access ;;
  url) parse_tunnel_url 2>/dev/null || cat "$LIVE_FILE" 2>/dev/null | python3 -c "import json,sys; print(json.load(sys.stdin).get('livePublicUrl',''))" 2>/dev/null ;;
  *) echo "Usage: $0 {ensure|start|url}" >&2; exit 1 ;;
esac
