#!/usr/bin/env bash
# How to get https://ecolobby.com (not trycloudflare.com)
set -euo pipefail
export PATH="/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:$PATH"
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

DOMAIN="ecolobby.com"
WWW="www.ecolobby.com"

echo ""
echo "══════════════════════════════════════════════════════════════"
echo "  EcoLobby → https://${DOMAIN}"
echo "══════════════════════════════════════════════════════════════"
echo ""
echo "trycloudflare.com links are temporary. ${DOMAIN} only works after:"
echo "  1) You BUY the domain"
echo "  2) You HOST the app online"
echo "  3) You point DNS at that host"
echo ""

if nslookup "${DOMAIN}" 8.8.8.8 2>/dev/null | grep -q "can't find"; then
  echo "── Step 1: Register ${DOMAIN} ──"
  echo "  Status: domain is NOT registered yet (browser will fail)."
  echo ""
  echo "  Buy it here (pick one):"
  echo "    • https://dash.cloudflare.com → Domain Registration → Register"
  echo "    • https://www.namecheap.com"
  echo "    • https://domains.google.com"
  echo ""
  echo "  Search for: ${DOMAIN}"
  echo ""
else
  echo "── Step 1: Domain DNS exists ──"
  nslookup "${DOMAIN}" 8.8.8.8 2>/dev/null | grep -A2 "Name:" || true
  echo ""
fi

echo "── Step 2: Deploy EcoLobby (free Render) ──"
echo "  a) Push this folder to GitHub"
echo "  b) https://dashboard.render.com → New → Blueprint"
echo "  c) Repo root directory: private-chat"
echo "  d) Env: OPENAI_API_KEY = your key (optional)"
echo "  e) Deploy → note URL like https://ecolobby-xxxx.onrender.com"
echo ""

echo "── Step 3: Attach ${DOMAIN} on Render ──"
echo "  Render → your ecolobby service → Settings → Custom Domains"
echo "  Add: ${DOMAIN} and ${WWW}"
echo "  Render shows DNS records (usually CNAME). Add them where you bought the domain."
echo ""

echo "── Step 4: Environment on Render ──"
echo "  Settings → Environment → add:"
echo "    PUBLIC_BASE_URL = https://${DOMAIN}"
echo "  Save → Manual Deploy"
echo ""

echo "── Step 5: Test ──"
echo "  Wait 5–30 min for DNS, then open:"
echo "    https://${DOMAIN}"
echo "    https://${DOMAIN}/api/health   (should show {\"ok\":true})"
echo ""

echo "── Optional: Cloudflare DNS (recommended) ──"
echo "  Move nameservers to Cloudflare, add Render CNAME records there."
echo "  Proxy orange-cloud ON is OK for Render custom domains."
echo ""

echo "── Local Mac only (NOT ${DOMAIN}) ──"
echo "  Local dev only: ./serve.sh  (friends use Render URL after Step 2–4)"
echo ""

if [[ -f "${DIR}/CURRENT_LINK.txt" ]]; then
  echo "Current temp tunnel (until ${DOMAIN} is live):"
  grep -E '^https://' "${DIR}/CURRENT_LINK.txt" | tail -1 || true
  echo ""
fi
