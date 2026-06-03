#!/usr/bin/env bash
# Permanent public URL (does not rotate like trycloudflare.com).
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
exec "${DIR}/deploy-render.sh"
