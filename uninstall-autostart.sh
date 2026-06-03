#!/usr/bin/env bash
set -euo pipefail
LABEL="com.privatechat.server"
launchctl bootout "gui/$(id -u)/${LABEL}" 2>/dev/null || true
rm -f "$HOME/Library/LaunchAgents/${LABEL}.plist"
pkill -f "private-chat/run-forever.sh" 2>/dev/null || true
echo "Autostart removed."
