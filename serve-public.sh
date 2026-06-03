#!/usr/bin/env bash
# Keeps server running. Set PERMANENT_PUBLIC_URL in .env (Render) for a share link — no Cloudflare.
set -euo pipefail
cd "$(dirname "$0")"
chmod +x run-forever.sh restart-server.sh 2>/dev/null || true
exec ./run-forever.sh
