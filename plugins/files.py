import asyncio, datetime, html, json, logging, time
from pyrogram import Client, filters
from pyrogram.enums import ParseMode
import config as C, core as K
from core import B, IK, S, U, CFG, rid

H = ParseMode.HTML
MIN_SECS = 8        # coming back from the shortener faster than this = link was skipped
HOLD = 3600         # one verification attempt (all steps) stays valid for 1 hour
V = lambda: CFG["verify"]

# ---------------- shortener ----------------
async def shorten(url):
    v = V(); dom = v["domain"].replace("https://", "").replace("http://", "").strip("/")
    try: txt = await K.http_get(f"https://{dom}/api", {"api": v["key"], "url": url})
    except Exception: logging.exception("shorten"); return None
    try:
        j = json.loads(txt)
        if isinstance(j, dict):
            if str(j.get("status", "success")).lower() in ("error", "fail", "failed"): return None
            for k in ("shortenedUrl", "shortened_url", "short_url", "shortUrl", "result_url"):
                if j.get(k): return str(j[k])
            return None
    except ValueError: pass
    t = txt.strip()
    return t if t.startswith("http") else None

# ---------------- verification ----------------
async def needs_verify(uid):
    v = V()
    if not (v["on"] and v["domain"] and v["key"]): return False
    u = await U.find_one({"_id": uid}) or {}
    return time.time() > u.get("vuntil", 0)              # verified users are free until this time

async def request(uid, code, idx):
    s = await S.find_one({"_id": code})
    if not s or idx >= len(s["buttons"]): return await K.bot.send_message(uid, "❌ File nahi mili.")
    if "f" in s["buttons"][idx] and await needs_verify(uid): return await ask_verify(uid, code, idx)
    await deliver(uid, code, idx)

async def ask_verify(uid, code, idx, tok=None, step=1):
    v = V(); sk = rid(); first = tok is None; tok = tok or rid() + rid()
    short = await shorten(f"https://t.me/{C.BOT_USERNAME}?start=vf_{tok}_{sk}")
    if not short:
        await K.log(f"#error\nShortener se link nahi bana ({v['domain']}). Domain/API key check karo.")
        return await K.bot.send_message(uid, "❌ Verification link abhi nahi ban paya. Thodi der baad try karo.")
    now = time.time()
    if first:
        await K.VER.insert_one({"_id": tok, "uid": uid, "code": code, "idx": idx, "steps": v["steps"], "step": step, "sk": sk,
                                "short": short, "t": now, "t0": now, "ok": False, "used": False, "at": datetime.datetime.utcnow()})
    else:
        await K.VER.update_one({"_id": tok}, {"$set": {"step": step, "sk": sk, "short": short, "t": now}})
    rows = [[B(f"✅ Verify (Step {step}/{v['steps']})", u=short)]]
    if v["tut"]: rows.append([B("📖 How to verify", u=v["tut"])])
    m = await K.bot.send_message(uid, f"🔐 <b>Verification Required</b>\n\n<b>Step {step}/{v['steps']}</b>\n"
        f"Link complete karke wapas aao. Uske baad <b>{v['hours']:g} ghante</b> tak files free milengi.",
        parse_mode=H, reply_markup=IK(rows))
    await K.schedule_after(uid, m.id, 900)
    K.PENDING[uid] = now + 180

async def on_verify(uid, tok, sk):
    send = K.bot.send_message; t = await K.VER.find_one({"_id": tok})
    if not t or t["uid"] != uid or time.time() - t["t0"] > HOLD:
        return await send(uid, "❌ Ye verification link expire ho gaya ya aapka nahi hai. File ka button dobara dabao.")
    if t["ok"]:
        return await send(uid, "✅ Aap verified ho.", reply_markup=IK([[B("📥 Get File", "dl:" + tok)]]) if not t["used"] else None)
    again = IK([[B(f"✅ Verify (Step {t['step']}/{t['steps']})", u=t["short"])]])
    if t["sk"] != sk: return await send(uid, "❌ Ye purani link hai. Neeche ki nayi link se verify karo.", reply_markup=again)
    if time.time() - t["t"] < MIN_SECS:
        return await send(uid, "⚠️ Link poora complete kiye bina wapas aa gaye. Neeche ki link se dobara try karo.", reply_markup=again)
    if t["step"] < t["steps"]:
        await send(uid, f"✅ Step {t['step']}/{t['steps']} complete!")
        return await ask_verify(uid, t["code"], t["idx"], tok, t["step"] + 1)
    hrs = V()["hours"]
    await K.VER.update_one({"_id": tok}, {"$set": {"ok": True}})
    await U.update_one({"_id": uid}, {"$set": {"vuntil": time.time() + hrs * 3600}}, upsert=True)
    await K.ST.update_one({"_id": time.strftime("%Y-%m-%d")}, {"$inc": {"verified": 1}}, upsert=True)
    await send(uid, f"🎉 <b>You are successfully verified!</b>\n\n⏳ Valid for <b>{hrs:g} hours</b>.\nTap below to get your file.",
               parse_mode=H, reply_markup=IK([[B("📥 Get File", "dl:" + tok)]]))

# ---------------- delivery ----------------
async def deliver(uid, code, idx):
    K.PENDING.pop(uid, None)
    s = await S.find_one({"_id": code}); b = s["buttons"][idx]; f = CFG["files"]
    if "u" in b:                                   # old link button: still works for stories made earlier
        return await K.bot.send_message(uid, f"🔗 {b['t']}", reply_markup=IK([[B("Open", u=b["u"])]]))
    if not f["db"]: return await K.bot.send_message(uid, "❌ DB channel set nahi hai. Admin se contact karo.")
    ids = []
    for mid in b["f"]:
        for _ in range(2):
            r = await K.tg("copyMessage", chat_id=uid, from_chat_id=f["db"], message_id=mid, protect_content=f["protect"])
            if r.get("error_code") == 429: await asyncio.sleep(r.get("parameters", {}).get("retry_after", 3)); continue
            break
        if r.get("ok"): ids.append(r["result"]["message_id"])
    if not ids: return await K.bot.send_message(uid, "❌ File bhejne me dikkat aayi, thodi der baad try karo.")
    await K.ST.update_one({"_id": time.strftime("%Y-%m-%d")}, {"$inc": {"opens": 1}}, upsert=True)
    if f["ttl"] or f["protect"]:
        txt = f"✅ <b>{html.escape(s['name'])}</b> — {html.escape(b['t'])}\n\n"
        if f["ttl"]: txt += f"⏳ Ye file(s) <b>{f['ttl']:g} minute</b> baad delete ho jayengi.\n"
        if f["protect"]: txt += "🛡 Protected: forward/save band hai.\n"
        n = await K.bot.send_message(uid, txt + "Isse pehle dekh/save kar lo.", parse_mode=H)
        if f["ttl"]:
            for mid in ids + [n.id]: await K.schedule_after(uid, mid, f["ttl"] * 60)
            await K.schedule_regen(uid, code, idx, f["ttl"] * 60 + 5)     # after deletion: "Regenerate" button
    await K.log(f"#file_open\n👤 {uid}\n📖 {s['name']} — {b['t']}\n📁 {len(ids)} file(s)")

@Client.on_callback_query(filters.regex(r"^(gf|dl|rg):"))
async def cb(c, q):
    d, uid = q.data, q.from_user.id
    if d.startswith(("gf:", "rg:")):
        _, code, i = d.split(":"); await q.answer()
        if d.startswith("rg:"):
            try: await q.message.delete()
            except Exception: pass
        return await request(uid, code, int(i))
    t = await K.VER.find_one({"_id": d[3:]})
    if not t or t["uid"] != uid or not t["ok"]: return await q.answer("Verification pending ya expire ho gaya", show_alert=True)
    if t["used"]: return await q.answer("Ye button use ho chuka hai. File ke liye part dobara chuno.", show_alert=True)
    await K.VER.update_one({"_id": t["_id"]}, {"$set": {"used": True}})
    await q.answer("📥 Bhej raha hoon…")
    try: await q.message.delete()
    except Exception: pass
    await deliver(uid, t["code"], t["idx"])
