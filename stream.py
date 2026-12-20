"""Premium streaming: finds playable files in the DB channel, hands out player tokens and serves the bytes with HTTP Range support."""
import datetime, re, secrets, time
import config as C, core as K

CH = 1024 * 1024                  # Pyrogram's stream_media works in 1 MiB chunks
_msg, _info, _ok = {}, {}, {}     # message cache, media-info cache, token-check cache

async def media_msg(mid):
    x = _msg.get(mid)
    if x and time.time() - x[0] < 1800: return x[1]
    m = await K.bot.get_messages(K.CFG["files"]["db"], mid)
    if not m or getattr(m, "empty", False): return None
    if len(_msg) > 400: _msg.pop(next(iter(_msg)))
    _msg[mid] = (time.time(), m)
    return m

def info_of(m):
    """what the player needs to know about a file, or None when it is not audio / video"""
    for attr, kind, mime in (("audio", "audio", "audio/mpeg"), ("voice", "audio", "audio/ogg"), ("video", "video", "video/mp4"),
                             ("animation", "video", "video/mp4"), ("video_note", "video", "video/mp4")):
        o = getattr(m, attr, None)
        if o:
            return {"kind": kind, "mime": getattr(o, "mime_type", None) or mime, "size": o.file_size or 0, "dur": getattr(o, "duration", 0) or 0,
                    "name": getattr(o, "title", None) or getattr(o, "file_name", None) or ""}
    d = getattr(m, "document", None)
    if d and (d.mime_type or "").startswith(("audio/", "video/")):
        return {"kind": d.mime_type.split("/")[0], "mime": d.mime_type, "size": d.file_size or 0, "dur": 0, "name": d.file_name or ""}

async def media_info(mid):
    if mid in _info: return _info[mid]
    try: m = await media_msg(mid)
    except Exception: return None          # temporary problem: do not cache it
    i = info_of(m) if m else None
    _info[mid] = i
    return i

async def make_token(uid, code, idx, mids, life):
    tok = secrets.token_urlsafe(12)
    await K.STR.insert_one({"_id": tok, "uid": uid, "code": code, "idx": idx, "items": mids, "exp": time.time() + life,
                            "at": datetime.datetime.utcnow()})
    return tok

async def check(tok):
    """the token's record while it is valid AND the owner still has active premium with the streaming perk, else None"""
    x = _ok.get(tok)
    if x and time.time() - x[0] < 30: return x[1]
    d = await K.STR.find_one({"_id": tok}) if tok else None
    good = bool(d) and d["exp"] > time.time() and await K.perk(d["uid"], "stream")
    if len(_ok) > 2000: _ok.clear()
    _ok[tok] = (time.time(), d if good else None)
    return d if good else None

def parse_range(header, size):
    """'bytes=a-b' -> (start, end, partial); raises ValueError when it cannot be satisfied"""
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", header or "")
    if not m or not size: return 0, max(size - 1, 0), False
    a, b = m.groups()
    if a == "": start, end = max(0, size - int(b or 0)), size - 1          # last N bytes
    else: start, end = int(a), (int(b) if b else size - 1)
    end = min(end, size - 1)
    if start > end: raise ValueError("unsatisfiable")
    return start, end, True
