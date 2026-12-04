import asyncio, datetime, time
from pyrogram import Client, filters
from pyrogram.enums import ParseMode
import config as C, core as K
from core import B, IK, S, U, CFG, rid

async def needs_ad(uid):
    a = CFG["ads"]
    if not (a["on"] and a["zone"]): return False
    u = await U.find_one({"_id": uid}) or {}; c = u.get("lc", 0); m = a["mode"]
    if m == "some": return c % max(a["n"], 1) == 0          # ad on link 1, then again after every N links
    if m == "alt": return c % 2 == 0                         # ad, no ad, ad, no ad ...
    if m == "time": return time.time() > u.get("free", 0)    # free until the timer runs out
    return True                                              # every link

async def request(uid, code, idx):
    s = await S.find_one({"_id": code})
    if not s or idx >= len(s["buttons"]) or "f" not in s["buttons"][idx]:
        return await K.bot.send_message(uid, "❌ File nahi mili.")
    if await needs_ad(uid): return await ask_verify(uid, code, idx)
    await deliver(uid, code, idx)

async def ask_verify(uid, code, idx):
    tok = rid() + rid()
    await K.VER.insert_one({"_id": tok, "uid": uid, "code": code, "idx": idx, "steps": CFG["ads"]["steps"],
                            "t": time.time(), "ok": False, "used": False, "at": datetime.datetime.utcnow()})
    m = await K.bot.send_message(uid, "🔐 <b>Verification Required</b>\n\nWatch a short ad to unlock your file.",
                                 parse_mode=ParseMode.HTML,
                                 reply_markup=IK([[B("✅ Verify Now", w=f"{C.BASE_URL}/ad?t={tok}")]]))
    await K.schedule_after(uid, m.id, 600)
    K.PENDING[uid] = time.time() + 180

async def deliver(uid, code, idx):
    K.PENDING.pop(uid, None)
    s = await S.find_one({"_id": code}); f = CFG["files"]
    if not f["db"]: return await K.bot.send_message(uid, "❌ DB channel set nahi hai. Admin se contact karo.")
    ids = []
    for mid in s["buttons"][idx]["f"]:
        for _ in range(2):
            r = await K.tg("copyMessage", chat_id=uid, from_chat_id=f["db"], message_id=mid, protect_content=f["protect"])
            if r.get("error_code") == 429: await asyncio.sleep(r.get("parameters", {}).get("retry_after", 3)); continue
            break
        if r.get("ok"): ids.append(r["result"]["message_id"])
    if not ids: return await K.bot.send_message(uid, "❌ File bhejne me dikkat aayi, thodi der baad try karo.")
    await U.update_one({"_id": uid}, {"$inc": {"lc": 1}}, upsert=True)
    await K.ST.update_one({"_id": time.strftime("%Y-%m-%d")}, {"$inc": {"opens": 1}}, upsert=True)
    if f["ttl"]:
        n = await K.bot.send_message(uid, f"⏳ <b>Ye file(s) {f['ttl']:g} minute baad delete ho jayengi.</b>\nIsse pehle save/forward kar lo.",
                                     parse_mode=ParseMode.HTML)
        for mid in ids + [n.id]: await K.schedule_after(uid, mid, f["ttl"] * 60)
    await K.log(f"#file_open\n👤 {uid}\n📖 {s['name']} — {s['buttons'][idx]['t']}\n📁 {len(ids)} file(s)")

@Client.on_callback_query(filters.regex(r"^(gf|dl):"))
async def cb(c, q):
    d, uid = q.data, q.from_user.id
    if d.startswith("gf:"):
        _, code, i = d.split(":"); await q.answer(); return await request(uid, code, int(i))
    t = await K.VER.find_one({"_id": d[3:]})
    if not t or t["uid"] != uid or not t["ok"]: return await q.answer("Verification pending ya expire ho gaya", show_alert=True)
    if t["used"]: return await q.answer("Ye button use ho chuka hai. File ke liye episode button dobara dabao.", show_alert=True)
    await K.VER.update_one({"_id": t["_id"]}, {"$set": {"used": True}})
    await q.answer("📥 Bhej raha hoon…")
    try: await q.message.delete()
    except Exception: pass
    await deliver(uid, t["code"], t["idx"])
