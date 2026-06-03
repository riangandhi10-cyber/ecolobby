#!/usr/bin/env bash
# Start chat server automatically when you log in (public link = PERMANENT_PUBLIC_URL in .env).
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
LABEL="com.privatechat.server"
PLIST="$HOME/Library/LaunchAgents/${LABEL}.plist"
RUN_SCRIPT="$DIR/run-forever.sh"

chmod +x "$DIR/run-forever.sh" "$DIR/serve-public.sh" "$DIR/serve.sh"

cat >"$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>${LABEL}</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>${RUN_SCRIPT}</string>
  </array>
  <key>WorkingDirectory</key>
  <string>${DIR}</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key>
    <string>/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin</string>
  </dict>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>${DIR}/logs/launchd.out.log</string>
  <key>StandardErrorPath</key>
  <string>${DIR}/logs/launchd.err.log</string>
</dict>
</plist>
EOF

launchctl bootout "gui/$(id -u)/${LABEL}" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
launchctl enable "gui/$(id -u)/${LABEL}" 2>/dev/null || true

echo "Installed autostart: ${LABEL}"
echo "Logs: ${DIR}/logs/"
echo ""
echo "Wait ~30 seconds, then open the public URL from:"
echo "  cat ${DIR}/public-url.json"
echo ""
echo "To stop autostart: ./uninstall-autostart.sh"
