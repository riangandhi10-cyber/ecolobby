#!/usr/bin/env bash
# Chat app at http://127.0.0.1:8080 (local). Share link: ./deploy-render.sh + set-permanent-url.sh
set -euo pipefail
cd "$(dirname "$0")"
PORT="${PORT:-8080}"
pkill -f "cloudflared tunnel --url http://127.0.0.1:${PORT}" 2>/dev/null || true
python3 -c "import aiohttp" 2>/dev/null || python3 -m pip install -q -r requirements.txt
echo "EcoLobby → http://127.0.0.1:${PORT}"
echo "Public link: run ./go-live.sh (tunnel now) or ./deploy-now.sh (Render)"
echo "Press Ctrl+C to stop."
export PORT
exec python3 server.py