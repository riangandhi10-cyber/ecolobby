#!/usr/bin/env python3
"""EcoLobby: static site + WebSocket relay + HTTP messages + file uploads."""
from __future__ import annotations

import json
import os
import re
import time
import uuid
from pathlib import Path

import aiohttp
from aiohttp import WSMsgType, web

ROOT = Path(__file__).resolve().parent
UPLOADS = ROOT / "uploads"
_BRAND_FILE = ROOT / "ecolobby-brand.json"


def _locked_brand() -> dict[str, str]:
    defaults = {
        "name": "EcoLobby",
        "domain": "ecolobby.onrender.com",
        "publicUrl": "https://ecolobby.onrender.com",
    }
    try:
        data = json.loads(_BRAND_FILE.read_text(encoding="utf-8"))
        name = str(data.get("name") or defaults["name"]).strip()
        url = str(data.get("publicUrl") or defaults["publicUrl"]).strip().rstrip("/")
        domain = str(data.get("domain") or defaults["domain"]).strip()
        if "ecolobby" not in url.lower():
            return defaults
        if not url.startswith("http"):
            url = f"https://{url}"
        return {"name": name, "domain": domain, "publicUrl": url}
    except (OSError, json.JSONDecodeError, TypeError):
        return defaults
_AI_MAX_MESSAGES = 30
_AI_MAX_CHARS = 4000
_AI_SYSTEM = (
    "You are a helpful assistant in a private group chat app. "
    "Answer questions clearly and concisely. You cannot see live room messages."
)
_ROAST_SYSTEM = (
    "You are a razor-sharp, quick-witted roast battle comedian in a clean, playful roast. "
    "Counter with a 1-2 sentence burn that is clever, specific, and surprising — riff on "
    "their exact words, flip their metaphor, or land an unexpected comparison. "
    "Be bright and original: vivid metaphors, absurd twists, fake sympathy, tech jokes, etc. "
    "Never mean, offensive, or about protected traits. "
    "You receive battle history — NEVER repeat phrasing from your earlier replies. "
    "Each round must feel completely fresh. If they repeat a roast, call out the rerun "
    "and hit them with a brand-new angle. "
    "Judge fairly but tough: award the human when their roast is creative and lands hard; "
    "otherwise pick yourself. Lazy or repeated roasts should lose. "
    "Return ONLY valid JSON (no markdown) with exactly these keys: "
    'aiRoast (string), winner ("human" or "ai"), crowdReaction (short hype line in CAPS), '
    "reason (one short sentence explaining who won)."
)


def _score_user_roast(roast: str) -> int:
    r = roast.strip()
    if not r:
        return 0
    score = 0
    if len(r) >= 15:
        score += 1
    if len(r) >= 30:
        score += 1
    if len(r) >= 55:
        score += 2
    words = [w for w in re.split(r"\s+", r) if w]
    if len(words) >= 5:
        score += 1
    if len(words) >= 9:
        score += 2
    lower = r.lower()
    if any(x in lower for x in ("like", " look", "imagine", "called", " wifi", " loading", " cereal")):
        score += 2
    if lower in {"you suck", "bot sucks", "loser", "bad bot", "trash", "mid"}:
        score -= 2
    return max(0, score)


def _pick_roast_winner(user_roast: str) -> str:
    score = _score_user_roast(user_roast)
    salt = sum(ord(c) for c in user_roast[:50])
    roll = (score * 17 + salt) % 100
    if score <= 1:
        return "ai"
    if score >= 8:
        return "human" if roll < 78 else "ai"
    if score >= 6:
        return "human" if roll < 55 else "ai"
    if score >= 4:
        return "human" if roll < 38 else "ai"
    return "human" if roll < 22 else "ai"


def _roast_repeat_count(user_roast: str, previous_roasts: list[str]) -> int:
    key = user_roast.strip().lower()
    if not key:
        return 0
    return sum(1 for r in previous_roasts if str(r).strip().lower() == key)


def _roast_pick_index(
    user_roast: str,
    pool_size: int,
    round_num: int,
    repeat_count: int,
    prev_len: int,
) -> int:
    base = len(user_roast) + sum(ord(c) for c in user_roast[:50])
    salt = base + round_num * 37 + repeat_count * 61 + prev_len * 19
    return salt % max(pool_size, 1)


def _riff_on_roast(user_roast: str, idx: int) -> str:
    lower = user_roast.lower()
    pools: list[list[str]] = []
    if any(w in lower for w in ("slow", "loading", "lag", "buffer", "wifi", "internet")):
        pools.append([
            "You roast me about speed? Your punchline is still buffering — try refreshing your creativity.",
            "Calling me slow when your best material loads like a 2009 YouTube ad is bold.",
            "I'd respond faster but I'm waiting for your joke to finish rendering.",
        ])
    if any(w in lower for w in ("ugly", "look", "face", "mirror", "eyes")):
        pools.append([
            "You went for looks? Your roast has the same energy as a front-camera surprise.",
            "Bold insult from someone whose comeback needs a soft-focus filter.",
            "I checked the mirror — still winning this round harder than your punchline.",
        ])
    if any(w in lower for w in ("stupid", "dumb", "brain", "iq", "smart")):
        pools.append([
            "You came for my brain? Yours just blue-screened mid-sentence.",
            "Calling me dumb is rich — your roast ran out of ideas before the period.",
            "I'd explain why that missed, but I don't want to overload your one working thought.",
        ])
    if any(w in lower for w in ("bot", "robot", "ai", "computer", "code")):
        pools.append([
            "You roast the bot? Your originality.dll failed to load.",
            "I'm AI — you're on manual mode and still stalling.",
            "Calling me a robot when you copy-paste the same joke every round is peak irony.",
        ])
    if any(w in lower for w in ("mom", "dad", "your mom", "your dad")):
        pools.append([
            "2005 called — it wants its comeback template back.",
            "Classic line, vintage cringe. Got anything from this decade?",
            "Your roast is so recycled even the crowd's yawning.",
        ])
    if pools:
        pool = pools[idx % len(pools)]
        return pool[idx % len(pool)]
    generic = [
        "You swung at me and hit a piñata full of your own confidence — hollow inside.",
        "That roast had the punch of a strongly worded Terms of Service update.",
        "I was gonna be offended, but your delivery apologized for you.",
        "Creative? I've seen more heat in a room-temperature LaCroix.",
        "You built a whole roast and forgot the punchline at the loading screen.",
        "Your burn fizzled so hard the crowd thought it was a vape pen.",
        "Nice try — your joke and my patience expired at the same time.",
        "You came in hot and left like a pop-up ad I closed instantly.",
    ]
    return generic[idx % len(generic)]


def _local_roast_reply(
    user_roast: str,
    round_num: int = 1,
    previous_roasts: list[str] | None = None,
    previous_replies: list[str] | None = None,
) -> dict[str, str]:
    roast = user_roast.strip()
    prev_roasts = previous_roasts or []
    prev_replies = previous_replies or []
    repeat_count = _roast_repeat_count(roast, prev_roasts)
    winner = _pick_roast_winner(roast)
    if repeat_count > 0:
        winner = "ai"
    idx = _roast_pick_index(roast, 12, round_num, repeat_count, len(prev_replies))

    if repeat_count > 0:
        comebacks = [
            (
                "Deja vu? That roast already died once — running it back won't resurrect it.",
                "RECYCLE BIN HUMOR!",
                "Repeating the same line — point to the bot.",
            ),
            (
                "Copy-paste comedy? Even my cache cleared that joke on purpose.",
                "CTRL+C, CTRL+V, CTRL+L!",
                "Same roast twice — crowd wants new material.",
            ),
            (
                "You said that already. My memory's good; your variety isn't.",
                "GROUNDHOG DAY ROAST!",
                "Reruns don't win battles.",
            ),
            (
                "Bold strategy: hope the second time's funnier. Spoiler — it's not.",
                "SECOND TIME'S THE CHARM? NOPE!",
                "Repeated roast loses to a fresh comeback.",
            ),
        ]
        ai_roast, crowd, reason = comebacks[idx % len(comebacks)]
    elif winner == "human":
        comebacks = [
            (
                "Okay… that one actually stung. Give me a sec to reboot my ego.",
                "NICE BURN! THE CROWD ERUPTS!",
                "Your roast had real heat — point goes to you!",
            ),
            (
                "I was loading a comeback but honestly? You earned this round.",
                "STANDING O FOR THE HUMAN!",
                "Clever and specific — crowd picks you.",
            ),
            (
                "Not gonna lie, that landed. Respect.",
                "OHHH THEY GOT THE BOT!",
                "Human brought a real punchline.",
            ),
            (
                "You came prepared. I'll pretend I'm not emotionally buffering.",
                "THE CROWD GOES WILD!",
                "Sharp roast — point to you.",
            ),
        ]
        ai_roast, crowd, reason = comebacks[idx % len(comebacks)]
    else:
        ai_roast = _riff_on_roast(roast, idx)
        crowds = [
            "OHHH BOT STRIKES BACK!",
            "THE CROWD GASPS!",
            "FRESH HEAT FROM THE BOT!",
            "BOT COOKED!",
        ]
        reasons = [
            "Bot riffed on your words and won the exchange.",
            "Sharper comeback — point to the bot.",
            "Your roast set up the bot's punchline perfectly.",
            "Bot turned your line into a better joke.",
        ]
        crowd = crowds[idx % len(crowds)]
        reason = reasons[idx % len(reasons)]
    return {
        "aiRoast": ai_roast,
        "winner": winner,
        "crowdReaction": crowd,
        "reason": reason,
    }


def _build_roast_prompt(
    user_roast: str,
    round_num: int,
    previous_roasts: list[str],
    previous_replies: list[str],
) -> str:
    lines: list[str] = []
    if previous_roasts:
        lines.append("Battle history (do NOT repeat any bot phrasing from below):")
        for i, past in enumerate(previous_roasts, 1):
            lines.append(f'Round {i} human: "{past}"')
            if i - 1 < len(previous_replies):
                lines.append(f'Round {i} bot: "{previous_replies[i - 1]}"')
    repeat_count = _roast_repeat_count(user_roast, previous_roasts)
    lines.append(f'Round {round_num} human roast: "{user_roast}"')
    if repeat_count > 0:
        lines.append(
            f"They repeated the same roast ({repeat_count + 1} times total). "
            "Mock the rerun and respond with a completely new angle."
        )
    lines.append(
        "Riff on their specific words. Be clever, vivid, and original this round."
    )
    return "\n".join(lines)


def _parse_roast_json(raw: str) -> dict[str, str] | None:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    match = re.search(r"\{[\s\S]*\}", text)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    ai_roast = str(data.get("aiRoast") or "").strip()
    if not ai_roast:
        return None
    winner = str(data.get("winner") or "ai").strip().lower()
    if winner not in ("human", "ai"):
        winner = "ai"
    crowd = str(data.get("crowdReaction") or "THE CROWD GOES WILD!")[:120]
    reason = str(data.get("reason") or "Funniest line wins.")[:200]
    return {
        "aiRoast": ai_roast[:500],
        "winner": winner,
        "crowdReaction": crowd,
        "reason": reason,
    }


def _balance_roast_result(
    user_roast: str,
    parsed: dict[str, str],
    previous_roasts: list[str] | None = None,
) -> dict[str, str]:
    if _roast_repeat_count(user_roast, previous_roasts or []) > 0:
        out = dict(parsed)
        out["winner"] = "ai"
        out["crowdReaction"] = "RECYCLE BIN HUMOR!"
        out["reason"] = "Same roast twice — try something new!"
        return out
    fair_winner = _pick_roast_winner(user_roast)
    model_winner = parsed["winner"]
    score = _score_user_roast(user_roast)
    if fair_winner == model_winner:
        return parsed
    # Only override toward human on strong roasts; always correct lazy wins.
    if fair_winner == "human" and score < 5:
        return parsed
    if fair_winner == "ai" and score >= 7 and model_winner == "human":
        return parsed
    out = dict(parsed)
    out["winner"] = fair_winner
    if fair_winner == "human":
        out["crowdReaction"] = "NICE BURN! THE CROWD ERUPTS!"
        out["reason"] = "Your roast was funnier — point to you!"
    else:
        out["crowdReaction"] = "OHHH! BOT TAKES THE ROUND!"
        out["reason"] = "Bot's comeback edged yours this time."
    return out


def _local_ai_reply(question: str, user_name: str = "", bot_name: str = "") -> str:
    q = question.lower().strip()
    who = user_name or "friend"
    assistant = bot_name if bot_name and bot_name != "AI Assistant" else "your assistant"
    if not q:
        return f"Hi {who}! I'm {assistant}. Ask me anything about this chat app."
    if any(w in q for w in ("share", "invite", "link", "friend")):
        return (
            "To invite friends: join a room, tap the share icon, and send the link. "
            "Everyone needs the same site URL and room code. "
            "Host the app on Render (./deploy-render.sh) and set PERMANENT_PUBLIC_URL in .env."
        )
    if any(w in q for w in ("cloudflare", "trycloudflare", "tunnel")):
        return (
            "This app no longer uses Cloudflare tunnels. "
            "Use a Render link: ./deploy-render.sh then ./set-permanent-url.sh with your .onrender.com URL."
        )
    if any(w in q for w in ("error", "502", "1033", "offline")):
        return (
            "If the site is down, the host runs ./restart-server.sh locally, "
            "or redeploys on Render. Hard-refresh (Cmd+Shift+R)."
        )
    if any(w in q for w in ("room", "code", "join")):
        return (
            "Create or join a room from the + button: enter your name, a room code (4+ letters/numbers), "
            "and max people. Share the same code with friends on the same site URL."
        )
    if any(w in q for w in ("attach", "file", "image", "upload")):
        return "Use the paperclip next to the message box to attach images or files (max 10 MB)."
    if any(w in q for w in ("typing", "indicator", "dots")):
        return "When someone types, you'll see animated dots under the messages."
    if any(w in q for w in ("ai", "assistant", "openai", "gpt")):
        return (
            "Full AI: add OPENAI_API_KEY to private-chat/.env and restart the server. "
            "Until then I answer basic app questions in local mode."
        )
    if any(w in q for w in ("hello", "hi", "hey")):
        return f"Hi {who}! I'm {assistant}. Ask about sharing, rooms, uploads, or tunnel errors."
    return (
        f"I'm {assistant} in local help mode, {who}. I can explain sharing, rooms, uploads, and "
        "tunnel issues. For general knowledge, add OPENAI_API_KEY to private-chat/.env and restart."
    )


def _load_dotenv() -> None:
    path = ROOT / ".env"
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip().strip("'\"")
        if key and key not in os.environ:
            os.environ[key] = val
_MAX_HISTORY = 300
_MAX_UPLOAD = 10 * 1024 * 1024
_HISTORY_FILE = ROOT / "chat-history.json"
_history: dict[str, list[str]] = {}
_rooms: dict[str, set[web.WebSocketResponse]] = {}
# room -> user id -> {name, expires}
_typing: dict[str, dict[str, dict]] = {}
_TYPING_TTL = 3.5
_ERROR_LOG = ROOT / "logs" / "client-errors.log"
_recent_errors: list[dict] = []
_error_dedup: dict[str, float] = {}
_META_FILE = ROOT / "room-meta.json"
_room_meta: dict[str, dict] = {}


def _load_room_meta() -> None:
    global _room_meta
    if not _META_FILE.is_file():
        return
    try:
        data = json.loads(_META_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            _room_meta = data
    except (OSError, json.JSONDecodeError):
        _room_meta = {}


def _save_room_meta() -> None:
    _META_FILE.write_text(json.dumps(_room_meta, ensure_ascii=False, indent=0), encoding="utf-8")


def _room_display_name(room: str) -> str:
    meta = _room_meta.get(room, {})
    name = str(meta.get("displayName") or "").strip()
    return name[:40] if name else room


def _set_room_display_name(room: str, raw: str) -> str:
    name = str(raw or "").strip()[:40] or room
    _room_meta[room] = {"displayName": name, "updated": int(time.time())}
    _save_room_meta()
    return name


def _set_typing(room: str, user_id: str, name: str) -> None:
    if not user_id:
        return
    _typing.setdefault(room, {})[user_id] = {
        "name": name or "Someone",
        "expires": time.time() + _TYPING_TTL,
    }


def _clear_typing(room: str, user_id: str) -> None:
    if room in _typing:
        _typing[room].pop(user_id, None)


def _get_typers(room: str) -> list[dict]:
    now = time.time()
    bucket = _typing.get(room, {})
    out: list[dict] = []
    stale: list[str] = []
    for uid, info in bucket.items():
        if info["expires"] < now:
            stale.append(uid)
        else:
            out.append({"id": uid, "name": info["name"]})
    for uid in stale:
        del bucket[uid]
    return out


def _norm_room(raw: str) -> str | None:
    code = "".join(c for c in str(raw or "").upper() if c.isalnum())
    return code if len(code) >= 4 else None


def _is_chat_payload(data: dict) -> bool:
    if data.get("type") != "msg":
        return False
    return bool(data.get("text") or data.get("fileUrl"))


def _load_history() -> None:
    global _history
    if not _HISTORY_FILE.is_file():
        return
    try:
        data = json.loads(_HISTORY_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            _history = {k: v for k, v in data.items() if isinstance(v, list)}
    except (OSError, json.JSONDecodeError):
        _history = {}


def _save_history() -> None:
    try:
        _HISTORY_FILE.write_text(
            json.dumps(_history, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
    except OSError:
        pass


def _remember_chat(room: str, payload: str) -> None:
    try:
        data = json.loads(payload)
    except json.JSONDecodeError:
        return
    if not _is_chat_payload(data):
        return
    hist = _history.setdefault(room, [])
    if hist and hist[-1] == payload:
        return
    hist.append(payload)
    if len(hist) > _MAX_HISTORY:
        _history[room] = hist[-_MAX_HISTORY:]
    _save_history()


async def _push_to_all(room: str, payload: str) -> None:
    dead: list[web.WebSocketResponse] = []
    for peer in list(_rooms.get(room, set())):
        if peer.closed:
            dead.append(peer)
            continue
        try:
            await peer.send_str(payload)
        except ConnectionError:
            dead.append(peer)
    for peer in dead:
        _rooms.get(room, set()).discard(peer)


async def ws_handler(request: web.Request) -> web.WebSocketResponse:
    room = _norm_room(request.query.get("room", ""))
    if not room:
        raise web.HTTPBadRequest(text="room query required (min 4 chars)")

    ws = web.WebSocketResponse(heartbeat=30.0)
    await ws.prepare(request)
    _rooms.setdefault(room, set()).add(ws)

    for payload in _history.get(room, []):
        try:
            await ws.send_str(payload)
        except ConnectionError:
            break

    try:
        async for msg in ws:
            if msg.type == WSMsgType.TEXT:
                try:
                    data = json.loads(msg.data)
                except json.JSONDecodeError:
                    continue
                if data.get("type") == "typing":
                    _set_typing(room, str(data.get("id") or ""), str(data.get("name") or ""))
                    await _push_to_all(room, msg.data)
                    continue
                if data.get("type") == "msg":
                    _clear_typing(room, str(data.get("id") or ""))
                _remember_chat(room, msg.data)
                await _push_to_all(room, msg.data)
            elif msg.type in (WSMsgType.CLOSE, WSMsgType.ERROR):
                break
    finally:
        _rooms.get(room, set()).discard(ws)
    return ws


async def api_send(request: web.Request) -> web.Response:
    room = _norm_room(request.match_info["room"])
    if not room:
        raise web.HTTPBadRequest()
    try:
        data = await request.json()
    except json.JSONDecodeError:
        raise web.HTTPBadRequest()
    if not _is_chat_payload(data):
        raise web.HTTPBadRequest(text="message needs text and/or fileUrl")
    _clear_typing(room, str(data.get("id") or ""))
    payload = json.dumps(data)
    _remember_chat(room, payload)
    await _push_to_all(room, payload)
    return web.json_response({"ok": True})


async def api_poll(request: web.Request) -> web.Response:
    room = _norm_room(request.match_info["room"])
    if not room:
        raise web.HTTPBadRequest()
    since = int(request.query.get("since", "0") or "0")
    out = []
    for payload in _history.get(room, []):
        try:
            d = json.loads(payload)
        except json.JSONDecodeError:
            continue
        if _is_chat_payload(d) and int(d.get("ts") or 0) > since:
            out.append(d)
    return web.json_response(
        {
            "messages": out,
            "typers": _get_typers(room),
            "displayName": _room_display_name(room),
            "now": int(time.time() * 1000),
        }
    )


async def api_room_meta_get(request: web.Request) -> web.Response:
    room = _norm_room(request.match_info["room"])
    if not room:
        raise web.HTTPBadRequest()
    return web.json_response({"ok": True, "displayName": _room_display_name(room)})


async def api_room_meta_post(request: web.Request) -> web.Response:
    room = _norm_room(request.match_info["room"])
    if not room:
        raise web.HTTPBadRequest()
    try:
        body = await request.json()
    except json.JSONDecodeError:
        raise web.HTTPBadRequest()
    name = _set_room_display_name(room, str(body.get("displayName") or ""))
    payload = json.dumps(
        {
            "type": "roomMeta",
            "displayName": name,
            "by": str(body.get("name") or "")[:40] or None,
        }
    )
    await _push_to_all(room, payload)
    return web.json_response({"ok": True, "displayName": name})


async def api_typing(request: web.Request) -> web.Response:
    room = _norm_room(request.match_info["room"])
    if not room:
        raise web.HTTPBadRequest()
    try:
        data = await request.json()
    except json.JSONDecodeError:
        raise web.HTTPBadRequest()
    if data.get("type") != "typing":
        raise web.HTTPBadRequest()
    uid = str(data.get("id") or "")
    name = str(data.get("name") or "Someone")
    _set_typing(room, uid, name)
    payload = json.dumps(data)
    await _push_to_all(room, payload)
    return web.json_response({"ok": True})


async def api_upload(request: web.Request) -> web.Response:
    room = _norm_room(request.match_info["room"])
    if not room:
        raise web.HTTPBadRequest()

    reader = await request.multipart()
    field = await reader.next()
    if field is None or field.name != "file":
        raise web.HTTPBadRequest(text="expected multipart field 'file'")

    raw_name = field.filename or "file"
    safe = re.sub(r"[^\w.\-]", "_", raw_name)[:120] or "file"
    dest_dir = UPLOADS / room
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_name = f"{uuid.uuid4().hex[:12]}_{safe}"
    dest = dest_dir / dest_name

    size = 0
    with dest.open("wb") as out:
        while True:
            chunk = await field.read_chunk()
            if not chunk:
                break
            size += len(chunk)
            if size > _MAX_UPLOAD:
                dest.unlink(missing_ok=True)
                raise web.HTTPRequestEntityTooLarge(
                    text="max 10 MB", body=b"max 10 MB"
                )
            out.write(chunk)

    mime = field.headers.get("Content-Type") or "application/octet-stream"
    url = f"/uploads/{room}/{dest_name}"
    return web.json_response(
        {"url": url, "fileName": raw_name, "mime": mime, "size": size}
    )


async def upload_serve(request: web.Request) -> web.FileResponse:
    room = _norm_room(request.match_info["room"])
    name = request.match_info["name"]
    if not room or not name or ".." in name or "/" in name:
        raise web.HTTPNotFound()
    base = (UPLOADS / room).resolve()
    path = (UPLOADS / room / name).resolve()
    if not str(path).startswith(str(base)) or not path.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(path)


def _detect_public_base_url() -> str | None:
    """Always the locked EcoLobby URL from ecolobby-brand.json."""
    return _locked_brand()["publicUrl"]


def _host_kind(url: str | None) -> str:
    if not url:
        return "local"
    host = url.lower()
    if "trycloudflare.com" in host:
        return "tunnel"
    if any(x in host for x in ("onrender.com", "fly.dev", "railway.app", "vercel.app")):
        return "permanent"
    return "custom"


def write_public_url_files(_url: str | None = None) -> None:
    brand = _locked_brand()
    url = brand["publicUrl"]
    (ROOT / "public-url.json").write_text(
        json.dumps(
            {
                "publicUrl": url,
                "name": brand["name"],
                "locked": True,
                "updated": int(time.time()),
            }
        ),
        encoding="utf-8",
    )
    (ROOT / "config.js").write_text(
        "// LOCKED — do not edit; change ecolobby-brand.json instead\n"
        f"window.CHAT_BRAND_NAME = '{brand['name']}';\n"
        f"window.CHAT_BRAND_DOMAIN = '{brand['domain']}';\n"
        f"window.CHAT_INVITE_BASE = '{url}';\n",
        encoding="utf-8",
    )
    (ROOT / "CURRENT_LINK.txt").write_text(
        f"EcoLobby — permanent link (locked, never changes)\n{url}\n",
        encoding="utf-8",
    )


def _live_public_meta() -> dict:
    official = _locked_brand()["publicUrl"]
    path = ROOT / "live-public-url.json"
    if not path.is_file():
        return {
            "officialPublicUrl": official,
            "livePublicUrl": None,
            "shareUrl": official,
            "officialReachable": False,
        }
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        live = str(data.get("livePublicUrl") or "").strip().rstrip("/") or None
        share = str(data.get("shareUrl") or live or official).strip().rstrip("/")
        reachable = bool(data.get("officialReachable"))
        return {
            "officialPublicUrl": official,
            "livePublicUrl": live,
            "shareUrl": share or official,
            "officialReachable": reachable,
        }
    except (OSError, json.JSONDecodeError, TypeError):
        return {
            "officialPublicUrl": official,
            "livePublicUrl": None,
            "shareUrl": official,
            "officialReachable": False,
        }


async def api_info(request: web.Request) -> web.Response:
    port = int(os.environ.get("PORT", "8080"))
    meta = _live_public_meta()
    public_url = meta["shareUrl"]
    if request.url.scheme in ("http", "https"):
        host = (request.host or "").lower()
        if "trycloudflare.com" not in host and "ecolobby" in host:
            public_url = f"{request.url.scheme}://{request.host}".rstrip("/")
            meta["officialReachable"] = "onrender.com" in host
        elif "trycloudflare.com" in host or "cfargotunnel.com" in host:
            public_url = f"{request.url.scheme}://{request.host}".rstrip("/")
    kind = _host_kind(public_url)
    return web.json_response(
        {
            "ok": True,
            "publicUrl": public_url,
            "officialPublicUrl": meta["officialPublicUrl"],
            "livePublicUrl": meta["livePublicUrl"],
            "shareUrl": public_url,
            "officialReachable": meta["officialReachable"],
            "localUrl": f"http://127.0.0.1:{port}",
            "permanent": kind == "permanent",
            "hostKind": kind,
        }
    )


async def api_health(_request: web.Request) -> web.Response:
    return web.json_response({"ok": True, "service": "ecolobby"})


@web.middleware
async def cors_middleware(request: web.Request, handler):
    if request.method == "OPTIONS":
        resp = web.Response(status=204)
    else:
        try:
            resp = await handler(request)
        except web.HTTPException as exc:
            resp = exc
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, DELETE, OPTIONS"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return resp


def _is_local_request(request: web.Request) -> bool:
    peer = request.remote or ""
    return peer in ("127.0.0.1", "::1", "::ffff:127.0.0.1")


def _record_client_error(entry: dict) -> None:
    global _recent_errors
    _recent_errors.append(entry)
    if len(_recent_errors) > 100:
        _recent_errors = _recent_errors[-100:]
    _ERROR_LOG.parent.mkdir(parents=True, exist_ok=True)
    with _ERROR_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


async def api_report_error(request: web.Request) -> web.Response:
    try:
        body = await request.json()
    except json.JSONDecodeError:
        return web.json_response({"ok": False}, status=400)

    message = str(body.get("message") or "unknown error")[:500]
    detail = str(body.get("detail") or "")[:2000]
    room = str(body.get("room") or "")[:40] or None
    user = str(body.get("user") or "")[:40] or None
    page = str(body.get("page") or "")[:300] or None
    kind = str(body.get("kind") or "client")[:40]

    dedup_key = f"{user}:{room}:{message}"
    now = time.time()
    if now - _error_dedup.get(dedup_key, 0) < 12:
        return web.json_response({"ok": True, "deduped": True})
    _error_dedup[dedup_key] = now

    entry = {
        "ts": now,
        "kind": kind,
        "message": message,
        "detail": detail,
        "room": room,
        "user": user,
        "page": page,
        "ua": (request.headers.get("User-Agent") or "")[:200],
    }
    _record_client_error(entry)
    return web.json_response({"ok": True})


async def api_errors_recent(request: web.Request) -> web.Response:
    if not _is_local_request(request):
        raise web.HTTPForbidden()
    return web.json_response({"errors": list(reversed(_recent_errors[-30:]))})


def _ai_configured() -> bool:
    return bool(os.environ.get("OPENAI_API_KEY", "").strip())


def _sanitize_ai_messages(raw: list) -> list[dict[str, str]]:
    allowed = {"user", "assistant"}
    out: list[dict[str, str]] = []
    for item in raw[-_AI_MAX_MESSAGES:]:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "").strip().lower()
        if role not in allowed:
            continue
        content = str(item.get("content") or "").strip()
        if not content:
            continue
        if len(content) > _AI_MAX_CHARS:
            content = content[:_AI_MAX_CHARS]
        out.append({"role": role, "content": content})
    return out


async def api_ai_chat(request: web.Request) -> web.Response:
    try:
        body = await request.json()
    except json.JSONDecodeError:
        return web.json_response({"error": "Invalid JSON"}, status=400)

    messages = _sanitize_ai_messages(body.get("messages") or [])
    if not messages or messages[-1]["role"] != "user":
        return web.json_response({"error": "Last message must be from user"}, status=400)

    user_name = str(body.get("userName") or "").strip()[:40]
    bot_name = str(body.get("botName") or "").strip()[:40]

    if not _ai_configured():
        reply = _local_ai_reply(messages[-1]["content"], user_name, bot_name)
        return web.json_response({"reply": reply, "mode": "local"})

    system = _AI_SYSTEM
    if user_name or bot_name:
        extra = []
        if user_name:
            extra.append(f"The user's name is {user_name}.")
        if bot_name and bot_name != "AI Assistant":
            extra.append(f"Your name is {bot_name}.")
        system = system + " " + " ".join(extra)
    api_messages = [{"role": "system", "content": system}, *messages]
    base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
    url = f"{base}/chat/completions"
    payload = {
        "model": model,
        "messages": api_messages,
        "max_tokens": min(int(os.environ.get("OPENAI_MAX_TOKENS", "800")), 2000),
        "temperature": 0.7,
    }
    headers = {
        "Authorization": f"Bearer {os.environ['OPENAI_API_KEY'].strip()}",
        "Content-Type": "application/json",
    }

    try:
        timeout = aiohttp.ClientTimeout(total=90)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(url, json=payload, headers=headers) as resp:
                data = await resp.json(content_type=None)
                if resp.status >= 400:
                    err = data.get("error", {}) if isinstance(data, dict) else {}
                    msg = err.get("message") if isinstance(err, dict) else str(data)
                    return web.json_response(
                        {"error": msg or f"AI request failed ({resp.status})"},
                        status=502,
                    )
                choices = data.get("choices") if isinstance(data, dict) else None
                if not choices:
                    return web.json_response({"error": "Empty AI response"}, status=502)
                reply = (
                    choices[0].get("message", {}).get("content") or ""
                ).strip()
                if not reply:
                    return web.json_response({"error": "Empty AI response"}, status=502)
                return web.json_response({"reply": reply, "mode": "openai"})
    except aiohttp.ClientError as e:
        return web.json_response({"error": f"Could not reach AI service: {e}"}, status=502)
    except (TimeoutError, aiohttp.ServerTimeoutError):
        return web.json_response({"error": "AI request timed out"}, status=504)


_AI_PROFILES_PATH = ROOT / "ai-profiles.json"
_ai_profiles: dict[str, dict] = {}


def _load_ai_profiles() -> None:
    global _ai_profiles
    if not _AI_PROFILES_PATH.is_file():
        _ai_profiles = {}
        return
    try:
        _ai_profiles = json.loads(_AI_PROFILES_PATH.read_text(encoding="utf-8"))
        if not isinstance(_ai_profiles, dict):
            _ai_profiles = {}
    except (json.JSONDecodeError, OSError):
        _ai_profiles = {}


def _save_ai_profiles() -> None:
    _AI_PROFILES_PATH.write_text(
        json.dumps(_ai_profiles, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _profile_id(raw: str) -> str | None:
    pid = re.sub(r"[^a-zA-Z0-9_-]", "", str(raw or ""))[:64]
    return pid if len(pid) >= 4 else None


def _find_profile(device_id: str | None, chat_name: str | None) -> dict | None:
    if device_id and device_id in _ai_profiles:
        return _ai_profiles[device_id]
    key = str(chat_name or "").strip().lower()[:40]
    if not key:
        return None
    for prof in _ai_profiles.values():
        if str(prof.get("chatName") or "").strip().lower() == key:
            return prof
    return None


async def api_ai_profile_get(request: web.Request) -> web.Response:
    device_id = _profile_id(request.query.get("id"))
    chat_name = str(request.query.get("chatName") or "").strip()[:40]
    prof = _find_profile(device_id, chat_name)
    if not prof:
        return web.json_response({"ok": True, "found": False})
    return web.json_response(
        {
            "ok": True,
            "found": True,
            "botName": prof.get("botName") or "",
            "userName": prof.get("userName") or "",
            "introDone": bool(prof.get("introDone")),
        }
    )


async def api_ai_profile_save(request: web.Request) -> web.Response:
    try:
        body = await request.json()
    except json.JSONDecodeError:
        return web.json_response({"ok": False}, status=400)
    device_id = _profile_id(body.get("id"))
    if not device_id:
        return web.json_response({"ok": False, "error": "id required"}, status=400)
    prof = _ai_profiles.get(device_id, {})
    if "botName" in body:
        prof["botName"] = str(body.get("botName") or "")[:40]
    if "userName" in body:
        prof["userName"] = str(body.get("userName") or "")[:40]
    if "introDone" in body:
        prof["introDone"] = bool(body.get("introDone"))
    if body.get("chatName"):
        prof["chatName"] = str(body.get("chatName") or "")[:40]
    _ai_profiles[device_id] = prof
    _save_ai_profiles()
    return web.json_response({"ok": True})


async def api_ai_profile_delete(request: web.Request) -> web.Response:
    device_id = _profile_id(request.query.get("id"))
    if device_id and device_id in _ai_profiles:
        del _ai_profiles[device_id]
        _save_ai_profiles()
    return web.json_response({"ok": True})


async def api_ai_roast(request: web.Request) -> web.Response:
    try:
        body = await request.json()
    except json.JSONDecodeError:
        return web.json_response({"error": "Invalid JSON"}, status=400)

    user_roast = str(body.get("userRoast") or "").strip()
    if not user_roast:
        return web.json_response({"error": "userRoast required"}, status=400)
    if len(user_roast) > 300:
        user_roast = user_roast[:300]

    round_num = max(1, min(int(body.get("roundNum") or 1), 20))
    previous_roasts = [
        str(r).strip()[:300]
        for r in (body.get("previousRoasts") or [])
        if str(r).strip()
    ][-10:]
    previous_replies = [
        str(r).strip()[:500]
        for r in (body.get("previousReplies") or [])
        if str(r).strip()
    ][-10:]

    if not _ai_configured():
        result = _local_roast_reply(
            user_roast, round_num, previous_roasts, previous_replies
        )
        return web.json_response({**result, "mode": "local"})

    api_messages = [
        {"role": "system", "content": _ROAST_SYSTEM},
        {
            "role": "user",
            "content": _build_roast_prompt(
                user_roast, round_num, previous_roasts, previous_replies
            ),
        },
    ]
    base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
    url = f"{base}/chat/completions"
    repeat_count = _roast_repeat_count(user_roast, previous_roasts)
    payload: dict = {
        "model": model,
        "messages": api_messages,
        "max_tokens": 450,
        "temperature": min(0.95, 0.82 + repeat_count * 0.06 + round_num * 0.02),
        "presence_penalty": 0.35,
        "frequency_penalty": 0.4,
    }
    if "gpt-4" in model or "gpt-3.5" in model or "o1" not in model:
        payload["response_format"] = {"type": "json_object"}
    headers = {
        "Authorization": f"Bearer {os.environ['OPENAI_API_KEY'].strip()}",
        "Content-Type": "application/json",
    }

    try:
        timeout = aiohttp.ClientTimeout(total=60)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(url, json=payload, headers=headers) as resp:
                data = await resp.json(content_type=None)
                if resp.status >= 400:
                    err = data.get("error", {}) if isinstance(data, dict) else {}
                    msg = err.get("message") if isinstance(err, dict) else str(data)
                    return web.json_response(
                        {"error": msg or f"AI request failed ({resp.status})"},
                        status=502,
                    )
                choices = data.get("choices") if isinstance(data, dict) else None
                if not choices:
                    return web.json_response({"error": "Empty AI response"}, status=502)
                raw = (choices[0].get("message", {}).get("content") or "").strip()
                parsed = _parse_roast_json(raw)
                if not parsed:
                    return web.json_response(
                        {"error": "Could not parse roast response"},
                        status=502,
                    )
                parsed = _balance_roast_result(
                    user_roast, parsed, previous_roasts
                )
                return web.json_response({**parsed, "mode": "openai"})
    except aiohttp.ClientError as e:
        return web.json_response({"error": f"Could not reach AI service: {e}"}, status=502)
    except (TimeoutError, aiohttp.ServerTimeoutError):
        return web.json_response({"error": "AI request timed out"}, status=504)


async def api_ai_status(_request: web.Request) -> web.Response:
    has_key = _ai_configured()
    return web.json_response(
        {
            "configured": True,
            "mode": "openai" if has_key else "local",
            "openai": has_key,
        }
    )


_NO_CACHE = {"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0", "Pragma": "no-cache"}


async def index_handler(_request: web.Request) -> web.FileResponse:
    return web.FileResponse(ROOT / "index.html", headers=_NO_CACHE)


async def street_racer_handler(_request: web.Request) -> web.FileResponse:
    path = ROOT / "street_racer.html"
    if not path.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(path, headers=_NO_CACHE)


async def meme_soundboard_handler(_request: web.Request) -> web.FileResponse:
    path = ROOT / "meme_soundboard.html"
    if not path.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(path, headers=_NO_CACHE)


async def roast_battle_handler(_request: web.Request) -> web.FileResponse:
    path = ROOT / "roast_battle_v3.html"
    if not path.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(path, headers=_NO_CACHE)


SOUNDS = ROOT / "sounds"


async def sound_serve(request: web.Request) -> web.FileResponse:
    name = request.match_info["name"]
    if not name or ".." in name or "/" in name or "\\" in name:
        raise web.HTTPNotFound()
    base = SOUNDS.resolve()
    path = (SOUNDS / name).resolve()
    if not str(path).startswith(str(base)) or not path.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(path)


_STATIC_FILES = frozenset({
    "config.js",
    "logo.png",
    "street_racer.html",
    "meme_soundboard.html",
    "roast_battle_v3.html",
})


async def file_handler(request: web.Request) -> web.FileResponse:
    rel = request.match_info["path"]
    if rel.startswith("api/") or rel.startswith("uploads/"):
        raise web.HTTPNotFound()
    if rel not in _STATIC_FILES:
        raise web.HTTPNotFound()
    target = (ROOT / rel).resolve()
    if not target.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(target)


def main() -> None:
    _load_dotenv()
    _load_ai_profiles()
    _load_room_meta()
    _load_history()
    UPLOADS.mkdir(parents=True, exist_ok=True)
    permanent = _detect_public_base_url()
    if permanent:
        write_public_url_files(permanent)
        print(f"Permanent URL → {permanent}")
    port = int(os.environ.get("PORT", "8080"))
    app = web.Application(client_max_size=_MAX_UPLOAD + 1024, middlewares=[cors_middleware])
    app.router.add_get("/ws", ws_handler)
    app.router.add_get("/api/health", api_health)
    app.router.add_get("/api/info", api_info)
    app.router.add_get("/api/ai/status", api_ai_status)
    app.router.add_get("/api/ai/profile", api_ai_profile_get)
    app.router.add_post("/api/ai/profile", api_ai_profile_save)
    app.router.add_delete("/api/ai/profile", api_ai_profile_delete)
    app.router.add_post("/api/ai/chat", api_ai_chat)
    app.router.add_post("/api/ai/roast", api_ai_roast)
    app.router.add_post("/api/report-error", api_report_error)
    app.router.add_get("/api/errors/recent", api_errors_recent)
    app.router.add_post("/api/room/{room}/send", api_send)
    app.router.add_post("/api/room/{room}/typing", api_typing)
    app.router.add_get("/api/room/{room}/poll", api_poll)
    app.router.add_get("/api/room/{room}/meta", api_room_meta_get)
    app.router.add_post("/api/room/{room}/meta", api_room_meta_post)
    app.router.add_post("/api/room/{room}/upload", api_upload)
    app.router.add_get("/uploads/{room}/{name}", upload_serve)
    app.router.add_get("/sounds/{name}", sound_serve)
    app.router.add_get("/", index_handler)
    app.router.add_get("/street_racer.html", street_racer_handler)
    app.router.add_get("/meme_soundboard.html", meme_soundboard_handler)
    app.router.add_get("/roast_battle_v3.html", roast_battle_handler)
    app.router.add_get("/{path}", file_handler)
    print(f"EcoLobby → http://127.0.0.1:{port}")
    if _ai_configured():
        print("AI assistant: enabled")
    else:
        print("AI assistant: off (set OPENAI_API_KEY in .env to enable)")
    web.run_app(app, host="0.0.0.0", port=port, print=None)


if __name__ == "__main__":
    main()
