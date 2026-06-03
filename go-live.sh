#!/usr/bin/env bash
# Start EcoLobby locally + a working public link (tunnel until Render is deployed).
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
chmod +x restart-server.sh tunnel.sh deploy-now.sh 2>/dev/null || true
# shellcheck source=permanent-url.sh
source "$DIR/permanent-url.sh"

OFFICIAL="$(locked_public_url "$DIR")"

echo ""
echo "══════════════════════════════════════════════════════════════"
echo "  EcoLobby — go live"
echo "══════════════════════════════════════════════════════════════"
echo ""

./restart-server.sh

echo "Checking official link: ${OFFICIAL}"
if curl -sf --max-time 12 "${OFFICIAL}/api/health" >/dev/null 2>&1; then
  echo ""
  echo "✓ Official link is LIVE:"
  echo "  ${OFFICIAL}"
  echo ""
  exit 0
fi

echo "Official link not deployed on Render yet — starting backup tunnel…"
if ./tunnel.sh ensure; then
  SHARE="$(python3 -c "import json; print(json.load(open('live-public-url.json')).get('shareUrl',''))" 2>/dev/null || true)"
  echo ""
  echo "✓ EcoLobby is LIVE now (share this with friends):"
  echo "  ${SHARE}"
  echo ""
  echo "Official link (after one-time Render deploy — name never changes):"
  echo "  ${OFFICIAL}"
  echo ""
  echo "To put the official link online forever, run:"
  echo "  ./deploy-now.sh"
  echo ""
  exit 0
fi

echo "Could not start tunnel. Install cloudflared: brew install cloudflared"
echo "Local only: http://127.0.0.1:\${PORT:-8080}"
exit 1
