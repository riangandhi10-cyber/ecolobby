#!/usr/bin/env bash
# Live view of chat errors from anyone using the app. Run in a terminal while friends chat.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
LOG="$DIR/logs/client-errors.log"
mkdir -p "$DIR/logs"
touch "$LOG"
echo "Watching $LOG — Ctrl+C to stop"
echo "Recent errors: curl -s http://127.0.0.1:8080/api/errors/recent | python3 -m json.tool"
echo "---"
tail -n 0 -f "$LOG" | while read -r line; do
  python3 -c "
import json, sys, datetime
d = json.loads(sys.argv[1])
ts = datetime.datetime.fromtimestamp(d.get('ts', 0)).strftime('%H:%M:%S')
room = d.get('room') or '-'
user = d.get('user') or '-'
kind = d.get('kind') or 'client'
print(f'[{ts}] {kind} | {user} @ {room}')
print(f'  {d.get(\"message\", \"?\")}')
det = (d.get('detail') or '').strip()
if det:
    for part in det.split('\\\\n')[:3]:
        print(f'    {part[:200]}')
" "$line" 2>/dev/null || echo "$line"
  echo "---"
done
