import asyncio
import datetime
import html
import re
import time
from pyrogram import Client, filters
import config as C
import core as K
from core import CFG, S, SET

# The DB channel doubles as the INDEX channel:
#   "Story Name EP 1 to 10"  -> starts a part
#   files ...                -> sent together or one by one, any order of arrival
#   "done"                   -> the button is created on the story automatically
async def _db(_, __, m):
    return bool(CFG["files"]["db"]) and m.chat.id == CFG["files"]["db"]

dbchat = filters.create(_db)
MEDIA = (
    filters.photo
    | filters.document
    | filters.video
    | filters.audio
    | filters.voice
    | filters.animation
    | filters.video_note
)
SEPR = r"\s*(?:to|-|–|—)\s*"
HDR = re.compile(r"^(.+?)\s+(?:ep|episode)\.?\s*(\d+(?:" + SEPR + r"\d+)?)\s*$", re.I)

def _safe_str_map(raw):
    if not isinstance(raw, dict):
        return {}
    return {str(k): v for k, v in raw.items() if v is not None}

def make_file_label(story_name: str, label: str, idx: int, orig_name: str | None) -> str:
    ext = ""
    if orig_name and "." in orig_name:
        ext = "." + orig_name.rsplit(".", 1)[-1].lower()
    safe_story = re.sub(r'[\\/:*?"<>|]+', "", story_name).strip()
    safe_label = re.sub(r"\s+", "_", label.strip())
    return f"{safe_story}_{safe_label}_{idx:02d}{ext}"

async def tell(text, code=None):
    kw = (
        {
            "reply_markup": {
                "inline_keyboard": [[
                    {"text": "📢 Send Notification", "callback_data": "nf:" + code},
                    {"text": "📖 Story Menu", "callback_data": "m:" + code},
                ]]
            }
        }
        if code
        else {}
    )
    await K.tg("sendMessage", chat_id=C.OWNER_ID, text=text, parse_mode="HTML", **kw)

async def collect(lo, hi):
    """IDs and original names of files posted between lo and hi; waits for ~2.5 s calm (max 40 s)."""
    last, calm = -1, 0
    for _ in range(80):
        n = await K.IDX.count_documents({"_id": {"$gt": lo, "$lt": hi}})
        calm = calm + 1 if n == last else 0
        if calm >= 5:
            break
        last = n
        await asyncio.sleep(0.5)

    cursor = K.IDX.find({"_id": {"$gt": lo, "$lt": hi}}, {"_id": 1, "name": 1}).sort("_id", 1)
    docs = [x async for x in cursor]
    ids = [x["_id"] for x in docs]
    names = {str(x["_id"]): x.get("name") for x in docs}
    return ids, names

async def finish(end_id):
    x = await SET.find_one_and_update(
        {"_id": "idx", "v.code": {"$exists": True}},
        {"$set": {"v": None}},
    )
    if not x:
        return
    v = x.get("v") or {}
    code = v.get("code")
    if not code:
        return

    s = await S.find_one({"_id": code})
    if not s:
        return

    files, orig_names = await collect(v["hid"], end_id)
    if not files:
        return await tell(f"⚠️ {html.escape(v['label'])}: koi file nahi mili, button nahi bana.")

    renamed = {
        str(mid): make_file_label(s["name"], v["label"], i + 1, orig_names.get(str(mid)))
        for i, mid in enumerate(files)
    }

    buttons = list(s.get("buttons") or [])
    matched = False
    for b in buttons:
        b_names = _safe_str_map(b.get("names"))
        if b.get("t", "").lower() == v["label"].lower() and "f" in b:
            merged_ids = sorted(set(b.get("f") or []) | set(files))
            b_names.update(renamed)
            b["f"] = merged_ids
            b["names"] = b_names
            matched = True
            break

    if not matched:
        buttons.append({"t": v["label"], "f": files, "names": renamed})

    # Normalize any legacy non-string keys across all buttons before writing.
    for b in buttons:
        if "names" in b:
            b["names"] = _safe_str_map(b["names"])

    nums = [int(n) for n in re.findall(r"\d+", v["label"])]
    cur_rel = s.get("released", 0) or 0
    cur_tot = s.get("total", 0) or 0
    status = s.get("status")
    rel = max(cur_rel, max(nums)) if nums and status != "completed" else cur_rel
    tot = max(cur_tot, rel)

    await S.update_one(
        {"_id": s["_id"]},
        {
            "$set": {
                "buttons": buttons,
                "released": rel,
                "total": tot,
                "updated": time.time(),
            }
        },
    )
    K.bust()
    K.touch(s["_id"])
    await tell(
        f"✅ <b>{html.escape(s['name'])}</b> — {html.escape(v['label'])} ({len(files)} file) add ho gaya.",
        s["_id"],
    )

@Client.on_message(filters.channel & dbchat & filters.text)
async def idx_text(c, m):
    t = m.text.strip()
    low = t.lower()
    if low in ("done", "/done"):
        return await finish(m.id)
    if low in ("cancel", "/cancel"):
        await SET.update_one({"_id": "idx"}, {"$set": {"v": None}}, upsert=True)
        return await tell("❌ Index session cancel ho gaya.")

    h = HDR.match(t)
    if not h:
        return

    await finish(m.id)
    name = h.group(1).strip(" -–—:|")
    rng = re.sub(SEPR, " to ", h.group(2), flags=re.I)
    names_map = await K.names()
    code = next((k for k, val in names_map.items() if val.casefold() == name.casefold()), None)
    if not code:
        r = await K.find(name, 1, 85)
        code = r[0][2] if r else None
    if not code:
        return await tell(
            f"❌ <b>{html.escape(name)}</b> naam ki story nahi mili. Pehle bot me Add Story karo (⏭ Skip ke saath)."
        )

    await SET.update_one(
        {"_id": "idx"},
        {"$set": {"v": {"code": code, "label": "EP " + rng, "hid": m.id}}},
        upsert=True,
    )
    await tell(
        f"📥 Index shuru: <b>{html.escape(name)}</b> — EP {rng}\n"
        "Ab files bhejo (ek saath ya ek-ek karke), phir <code>done</code> likho."
    )

@Client.on_message(filters.channel & dbchat & MEDIA)
async def idx_media(c, m):
    media = m.document or m.video or m.audio or m.animation
    orig_name = getattr(media, "file_name", None) if media else None
    await K.IDX.update_one(
        {"_id": m.id},
        {"$setOnInsert": {"at": datetime.datetime.now(datetime.timezone.utc), "name": orig_name}},
        upsert=True,
    )
