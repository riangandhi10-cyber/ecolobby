#!/usr/bin/env bash
# EcoLobby public link is LOCKED — scripts must not change name or URL.
# Source from other scripts: source "$(dirname "$0")/permanent-url.sh"

ECOLOBBY_BRAND_FILE="${ECOLOBBY_BRAND_FILE:-ecolobby-brand.json}"

read_locked_brand() {
  python3 - "$1/$ECOLOBBY_BRAND_FILE" 2>/dev/null <<'PY' || return 1
import json, sys
from pathlib import Path
p = Path(sys.argv[1])
if not p.is_file():
    raise SystemExit(1)
d = json.loads(p.read_text(encoding="utf-8"))
name = (d.get("name") or "EcoLobby").strip()
url = (d.get("publicUrl") or "https://ecolobby.onrender.com").strip().rstrip("/")
domain = (d.get("domain") or "ecolobby.onrender.com").strip()
if "ecolobby" not in url.lower():
    raise SystemExit(1)
print(name)
print(domain)
print(url if url.startswith("http") else f"https://{url}")
PY
}

locked_brand_name() {
  read_locked_brand "${1:-.}" | sed -n '1p'
}

locked_brand_domain() {
  read_locked_brand "${1:-.}" | sed -n '2p'
}

locked_public_url() {
  read_locked_brand "${1:-.}" | sed -n '3p'
}

permanent_url_from_env() {
  locked_public_url "${1:-.}"
}

write_public_url_files() {
  local root="${1:-.}"
  local name domain url
  name="$(locked_brand_name "$root")"
  domain="$(locked_brand_domain "$root")"
  url="$(locked_public_url "$root")"
  PUBLIC_URL="$url" BRAND_NAME="$name" BRAND_DOMAIN="$domain" python3 - "$root" <<'PY'
import json, os, sys, time
from pathlib import Path
root = Path(sys.argv[1])
url = os.environ["PUBLIC_URL"].rstrip("/")
name = os.environ["BRAND_NAME"]
domain = os.environ["BRAND_DOMAIN"]
(root / "public-url.json").write_text(
    json.dumps({"publicUrl": url, "name": name, "locked": True, "updated": int(time.time())}),
    encoding="utf-8",
)
(root / "config.js").write_text(
    "// LOCKED — do not edit; change ecolobby-brand.json instead\n"
    f"window.CHAT_BRAND_NAME = '{name}';\n"
    f"window.CHAT_BRAND_DOMAIN = '{domain}';\n"
    f"window.CHAT_INVITE_BASE = '{url}';\n",
    encoding="utf-8",
)
(root / "CURRENT_LINK.txt").write_text(
    f"EcoLobby — permanent link (locked, never changes)\n{url}\n",
    encoding="utf-8",
)
PY
}

set_permanent_url_in_env() {
  local root="${2:-.}"
  local url
  url="$(locked_public_url "$root")"
  local env_file="${1:-$root/.env}"
  [[ -f "$env_file" ]] || touch "$env_file"
  python3 - "$env_file" "$url" <<'PY'
import re, sys
from pathlib import Path
path = Path(sys.argv[1])
url = sys.argv[2].rstrip("/")
lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
out, found = [], False
for line in lines:
    if re.match(r"^PERMANENT_PUBLIC_URL=", line):
        out.append(f"PERMANENT_PUBLIC_URL={url}")
        found = True
    elif re.match(r"^PUBLIC_BASE_URL=", line):
        out.append(f"PUBLIC_BASE_URL={url}")
    else:
        out.append(line)
if not found:
    if out and out[-1].strip():
        out.append("")
    out.append(f"PERMANENT_PUBLIC_URL={url}")
path.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8")
PY
}

is_permanent_host() {
  local url="${1:-}"
  [[ -z "$url" ]] && return 1
  case "${url,,}" in
    *ecolobby*) return 0 ;;
    *trycloudflare.com*) return 1 ;;
    *) return 0 ;;
  esac
}
