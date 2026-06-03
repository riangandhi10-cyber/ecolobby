#!/usr/bin/env bash
# Writes the locked EcoLobby link (https://ecolobby.onrender.com) — URL cannot be changed here.
set -euo pipefail
export PATH="/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:$PATH"
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
# shellcheck source=permanent-url.sh
source "$DIR/permanent-url.sh"

URL="$(locked_public_url "$DIR")"
set_permanent_url_in_env "$DIR/.env" "$DIR"
write_public_url_files "$DIR"
pkill -f "cloudflared tunnel --url http://127.0.0.1:" 2>/dev/null || true

echo ""
echo "EcoLobby link (locked — never auto-changes):"
echo "  ${URL}"
echo ""
echo "To change the link you must edit ecolobby-brand.json in this folder."
