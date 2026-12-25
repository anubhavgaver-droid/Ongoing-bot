import asyncio, datetime, html, json, logging, time
from pyrogram import Client, filters
from pyrogram.enums import ParseMode
import config as C, core as K
from ui import T, bq, panel, sc
import stream as ST
from core import B, IK, S, U, CFG, rid

H = ParseMode.HTML
MIN_SECS = 8        # coming back from the shortener faster than this = link was skipped
HOLD = 3600         # one verification attempt (all steps) stays valid for 1 hour
def kind_of(s): return "verify2" if s.get("status") == "completed" else "verify"      # completed stories use their own verification setup
def sfx(kind): return "" if kind == "verify" else "2"                                # user fields: vuntil / vuntil2 ...

# ---------------- shortener ----------------
async def shorten(url, v=None):
    v = v or CFG["verify"]; dom = v["domain"].replace("https://", "").replace("http://", "").strip("/")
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
def gap_after(stage, v): return v["gaps"][stage - 1]

async def need_stage(uid, kind="verify"):
    """0 = user is free right now, otherwise the step number (1..steps) the user has to complete next"""
    v = CFG[kind]; x = sfx(kind)
    if not (v["on"] and v["domain"] and v["key"]): return 0
    if await K.perk(uid, "skipver"): return 0             # premium users never see verification
    u = await U.find_one({"_id": uid}) or {}
    if time.time() < u.get("vuntil" + x, 0): return 0       # still inside the free window
    done = u.get("vstage" + x, 0) if u.get("vday" + x) == K.today() else 0   # unfinished steps reset at 12 AM IST
    return 1 if done >= v["steps"] else done + 1

FULL = -1          # idx value that means "all parts"
RUNNING = set()    # users whose full-episodes send is in progress

async def request(uid, code, idx):
    s = await S.find_one({"_id": code})
    if s and idx == FULL:
        if not any("f" in b for b in s["buttons"]): return await K.bot.send_message(uid, T("📭 No parts are available for this story yet."), parse_mode=H)
        kind = kind_of(s); stage = await need_stage(uid, kind)         # ONE verification covers all parts
        if stage: return await ask_verify(uid, code, FULL, stage=stage, kind=kind)
        return await deliver_all(uid, code)
    if not s or idx >= len(s["buttons"]): return await K.bot.send_message(uid, T("❌ File not found."), parse_mode=H)
    if "f" in s["buttons"][idx]:
        kind = kind_of(s); stage = await need_stage(uid, kind)
        if stage: return await ask_verify(uid, code, idx, stage=stage, kind=kind)
    await deliver(uid, code, idx)

def verify_kb(short, kind="verify", tok=None, sk=None):
    """Verify Now + Tutorial side by side, "Buy Premium" on its own row below (no step numbers on the buttons)"""
    v = CFG[kind]; link = f"{C.BASE_URL}/v/{tok}/{sk}" if v.get("hide", True) and C.BASE_URL and tok and sk else short    # our own page hides the shortener link
    top = [B("✅ Verify Now", u=link, style="success")]
    if v["tut"]: top.append(B("📖 Tutorial", u=v["tut"], style="primary"))
    rows = [top]
    if CFG["premium"]["on"]: rows.append([B("💎 Buy Premium - No Need to Verify", "pu:new", style="primary")])
    return IK(rows)

def step_bar(stage, steps): return "  ".join(("🟢" if i < stage else "🔵" if i == stage else "⚪") + sc(f" Step {i}") for i in range(1, steps + 1))

async def ask_verify(uid, code, idx, tok=None, stage=1, kind="verify"):
    v = CFG[kind]; sk = rid(); first = tok is None; tok = tok or rid() + rid(); steps = v["steps"]
    short = await shorten(f"https://t.me/{C.BOT_USERNAME}?start=vf_{tok}_{sk}", v)
    if not short:
        await K.log(f"#error\nCould not create a shortener link ({v['domain']}). Check the domain / API key.")
        return await K.bot.send_message(uid, T("❌ The verification link could not be created right now. Please try again in a moment."), parse_mode=H)
    now = time.time()
    if first:
        await K.VER.insert_one({"_id": tok, "uid": uid, "code": code, "idx": idx, "steps": steps, "kind": kind, "step": stage, "sk": sk,
                                "short": short, "t": now, "t0": now, "ok": False, "used": False, "at": datetime.datetime.utcnow()})
    else:
        await K.VER.update_one({"_id": tok}, {"$set": {"step": stage, "sk": sk, "short": short, "t": now, "t0": now}})
    if stage < steps:
        g = gap_after(stage, v)
        after = (T("After Step {a} you get <b>{g}</b> of free access, then Step {b} is requested.", a=stage, g=K.fmt_dur(g), b=stage + 1) if g
                 else T("Step {b} follows right after Step {a}.", a=stage, b=stage + 1))
    else: after = T("After this you get <b>{x}</b> of free access.", x=K.fmt_dur(v["valid_s"]))
    if steps > 1: after += "\n" + T("Finish all steps before 12 AM IST, or it restarts from Step 1.")
    body = step_bar(stage, steps) + "\n\n" + T("Complete the link, then come back to the bot.") + "\n" + after
    m = await K.bot.send_message(uid, panel("🔐 Verification Required", body, T("⏳ This message is removed automatically after 15 minutes.")),
                                 parse_mode=H, reply_markup=verify_kb(short, kind, tok, sk))
    await K.schedule_after(uid, m.id, 900)
    K.PENDING[uid] = now + 180

async def on_verify(uid, tok, sk):
    send = lambda *a, **k: K.bot.send_message(*a, parse_mode=H, **k); t = await K.VER.find_one({"_id": tok})
    if not t or t["uid"] != uid or time.time() - t["t0"] > HOLD:
        return await send(uid, T("❌ This verification link has expired or does not belong to you. Tap the file button again."))
    if t["ok"]:
        return await send(uid, T("✅ This step is already completed."), reply_markup=IK([[B("📥 Get File", "dl:" + tok)]]) if not t["used"] else None)
    kind = t.get("kind", "verify"); v, x = CFG[kind], sfx(kind); again = verify_kb(t["short"], kind, tok, t["sk"])
    if t["sk"] != sk: return await send(uid, T("❌ That is an old link. Please use the newer link below."), reply_markup=again)
    if time.time() - t["t"] < MIN_SECS:
        return await send(uid, T("⚠️ You came back before completing the link. Please try again with the link below."), reply_markup=again)
    stage, steps = t["step"], t["steps"]; now = time.time()
    if stage > 1 and K.ist(t["t"]).strftime("%Y-%m-%d") != K.today():     # link was made before midnight
        return await send(uid, T("⌛ The day has changed, so verification starts again from Step 1. Tap the file button again."))
    s = await S.find_one({"_id": t["code"]}) or {}
    part = (T("📖 <b>{n}</b> — {p}", n=html.escape(s["name"]), p=T("📦 Full Episodes") if t["idx"] == FULL else html.escape(s["buttons"][t["idx"]]["t"])) + "\n"
            if s.get("buttons") and t["idx"] < len(s["buttons"]) else "")
    if stage < steps and gap_after(stage, v) == 0:         # no gap: next step comes straight away
        await U.update_one({"_id": uid}, {"$set": {"vstage" + x: stage, "vday" + x: K.today()}}, upsert=True)
        await send(uid, panel(f"✅ Step {stage}/{steps} Completed", T("Now complete the next step 👇")))
        return await ask_verify(uid, t["code"], t["idx"], tok, stage + 1, kind)
    final = stage >= steps
    free = v["valid_s"] if final else gap_after(stage, v); until = now + free
    await K.VER.update_one({"_id": tok}, {"$set": {"ok": True}})
    await U.update_one({"_id": uid}, {"$set": {"vuntil" + x: until, "vstage" + x: stage, "vday" + x: K.today()}}, upsert=True)
    await K.ST.update_one({"_id": K.today()}, {"$inc": {"verified": 1} if final else {"steps_done": 1}}, upsert=True)
    kb = IK([[B("📥 Get File", "dl:" + tok)]])
    if final:
        body = part + T("⏳ <b>Free access:</b> {f}\n🕒 <b>Valid till:</b> {u}", f=K.fmt_dur(free), u=K.fmt_ist(until))
        txt = panel("🎉 Verification Completed", body, T("Your verification is successfully completed. Tap <b>Get File</b> below to receive your file."))
    else:
        body = part + T("⏳ <b>Free access:</b> {f} (till {u})\n🔜 <b>Next:</b> Step {n}/{t} after that", f=K.fmt_dur(free), u=K.fmt_ist(until), n=stage + 1, t=steps)
        txt = panel(f"✅ Step {stage}/{steps} Completed", body, T("Tap <b>Get File</b> below to receive your file."))
    await send(uid, txt, reply_markup=kb)

# ---------------- delivery ----------------
async def deliver(uid, code, idx, batch=None):
    """batch = a list: used by "full episodes" - the sent message ids go into it and no per-part notice is sent"""
    if batch is None: K.PENDING.pop(uid, None)
    s = await S.find_one({"_id": code}); b = s["buttons"][idx]; f = CFG["files"]
    if "u" in b:                                   # old link button: still works for stories made earlier
        return await K.bot.send_message(uid, f"🔗 {html.escape(b['t'])}", reply_markup=IK([[B("Open", u=b["u"])]]))
    if not f["db"]: return await K.bot.send_message(uid, T("❌ The DB channel is not set. Please contact the admin."), parse_mode=H)
    ids = []
    prem_fwd, prem_keep = await K.perk(uid, "fwd"), await K.perk(uid, "nodel")      # premium perks
    protect = f["protect"] and not prem_fwd
    ttl = 0 if prem_keep else f["ttl_s"]
    play, tok = {}, None                                    # premium streaming: file message id -> position in the player playlist
    if await K.perk(uid, "stream"):
        playable = [mid for mid in b["f"] if await ST.media_info(mid)]
        if playable:
            tok = await ST.make_token(uid, code, idx, playable, ttl or 86400)
            play = {mid: n for n, mid in enumerate(playable)}
    for mid in b["f"]:
        extra = {"reply_markup": {"inline_keyboard": [[{"text": sc("🎬 Stream"), "style": "success",
                 "web_app": {"url": f"{C.BASE_URL}/player?t={tok}&i={play[mid]}"}}]]}} if mid in play else {}
        for _ in range(3):
            r = await K.tg("copyMessage", chat_id=uid, from_chat_id=f["db"], message_id=mid, protect_content=protect, **extra)
            if r.get("error_code") == 429: await asyncio.sleep(r.get("parameters", {}).get("retry_after", 3) + 1); continue
            break
        if r.get("ok"): ids.append(r["result"]["message_id"])
    if batch is not None: batch.extend(ids); return len(ids)
    if not ids: return await K.bot.send_message(uid, T("❌ The file could not be sent. Please try again in a moment."), parse_mode=H)
    await K.ST.update_one({"_id": K.today()}, {"$inc": {"opens": 1}}, upsert=True)
    lines = []
    if prem_fwd or prem_keep: lines.append(T("💎 <b>Premium perks applied</b>"))
    if len(ids) < len(b["f"]): lines.append(T("⚠️ Only {a} of {b} files could be sent. Please try again later.", a=len(ids), b=len(b["f"])))
    if ttl: lines.append(T("⏳ <b>Auto-delete:</b> {t} (at {u})", t=K.fmt_dur(ttl), u=K.fmt_ist(time.time() + ttl)))
    if protect: lines.append(T("🛡 <b>Protected:</b> forwarding and saving are disabled"))
    if lines:
        head = T("✅ <b>{n}</b> — {p}", n=html.escape(s["name"]), p=html.escape(b["t"]))
        n = await K.bot.send_message(uid, f"{head}\n\n{bq(chr(10).join(lines))}" + ("\n\n" + T("Please save the files before they are deleted.") if ttl else ""), parse_mode=H)
        if ttl:
            await K.schedule_many(uid, ids + [n.id], ttl)
            await K.schedule_regen(uid, code, idx, ttl + 5)     # after deletion: "Regenerate" button
    await K.log(f"#file_open\n👤 {uid}\n📖 {s['name']} — {b['t']}\n📁 {len(ids)} file(s)")

async def deliver_all(uid, code):
    """every part of the story, first to latest, each part under its own heading"""
    K.PENDING.pop(uid, None)
    if uid in RUNNING: return await K.bot.send_message(uid, T("⏳ Your episodes are already being sent. Please wait."), parse_mode=H)
    s = await S.find_one({"_id": code}); f = CFG["files"]
    parts = [i for i, b in enumerate(s["buttons"]) if "f" in b] if s else []
    if not parts: return await K.bot.send_message(uid, T("📭 No parts are available for this story yet."), parse_mode=H)
    if not f["db"]: return await K.bot.send_message(uid, T("❌ The DB channel is not set. Please contact the admin."), parse_mode=H)
    RUNNING.add(uid)
    try:
        prem_fwd, prem_keep = await K.perk(uid, "fwd"), await K.perk(uid, "nodel")
        protect = f["protect"] and not prem_fwd; ttl = 0 if prem_keep else f["ttl_s"]
        n0 = await K.bot.send_message(uid, T("📦 Sending all <b>{n}</b> parts in order. Please wait…", n=len(parts)), parse_mode=H)
        allids, sent = [n0.id], 0
        for i in parts:
            b = s["buttons"][i]
            h = await K.bot.send_message(uid, f"📖 <b>{html.escape(s['name'])}</b> — {html.escape(b['t'])}", parse_mode=H); allids.append(h.id)
            got = []
            try: await deliver(uid, code, i, got)
            except Exception: logging.exception("deliver_all part")
            allids += got; sent += 1 if got else 0
            await asyncio.sleep(0.5)
        await K.ST.update_one({"_id": K.today()}, {"$inc": {"opens": 1}}, upsert=True)
        lines = []
        if prem_fwd or prem_keep: lines.append(T("💎 <b>Premium perks applied</b>"))
        if sent < len(parts): lines.append(T("⚠️ Only {a} of {b} parts could be sent. Tap the part you missed.", a=sent, b=len(parts)))
        if ttl: lines.append(T("⏳ <b>Auto-delete:</b> {t} (at {u})", t=K.fmt_dur(ttl), u=K.fmt_ist(time.time() + ttl)))
        if protect: lines.append(T("🛡 <b>Protected:</b> forwarding and saving are disabled"))
        head = T("✅ <b>{n}</b> — {x}/{y} parts sent", n=html.escape(s["name"]), x=sent, y=len(parts))
        n = await K.bot.send_message(uid, head + ("\n\n" + bq("\n".join(lines)) if lines else "") + ("\n\n" + T("Please save the files before they are deleted.") if ttl else ""), parse_mode=H)
        if ttl: await K.schedule_many(uid, allids + [n.id], ttl)
        await K.log(f"#file_open\n👤 {uid}\n📖 {s['name']} — FULL\n📁 {sent}/{len(parts)} part(s)")
    finally: RUNNING.discard(uid)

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
    if not t or t["uid"] != uid or not t["ok"]: return await q.answer(T("Verification is pending or has expired"), show_alert=True)
    if t["used"]: return await q.answer(T("This button was already used. Choose the part again."), show_alert=True)
    await K.VER.update_one({"_id": t["_id"]}, {"$set": {"used": True}})
    await q.answer(T("📥 Sending…"))
    try: await q.message.delete()
    except Exception: pass
    if t["idx"] == FULL: return await deliver_all(uid, t["code"])
    await deliver(uid, t["code"], t["idx"])
