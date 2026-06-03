#!/usr/bin/env bash
# Get a permanent https://YOUR-APP.onrender.com URL (free) — it does not rotate like trycloudflare.
set -euo pipefail
export PATH="/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:$PATH"
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
# shellcheck source=permanent-url.sh
source "$DIR/permanent-url.sh"

echo ""
echo "══════════════════════════════════════════════════════════════"
echo "  Permanent chat link (Render — URL stays the same forever)"
echo "══════════════════════════════════════════════════════════════"
echo ""
echo "Quick tunnels (trycloudflare.com) ALWAYS get a new random URL when restarted."
echo "Render service name is ecolobby → your link will be:"
echo "  https://ecolobby.onrender.com"
echo ""
echo "Steps:"
echo "  1) Push this repo to GitHub (private-chat folder is the app root on Render)"
echo "  2) Open https://dashboard.render.com → New + → Blueprint"
echo "  3) Connect the repo; set root directory to: private-chat"
echo "  4) Add env var OPENAI_API_KEY (optional, from your .env)"
echo "  5) Deploy — copy the URL Render shows (ends with .onrender.com)"
echo "  6) On this Mac run:"
echo "       ./set-permanent-url.sh https://YOUR-SERVICE.onrender.com"
echo ""
echo "Optional: add custom domain ecolobby.com in Render → Settings → Custom Domains"
echo "          then: ./set-permanent-url.sh https://ecolobby.com"
echo ""

EXISTING="$(permanent_url_from_env "$DIR/.env" 2>/dev/null || true)"
if [[ -n "$EXISTING" ]] && [[ "$EXISTING" != *trycloudflare.com* ]]; then
  echo "You already have a permanent URL in .env:"
  echo "  ${EXISTING}"
  echo ""
fi

if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
  echo "GitHub CLI is logged in — you can push from this folder, then connect Render to that repo."
  REMOTE="$(git -C "$DIR/.." remote get-url origin 2>/dev/null || true)"
  [[ -n "$REMOTE" ]] && echo "  Repo remote: ${REMOTE}"
fi

echo "Open Render dashboard now? (y/n)"
read -r OPEN
if [[ "$(echo "$OPEN" | tr '[:upper:]' '[:lower:]')" == "y" ]]; then
  open "https://dashboard.render.com/select-repo?type=blueprint" 2>/dev/null || true
fi

echo ""
echo "After deploy finishes, run:"
echo "  ./deploy-now.sh    (checks that https://ecolobby.onrender.com is live)"
