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
# Steps are asked ONE AT A TIME. After step k the user is free for gaps[k-1] seconds (India time shown),
# then step k+1 is asked. After the LAST step the user is free for valid_s seconds, then everything starts again.
# A gap of 0 means "ask the next step right away".
def gap_after(stage): return V()["gaps"][stage - 1]

async def need_stage(uid):
    """0 = user is free right now, otherwise the step number (1..steps) the user has to complete next"""
    v = V()
    if not (v["on"] and v["domain"] and v["key"]): return 0
    u = await U.find_one({"_id": uid}) or {}
    if time.time() < u.get("vuntil", 0): return 0       # still inside the free window
    done = u.get("vstage", 0)
    return 1 if done >= v["steps"] else done + 1

async def request(uid, code, idx):
    s = await S.find_one({"_id": code})
    if not s or idx >= len(s["buttons"]): return await K.bot.send_message(uid, "❌ File nahi mili.")
    if "f" in s["buttons"][idx]:
        stage = await need_stage(uid)
        if stage: return await ask_verify(uid, code, idx, stage=stage)
    await deliver(uid, code, idx)

def step_bar(stage, steps): return "  ".join(("🟢" if i < stage else "🔵" if i == stage else "⚪") + f" Step {i}" for i in range(1, steps + 1))

async def ask_verify(uid, code, idx, tok=None, stage=1):
    v = V(); sk = rid(); first = tok is None; tok = tok or rid() + rid(); steps = v["steps"]
    short = await shorten(f"https://t.me/{C.BOT_USERNAME}?start=vf_{tok}_{sk}")
    if not short:
        await K.log(f"#error\nShortener se link nahi bana ({v['domain']}). Domain/API key check karo.")
        return await K.bot.send_message(uid, "❌ Verification link abhi nahi ban paya. Thodi der baad try karo.")
    now = time.time()
    if first:
        await K.VER.insert_one({"_id": tok, "uid": uid, "code": code, "idx": idx, "steps": steps, "step": stage, "sk": sk,
                                "short": short, "t": now, "t0": now, "ok": False, "used": False, "at": datetime.datetime.utcnow()})
    else:
        await K.VER.update_one({"_id": tok}, {"$set": {"step": stage, "sk": sk, "short": short, "t": now, "t0": now}})
    if stage < steps:
        g = gap_after(stage)
        after = (f"Step {stage} poora hone ke baad <b>{K.fmt_dur(g)}</b> tak files free milengi, phir Step {stage + 1} hoga." if g
                 else f"Step {stage} ke turant baad Step {stage + 1} aayega.")
    else: after = f"Poora hone ke baad <b>{K.fmt_dur(v['valid_s'])}</b> tak files free milengi."
    rows = [[B(f"✅ Verify (Step {stage}/{steps})", u=short)]]
    if v["tut"]: rows.append([B("📖 How to verify", u=v["tut"])])
    m = await K.bot.send_message(uid, f"🔐 <b>Verification Required</b>\n\n{step_bar(stage, steps)}\n\n"
        f"Link complete karke wapas aao.\n{after}", parse_mode=H, reply_markup=IK(rows))
    await K.schedule_after(uid, m.id, 900)
    K.PENDING[uid] = now + 180

async def on_verify(uid, tok, sk):
    send = K.bot.send_message; t = await K.VER.find_one({"_id": tok})
    if not t or t["uid"] != uid or time.time() - t["t0"] > HOLD:
        return await send(uid, "❌ Ye verification link expire ho gaya ya aapka nahi hai. File ka button dobara dabao.")
    if t["ok"]:
        return await send(uid, "✅ Ye step already complete hai.", reply_markup=IK([[B("📥 Get File", "dl:" + tok)]]) if not t["used"] else None)
    again = IK([[B(f"✅ Verify (Step {t['step']}/{t['steps']})", u=t["short"])]])
    if t["sk"] != sk: return await send(uid, "❌ Ye purani link hai. Neeche ki nayi link se verify karo.", reply_markup=again)
    if time.time() - t["t"] < MIN_SECS:
        return await send(uid, "⚠️ Link poora complete kiye bina wapas aa gaye. Neeche ki link se dobara try karo.", reply_markup=again)
    v, stage, steps = V(), t["step"], t["steps"]; now = time.time()
    s = await S.find_one({"_id": t["code"]}) or {}
    part = f"📖 <b>{html.escape(s['name'])}</b> — {html.escape(s['buttons'][t['idx']]['t'])}\n" if s.get("buttons") and t["idx"] < len(s["buttons"]) else ""
    if stage < steps and gap_after(stage) == 0:         # no gap: next step comes straight away
        await send(uid, f"✅ <b>Step {stage}/{steps} complete!</b>\nAb agla step karo 👇", parse_mode=H)
        return await ask_verify(uid, t["code"], t["idx"], tok, stage + 1)
    final = stage >= steps
    free = v["valid_s"] if final else gap_after(stage); until = now + free
    await K.VER.update_one({"_id": tok}, {"$set": {"ok": True}})
    await U.update_one({"_id": uid}, {"$set": {"vuntil": until, "vstage": stage}}, upsert=True)
    day = {"$inc": {"verified": 1} if final else {"steps_done": 1}}
    await K.ST.update_one({"_id": K.today()}, day, upsert=True)
    kb = IK([[B("📥 Get File", "dl:" + tok)]])
    if final:
        txt = (f"🎉 <b>Your verification is successfully completed!</b>\n\n{part}\n"
               f"⏳ <b>Free access:</b> {K.fmt_dur(free)}\n🕒 <b>Valid till:</b> {K.fmt_ist(until)}\n\n"
               f"Neeche <b>Get File</b> dabao 👇")
    else:
        txt = (f"✅ <b>Step {stage}/{steps} completed!</b>\n\n{part}\n"
               f"⏳ <b>Free access:</b> {K.fmt_dur(free)} (till {K.fmt_ist(until)})\n"
               f"🔜 Uske baad <b>Step {stage + 1}/{steps}</b> karna hoga.\n\nNeeche <b>Get File</b> dabao 👇")
    await send(uid, txt, parse_mode=H, reply_markup=kb)

# ---------------- delivery ----------------
async def deliver(uid, code, idx):
    K.PENDING.pop(uid, None)
    s = await S.find_one({"_id": code}); b = s["buttons"][idx]; f = CFG["files"]
    if "u" in b:                                   # old link button: still works for stories made earlier
        return await K.bot.send_message(uid, f"🔗 {b['t']}", reply_markup=IK([[B("Open", u=b["u"])]]))
    if not f["db"]: return await K.bot.send_message(uid, "❌ DB channel set nahi hai. Admin se contact karo.")
    ids = []
    for mid in b["f"]:
        for _ in range(3):
            r = await K.tg("copyMessage", chat_id=uid, from_chat_id=f["db"], message_id=mid, protect_content=f["protect"])
            if r.get("error_code") == 429: await asyncio.sleep(r.get("parameters", {}).get("retry_after", 3) + 1); continue
            break
        if r.get("ok"): ids.append(r["result"]["message_id"])
    if not ids: return await K.bot.send_message(uid, "❌ File bhejne me dikkat aayi, thodi der baad try karo.")
    await K.ST.update_one({"_id": K.today()}, {"$inc": {"opens": 1}}, upsert=True)
    ttl = f["ttl_s"]
    txt = f"✅ <b>{html.escape(s['name'])}</b> — {html.escape(b['t'])}\n\n"
    if len(ids) < len(b["f"]): txt += f"⚠️ {len(b['f'])} me se {len(ids)} file hi bheji ja saki. Thodi der baad dobara try karo.\n"
    if ttl: txt += f"⏳ Ye file(s) <b>{K.fmt_dur(ttl)}</b> baad delete ho jayengi ({K.fmt_ist(time.time() + ttl)}).\n"
    if f["protect"]: txt += "🛡 Protected: forward/save band hai.\n"
    if ttl or f["protect"]:
        n = await K.bot.send_message(uid, txt + ("Isse pehle dekh/save kar lo." if ttl else ""), parse_mode=H)
        if ttl:
            await K.schedule_many(uid, ids + [n.id], ttl)
            await K.schedule_regen(uid, code, idx, ttl + 5)     # after deletion: "Regenerate" button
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
