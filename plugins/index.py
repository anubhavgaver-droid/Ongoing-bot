import asyncio, html, re, time
from pyrogram import Client, filters
import config as C, core as K
from core import CFG, S, SET

# The DB channel doubles as the INDEX channel:
#   "Story Name EP 1 to 10"  -> starts a part       (files sent next are collected)
#   files ...                -> added to that part
#   "done"                   -> the button is created on the story automatically
async def _db(_, __, m): return bool(CFG["files"]["db"]) and m.chat.id == CFG["files"]["db"]
dbchat = filters.create(_db)
MEDIA = filters.photo | filters.document | filters.video | filters.audio | filters.voice | filters.animation | filters.video_note
SEPR = r"\s*(?:to|-|–|—)\s*"
HDR = re.compile(r"^(.+?)\s+(?:ep|episode)\.?\s*(\d+(?:" + SEPR + r"\d+)?)\s*$", re.I)

async def tell(text, code=None):
    kw = {"reply_markup": {"inline_keyboard": [[{"text": "📢 Send Notification", "callback_data": "nf:" + code},
                                                {"text": "📖 Story Menu", "callback_data": "m:" + code}]]}} if code else {}
    await K.tg("sendMessage", chat_id=C.OWNER_ID, text=text, parse_mode="HTML", **kw)

async def finish():
    x = await SET.find_one_and_update({"_id": "idx", "v.code": {"$exists": True}}, {"$set": {"v": None}})   # takes the open session
    if not x: return
    v = x["v"]; files = sorted(set(v["files"])); s = await S.find_one({"_id": v["code"]})
    if not s: return
    if not files: return await tell(f"⚠️ {html.escape(v['label'])}: koi file nahi mili, button nahi bana.")
    for b in s["buttons"]:
        if b["t"].lower() == v["label"].lower() and "f" in b: b["f"] = sorted(set(b["f"]) | set(files)); break
    else: s["buttons"].append({"t": v["label"], "f": files})
    nums = [int(n) for n in re.findall(r"\d+", v["label"])]
    rel = max(s["released"], max(nums)) if nums and s["status"] != "completed" else s["released"]
    await S.update_one({"_id": s["_id"]}, {"$set": {"buttons": s["buttons"], "released": rel, "total": max(s["total"], rel), "updated": time.time()}})
    K.bust(); K.touch(s["_id"])
    await tell(f"✅ <b>{html.escape(s['name'])}</b> — {html.escape(v['label'])} ({len(files)} file) add ho gaya.", s["_id"])

@Client.on_message(filters.channel & dbchat & filters.text)
async def idx_text(c, m):
    t = m.text.strip(); low = t.lower()
    if low in ("done", "/done"):
        await asyncio.sleep(2)                                   # let files still being processed arrive
        return await finish()
    if low in ("cancel", "/cancel"):
        await SET.update_one({"_id": "idx"}, {"$set": {"v": None}}, upsert=True); return await tell("❌ Index session cancel ho gaya.")
    h = HDR.match(t)
    if not h: return
    await finish()                                               # forgot "done"? the previous part is saved first
    name, rng = h.group(1).strip(), re.sub(SEPR, " to ", h.group(2), flags=re.I)
    code = next((k for k, v in (await K.names()).items() if v.casefold() == name.casefold()), None)
    if not code:
        r = await K.find(name, 1, 85); code = r[0][2] if r else None
    if not code: return await tell(f"❌ <b>{html.escape(name)}</b> naam ki story nahi mili. Pehle bot me Add Story karo (⏭ Skip ke saath).")
    await SET.update_one({"_id": "idx"}, {"$set": {"v": {"code": code, "label": "EP " + rng, "files": []}}}, upsert=True)
    await tell(f"📥 Index shuru: <b>{html.escape(name)}</b> — EP {rng}\nAb files bhejo, phir <code>done</code> likho.")

@Client.on_message(filters.channel & dbchat & MEDIA)
async def idx_media(c, m):
    await SET.update_one({"_id": "idx", "v.code": {"$exists": True}}, {"$push": {"v.files": m.id}})
