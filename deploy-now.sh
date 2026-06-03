#!/usr/bin/env bash
# Check https://ecolobby.onrender.com and walk through one-time Render deploy.
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
# shellcheck source=permanent-url.sh
source "$DIR/permanent-url.sh"

URL="$(locked_public_url "$DIR")"
DOMAIN="$(locked_brand_domain "$DIR")"

echo ""
echo "Checking EcoLobby public link: ${URL}"

if curl -sf --max-time 15 "${URL}/api/health" >/dev/null 2>&1; then
  echo "✓ Live — open ${URL} in your browser."
  exit 0
fi

HDR="$(curl -sI --max-time 15 "${URL}/" 2>/dev/null | tr -d '\r' || true)"
if echo "$HDR" | grep -qi 'x-render-routing: no-server'; then
  echo ""
  echo "✗ Not deployed yet (Render has no service named ecolobby)."
  echo "  The link ${URL} is reserved in branding but the app is not on Render."
elif echo "$HDR" | grep -qi '502\|503'; then
  echo ""
  echo "✗ Service exists but is starting or crashed — open Render → Logs."
else
  echo ""
  echo "✗ Public link is not responding yet."
fi

echo ""
echo "══════════════════════════════════════════════════════════════"
echo "  One-time deploy (keeps https://${DOMAIN} forever)"
echo "══════════════════════════════════════════════════════════════"
echo ""
echo "  1) Push this folder to GitHub (repo can be private)."
echo "     Example:"
echo "       cd $(dirname "$DIR")"
echo "       gh repo create ecolobby --private --source=. --push"
echo "       (or create a repo on github.com and git push)"
echo ""
echo "  2) https://dashboard.render.com → New + → Blueprint"
echo "  3) Connect the repo → set Root Directory to: private-chat"
echo "     (if the repo root IS private-chat, leave Root Directory blank)"
echo "  4) Add OPENAI_API_KEY from your .env (optional)"
echo "  5) Deploy — wait until status is Live"
echo ""
echo "  Or after: brew install render && render login"
echo "       cd \"$DIR\" && render blueprint launch"
echo ""
echo "  Local chat (works now): http://127.0.0.1:\${PORT:-8080}"
echo "       ./restart-server.sh"
echo ""

if command -v open >/dev/null 2>&1; then
  echo "Open Render dashboard now? (y/n)"
  read -r OPEN
  if [[ "$(echo "$OPEN" | tr '[:upper:]' '[:lower:]')" == "y" ]]; then
    open "https://dashboard.render.com/select-repo?type=blueprint" 2>/dev/null || true
  fi
fi

echo "When deploy finishes, run this script again — it should print ✓ Live."
echo ""
