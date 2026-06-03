#!/usr/bin/env bash
# Push EcoLobby to GitHub and open Render Blueprint (one-time setup for ecolobby.onrender.com).
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

if ! command -v gh >/dev/null 2>&1; then
  echo "Install GitHub CLI: brew install gh"
  exit 1
fi
if ! gh auth status >/dev/null 2>&1; then
  echo "Log in to GitHub first:"
  echo "  gh auth login"
  exit 1
fi

if [[ ! -d .git ]]; then
  git init
  git add -A
  git commit -m "EcoLobby chat app"
fi

REMOTE="$(git remote get-url origin 2>/dev/null || true)"
if [[ -z "$REMOTE" ]]; then
  echo "Creating GitHub repo ecolobby (private)…"
  gh repo create ecolobby --private --source=. --remote=origin --push
else
  git push -u origin HEAD 2>/dev/null || git push origin HEAD
fi

echo ""
echo "Repo pushed. Next:"
echo "  1) https://dashboard.render.com → New + → Blueprint"
echo "  2) Connect repo ecolobby (root = this folder)"
echo "  3) Deploy → https://ecolobby.onrender.com goes live"
echo ""

if command -v render >/dev/null 2>&1 && render whoami >/dev/null 2>&1; then
  echo "Render CLI logged in — launching blueprint…"
  render blueprint launch 2>/dev/null || true
fi

open "https://dashboard.render.com/select-repo?type=blueprint" 2>/dev/null || true
