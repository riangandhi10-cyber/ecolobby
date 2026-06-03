#!/usr/bin/env bash
# One-shot deploy to Render — needs GitHub + Render login once (browser).
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

echo ""
echo "EcoLobby → Render deploy"
echo "========================"
echo ""

# 1) GitHub
if ! command -v gh >/dev/null 2>&1; then
  brew install gh
fi
if ! gh auth status >/dev/null 2>&1; then
  echo "Opening GitHub login in your browser (one-time)…"
  printf 'Y\n' | gh auth login --hostname github.com --web --git-protocol https --skip-ssh-key
fi

# 2) Push repo
if [[ ! -d .git ]]; then
  git init
  git add -A
  git commit -m "EcoLobby chat app" || true
fi
REMOTE="$(git remote get-url origin 2>/dev/null || true)"
if [[ -z "$REMOTE" ]]; then
  echo "Creating GitHub repo and pushing…"
  gh repo create ecolobby --private --source=. --remote=origin --push
else
  echo "Pushing to GitHub…"
  git push -u origin HEAD 2>/dev/null || git push origin HEAD
fi

# 3) Render
if ! command -v render >/dev/null 2>&1; then
  brew install render 2>/dev/null || true
fi
if ! render whoami >/dev/null 2>&1; then
  echo "Opening Render login in your browser (one-time)…"
  render login
fi

echo "Launching Render deploy…"
render blueprint launch 2>/dev/null || true

echo ""
echo "If Blueprint did not auto-start, in the browser:"
echo "  New + → Blueprint → repo ecolobby → Deploy"
echo ""
open "https://dashboard.render.com/select-repo?type=blueprint" 2>/dev/null || true

echo "Waiting for https://ecolobby.onrender.com (up to 8 min)…"
for i in $(seq 1 48); do
  if curl -sf --max-time 15 "https://ecolobby.onrender.com/api/health" >/dev/null 2>&1; then
    echo ""
    echo "✓ LIVE: https://ecolobby.onrender.com"
    exit 0
  fi
  sleep 10
done

echo ""
echo "Deploy may still be building — check Render dashboard, then run: ./deploy-now.sh"
exit 0
