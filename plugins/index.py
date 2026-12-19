import asyncio, datetime, html, re, time
from pyrogram import Client, filters
import config as C, core as K
from core import CFG, S, SET

async def _db(_, __, m): return bool(CFG["files"]["db"]) and m.chat.id == CFG["files"]["db"]
dbchat = filters.create(_db)
MEDIA = filters.photo | filters.document | filters.video | filters.audio | filters.voice | filters.animation | filters.video_note
SEPR = r"\s*(?:to|-|–|—)\s*"
HDR = re.compile(r"^(.+?)\s+(?:ep|episode)\.?\s*(\d+(?:" + SEPR + r"\d+)?)\s*$", re.I)

def make_file_label(story_name: str, label: str, idx: int, orig_name: str | None) -> str:
    ext = ""
    if orig_name and "." in orig_name:
        ext = "." + orig_name.rsplit(".", 1)[-1].lower()
    safe_story = re.sub(r'[\\/:*?"<>|]+', "", story_name).strip()
    safe_label = re.sub(r"\s+", "_", label.strip())
    return f"{safe_story}_{safe_label}_{idx:02d}{ext}"

async def tell(text, code=None):
    kw = {"reply_markup": {"inline_keyboard": [[{"text": "📢 Send Notification", "callback_data": "nf:" + code},
                                                {"text": "📖 Story Menu", "callback_data": "m:" + code}]]}} if code else {}
    await K.tg("sendMessage", chat_id=C.OWNER_ID, text=text, parse_mode="HTML", **kw)

async def collect(lo, hi):
    """ids of all files posted between the two messages; waits until no new file has arrived for ~2.5 s (max 40 s)"""
    last, calm = -1, 0
    for _ in range(80):
        n = await K.IDX.count_documents({"_id": {"$gt": lo, "$lt": hi}})
        calm = calm + 1 if n == last else 0
        if calm >= 5: break
        last = n; await asyncio.sleep(0.5)
    cursor = K.IDX.find({"_id": {"$gt": lo, "$lt": hi}}, {"_id": 1, "name": 1}).sort("_id", 1)
    docs = [x async for x in cursor]
    return [x["_id"] for x in docs], {x["_id"]: x.get("name") for x in docs}

async def finish(end_id):
    x = await SET.find_one_and_update({"_id": "idx", "v.code": {"$exists": True}}, {"$set": {"v": None}})
    if not x: return
    v = x["v"]; s = await S.find_one({"_id": v["code"]})
    if not s: return
    files, orig_names = await collect(v["hid"], end_id)
    if not files: return await tell(f"⚠️ {html.escape(v['label'])}: koi file nahi mili, button nahi bana.")

    renamed = {
        mid: make_file_label(s["name"], v["label"], i + 1, orig_names.get(mid))
        for i, mid in enumerate(files)
    }

    for b in s["buttons"]:
        if b["t"].lower() == v["label"].lower() and "f" in b:
            b["f"] = sorted(set(b["f"]) | set(files))
            b.setdefault("names", {}).update(renamed)
            break
    else:
        s["buttons"].append({"t": v["label"], "f": files, "names": renamed})

    nums = [int(n) for n in re.findall(r"\d+", v["label"])]
    rel = max(s["released"], max(nums)) if nums and s["status"] != "completed" else s["released"]
    await S.update_one(
        {"_id": s["_id"]},
        {"$set": {"buttons": s["buttons"], "released": rel, "total": max(s["total"], rel), "updated": time.time()}},
    )
    K.bust(); K.touch(s["_id"])
    await tell(f"✅ <b>{html.escape(s['name'])}</b> — {html.escape(v['label'])} ({len(files)} file) add ho gaya.", s["_id"])

@Client.on_message(filters.channel & dbchat & filters.text)
async def idx_text(c, m):
    t = m.text.strip(); low = t.lower()
    if low in ("done", "/done"): return await finish(m.id)
    if low in ("cancel", "/cancel"):
        await SET.update_one({"_id": "idx"}, {"$set": {"v": None}}, upsert=True); return await tell("❌ Index session cancel ho gaya.")
    h = HDR.match(t)
    if not h: return
    await finish(m.id)
    name, rng = h.group(1).strip(" -–—:|"), re.sub(SEPR, " to ", h.group(2), flags=re.I)
    code = next((k for k, v in (await K.names()).items() if v.casefold() == name.casefold()), None)
    if not code:
        r = await K.find(name, 1, 85); code = r[0][2] if r else None
    if not code: return await tell(f"❌ <b>{html.escape(name)}</b> naam ki story nahi mili. Pehle bot me Add Story karo (⏭ Skip ke saath).")
    await SET.update_one({"_id": "idx"}, {"$set": {"v": {"code": code, "label": "EP " + rng, "hid": m.id}}}, upsert=True)
    await tell(f"📥 Index shuru: <b>{html.escape(name)}</b> — EP {rng}\nAb files bhejo (ek saath ya ek-ek karke), phir <code>done</code> likho.")

@Client.on_message(filters.channel & dbchat & MEDIA)
async def idx_media(c, m):
    media = m.document or m.video or m.audio or m.animation
    orig_name = getattr(media, "file_name", None) if media else None
    await K.IDX.update_one(
        {"_id": m.id},
        {"$setOnInsert": {"at": datetime.datetime.utcnow(), "name": orig_name}},
        upsert=True,
    )
