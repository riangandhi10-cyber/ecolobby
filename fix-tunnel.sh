#!/usr/bin/env bash
# Restart the chat server (Cloudflare removed — use Render for a public link).
set -euo pipefail
export PATH="/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:$PATH"
DIR="$(cd "$(dirname "$0")" && pwd)"
exec "$DIR/go-live.sh"
