import asyncio, html, time
from pyrogram import Client, filters
from pyrogram.enums import ParseMode
from pyrogram.types import ReplyKeyboardMarkup, ReplyKeyboardRemove
import config as C, core as K
from core import B, IK, S, st, flow, rid, links, bust, log
from ui import T, bq, panel, sc
from plugins.notify import open_picker
from plugins.verify import admin_input, ADMIN_STEPS
from plugins.premium import pm_input, pm_media, PM_STEPS
from plugins.broadcast import bc_capture, BC_STEPS

CMDS = ["start", "admin", "addlog", "rmlog", "cancel", "addchat", "rmchat", "chats", "autodel", "setdb", "autorefresh", "premium", "broadcast", "following"]
HINT = "\n\n" + T("❌ Send /cancel to stop.")
SF = {"_id": {"$type": "string"}, "name": {"$exists": True}}      # only stories made by this bot
ADM = IK([[B("➕ Add Story", "add")], [B("📚 Manage Stories", "mng")], [B("🔐 Verification", "vf:menu")],
          [B("📁 File Settings", "fs:menu")], [B("🧹 Auto Delete", "ad:show")], [B("💎 Premium Menu", "pm:menu")], [B("📣 Broadcast", "bc:menu")]])
Q = {"name": T("📝 What is the story name?"), "total": T("🔢 How many episodes in total?"), "released": T("📡 How many episodes have been released so far?"),
     "desc": T("📖 Send the story description."), "photo": T("🖼 Send the story photo."), "ueps": T("📡 How many episodes have been released so far?"),
     "bname": T("🔘 What should the button be called? (for example EP 1 to 10)"),
     "bsrc": T("📎 Send the <b>file(s)</b> for this button (one or many), then tap ✅ Done.")}

@Client.on_message(filters.command("admin") & filters.private & K.owner)
async def admin_cmd(c, m): await m.reply(panel("⚙️ Admin Panel", T("Manage stories, verification, files, auto-delete and premium.")), reply_markup=ADM)

async def ask(uid, text, kb=None, html=False):
    s = st[uid]
    if s.get("msg"):
        try: await s["msg"].delete()
        except Exception: pass
    s["msg"] = await K.bot.send_message(uid, text, reply_markup=kb, **({"parse_mode": ParseMode.HTML} if html else {}))

async def go(uid, step):
    s = st[uid]; s["step"] = step
    if step == "platform": await ask(uid, T("📺 Choose the platform:") + HINT, IK([[B(p, "pf:" + p)] for p in C.PLATFORMS]))
    elif step == "lang": await ask(uid, T("🌐 Choose the language:") + HINT, IK([[B(l, "lg:" + l)] for l in C.LANGS]))
    elif step == "status": await ask(uid, T("Is the story ongoing or completed?") + HINT,
                                     IK([[B("🔄 Ongoing", "stt:ongoing"), B("✅ Completed", "stt:completed")]]))
    elif step == "more": await ask(uid, T("✅ Button saved.") + HINT, IK([[B("➕ Add more button", "more"), B("✅ Done", "done")]]))
    elif step == "bname":
        skip = IK([[B("⏭ Skip - I will add files from the index channel", "skipb")]]) if not s.get("code") else None
        await ask(uid, Q[step] + HINT, skip)
    elif step == "bsrc":
        s["d"]["_f"] = []
        await ask(uid, Q[step], ReplyKeyboardMarkup([["✅ Done", "❌ Cancel"]], resize_keyboard=True), html=True)
    else: await ask(uid, Q[step] + HINT)

async def fin(uid, text, code):
    K.touch(code)
    s = st.pop(uid)
    try: await s["msg"].delete()
    except Exception: pass
    await K.bot.send_message(uid, text, reply_markup=IK([[B("⬅️ Story Menu", "m:" + code)]]))

@Client.on_message(filters.private & filters.text & flow & ~filters.command(CMDS))
async def flow_text(c, m):
    uid, s = m.from_user.id, st[m.from_user.id]
    d, step, t, code = s["d"], s["step"], m.text.strip(), s.get("code")
    if step in ADMIN_STEPS: return await admin_input(m, s)
    if step in PM_STEPS: return await pm_input(m, s)
    if step in BC_STEPS: return await bc_capture(m, s)
    if step in ("total", "released", "ueps") and not t.isdigit(): return await m.reply(T("❌ Please send a number."))
    if step == "ueps":
        x = await S.find_one({"_id": code}); n = int(t)
        await S.update_one({"_id": code}, {"$set": {"released": n, "total": max(n, x["total"]), "updated": time.time()}})
        return await fin(uid, T("✅ Episodes updated."), code)
    if step == "name": d["name"] = t; nx = "total"
    elif step == "total": d["total"] = int(t); nx = "status"
    elif step == "released": d["released"] = int(t); nx = "desc"
    elif step == "desc": d["desc"] = t; nx = "photo"
    elif step == "bname": d["_b"] = t; nx = "bsrc"
    elif step == "bsrc":
        if t == "❌ Cancel":
            st.pop(uid); return await m.reply(T("❌ Cancelled."), reply_markup=ReplyKeyboardRemove())
        if t != "✅ Done": return await m.reply(T("Send the files, then tap ✅ Done."))
        for _ in range(120):                       # wait (max 60 s) for files still being saved
            if not s.get("pend"): break
            await asyncio.sleep(0.5)
        if not d.get("_f"): return await m.reply(T("Send at least one file first."))
        d["buttons"].append({"t": d.pop("_b"), "f": d.pop("_f")})
        if s.get("cm"):
            try: await s["cm"].delete()
            except Exception: pass
            s["cm"] = None
        x = await m.reply(T("✅ Saved"), reply_markup=ReplyKeyboardRemove())
        try: await x.delete()
        except Exception: pass
        nx = "more"
    else: return
    try: await m.delete()
    except Exception: pass
    await go(uid, nx)

MEDIA = (filters.photo | filters.document | filters.video | filters.audio | filters.voice | filters.animation | filters.video_note)

@Client.on_message(filters.private & MEDIA & flow)
async def flow_media(c, m):
    uid = m.from_user.id; s = st.get(uid)
    if not s: return
    if s["step"] == "pmqr": return await pm_media(m, s)
    if s["step"] in BC_STEPS: return await bc_capture(m, s)
    if s["step"] == "photo" and m.photo:
        s["d"]["photo"] = m.photo.file_id
        await m.delete()
        return await go(uid, "bname")
    if s["step"] != "bsrc": return
    db = K.CFG["files"]["db"]
    if not db: return await m.reply(T("❌ Set the DB channel first: /setdb -100xxxxxxxxxx"))
    s["pend"] = s.get("pend", 0) + 1            # Telegram delivers quick uploads in parallel: count them so Done can wait
    try:
        async with s.setdefault("lock", asyncio.Lock()):     # one copy at a time = files keep the order you sent
            r = await K.tg("copyMessage", chat_id=db, from_chat_id=uid, message_id=m.id)
            if not r.get("ok"): return await m.reply(T("❌ Could not save the file in the DB channel: {e}", e=html.escape(str(r.get("description")))))
            files = s["d"].setdefault("_f", [])
            files.append(r["result"]["message_id"])
            txt = T("📎 {n} file(s) saved. Send more or tap ✅ Done.", n=len(files))
            if s.get("cm"):
                try: return await s["cm"].edit_text(txt)
                except Exception: pass
            s["cm"] = await m.reply(txt)
    finally:
        s["pend"] -= 1

async def finish(uid):
    s = st.pop(uid); d = s["d"]
    try: await s["msg"].delete()
    except Exception: pass
    if s.get("code"):
        code = s["code"]
        await S.update_one({"_id": code}, {"$push": {"buttons": {"$each": d["buttons"]}}, "$set": {"updated": time.time()}})
        if d["buttons"]: K.bg(K.notify_followers(code, [b["t"] for b in d["buttons"]]))      # tell the followers
    else:
        code = rid()
        d.update(_id=code, views=0, created=time.time(), updated=time.time())
        d.setdefault("released", d["total"])
        await S.insert_one(d)
        await log(f"#new_story\n📖 {d['name']} ({d['platform']})")
    b, a = links(code)
    extra = "" if d["buttons"] or s.get("code") else "\n\n" + bq(T("📚 No parts yet. In the DB / Index channel write <code>Story Name EP 1 to 10</code>, send the files, then write <code>done</code>."))
    await K.bot.send_message(uid, panel("✅ Story Saved", T("🤖 <b>Bot link:</b>\n{b}\n\n📱 <b>Mini App link:</b>\n{a}", b=b, a=a)) + extra,
                             disable_web_page_preview=True, parse_mode=ParseMode.HTML,
                             reply_markup=IK([[B("⬅️ Story Menu", "m:" + code)]]))
    bust(); K.touch(code)
    await open_picker(uid, code, "update" if s.get("code") else "new")

async def story_menu(m, code):
    s = await S.find_one({"_id": code})
    if not s: return await m.edit_text(T("❌ Story not found."), reply_markup=IK([[B("⬅️ Back", "mng")]]))
    stt = B("🔄 Mark Ongoing", "so:" + code) if s["status"] == "completed" else B("✅ Mark Complete", "cp:" + code)
    kb = IK([[B("➕ Add Button", "ab:" + code), B("➖ Remove Button", "rb:" + code)],
             [stt, B("📡 Update Episodes", "ue:" + code)],
             [B("📎 Share Links", "lk:" + code), B("📢 Send Notification", "nf:" + code)],
             [B("🔄 Refresh Posts", "rf:" + code), B("🗑 Delete Story", "del:" + code)], [B("⬅️ Back", "mng")]])
    info = T("📊 Status: {st}\n🎞 Episodes: {r}/{t}\n🔘 Buttons: {b}\n📌 Posts: {p}", st=sc(s["status"].title()), r=s["released"], t=s["total"], b=len(s["buttons"]), p=len(s.get("posts", [])))
    await m.edit_text(f"📖 <b>{html.escape(s['name'])}</b>\n\n{bq(info)}", reply_markup=kb)

@Client.on_callback_query(filters.regex(r"^(adm|add|mng|m:|lk:|del:|dy:|ab:|rb:|rbx:|cp:|so:|ue:|pf:|lg:|stt:|skipb$|more$|done$)"))
async def cb(c, q):
    uid, d, m = q.from_user.id, q.data, q.message
    if uid != C.OWNER_ID: return await q.answer(T("Admin only"), show_alert=True)
    if d == "adm2": return await m.edit_text("⚙️ Admin Panel", reply_markup=ADM)
    if d == "adm": return await m.reply(panel("⚙️ Admin Panel", T("Manage stories, verification, files and auto-delete.")), reply_markup=ADM)
    if d == "add":
        st[uid] = {"d": {"buttons": []}}; return await go(uid, "platform")
    if d.startswith("mng"):                                      # "mng" or "mng:<page>" (20 stories per page, no 50-story limit)
        pg = int(d.split(":")[1]) if ":" in d else 0; n = await S.count_documents(SF)
        if not n: return await m.edit_text(T("No stories yet."), reply_markup=IK([[B("⬅️ Back", "adm2")]]))
        L = [x async for x in S.find(SF, {"name": 1}).sort("updated", -1).skip(pg * 20).limit(20)]
        nav = ([B("◀️ Prev", f"mng:{pg - 1}")] if pg else []) + ([B("Next ▶️", f"mng:{pg + 1}")] if (pg + 1) * 20 < n else [])
        return await m.edit_text(panel("📚 Manage Stories", T("Total: <b>{n}</b>", n=n), T("Choose a story 👇")), reply_markup=IK(
            [[B(x["name"][:40], "m:" + x["_id"], raw=True)] for x in L] + ([nav] if nav else []) + [[B("⬅️ Back", "adm2")]]))
    if d.startswith("m:"): return await story_menu(m, d[2:])
    if d.startswith("lk:"):
        b, a = links(d[3:]); return await m.reply(T("🤖 <b>Bot link:</b>\n{b}\n\n📱 <b>Mini App link:</b>\n{a}", b=b, a=a), disable_web_page_preview=True)
    if d.startswith("del:"):
        return await m.edit_text(panel("⚠️ Delete Story", T("This cannot be undone. Delete this story?")), reply_markup=IK(
            [[B("✅ Yes, Delete", "dy:" + d[4:]), B("❌ No", "m:" + d[4:])]]))
    if d.startswith("dy:"):
        await S.delete_one({"_id": d[3:]}); bust()
        import server; server.pc.pop(d[3:], None)
        return await m.edit_text(T("🗑 Story deleted."), reply_markup=IK([[B("⬅️ Manage", "mng")]]))
    if d.startswith("so:") or d.startswith("cp:"):     # status change only: no link asked, parts stay as they are
        k = d[3:]; s = await S.find_one({"_id": k})
        upd = {"status": "ongoing"} if d.startswith("so:") else {"status": "completed", "released": s["total"]}
        await S.update_one({"_id": k}, {"$set": {**upd, "updated": time.time()}})
        K.touch(k); await q.answer(T("Marked as ongoing") if d.startswith("so:") else T("Marked as completed")); return await story_menu(m, k)
    if d.startswith("rb:"):                                      # "rb:<code>" or "rb:<code>:<page>" (latest parts first, 30 per page)
        _, k, *pg = d.split(":"); pg = int(pg[0]) if pg else 0
        s = await S.find_one({"_id": k})
        if not s["buttons"]: return await q.answer(T("This story has no buttons"), show_alert=True)
        order = list(range(len(s["buttons"])))[::-1]; sl = order[pg * 30:(pg + 1) * 30]
        rows = [[B("❌ " + s["buttons"][i]["t"][:35], f"rbx:{k}:{i}", raw=True)] for i in sl]
        nav = ([B("◀️ Newer", f"rb:{k}:{pg - 1}")] if pg else []) + ([B("Older ▶️", f"rb:{k}:{pg + 1}")] if (pg + 1) * 30 < len(order) else [])
        return await m.edit_text(panel("➖ Remove Button", T("Total buttons: <b>{n}</b>", n=len(order)), T("Choose the one to remove 👇")), reply_markup=IK(rows + ([nav] if nav else []) + [[B("⬅️ Back", "m:" + k)]]))
    if d.startswith("rbx:"):
        _, k, i = d.split(":"); s = await S.find_one({"_id": k}); bs = s["buttons"]
        if int(i) < len(bs): bs.pop(int(i))
        await S.update_one({"_id": k}, {"$set": {"buttons": bs, "updated": time.time()}})
        K.touch(k); await q.answer(T("Button removed")); return await story_menu(m, k)
    if d.startswith("ue:"):
        st[uid] = {"d": {"buttons": []}, "code": d[3:]}; return await go(uid, "ueps")
    if d.startswith("ab:"):
        st[uid] = {"d": {"buttons": []}, "code": d[3:]}; return await go(uid, "bname")
    if uid not in st: return await q.answer(T("Session expired. Open /admin again."), show_alert=True)
    sd = st[uid]["d"]
    if d.startswith("pf:"): sd["platform"] = d[3:]; await go(uid, "lang")
    elif d.startswith("lg:"): sd["lang"] = d[3:]; await go(uid, "name")
    elif d.startswith("stt:"):
        sd["status"] = d[4:]
        if d[4:] == "completed": sd["released"] = sd["total"]
        await go(uid, "released" if d[4:] == "ongoing" else "desc")
    elif d == "skipb": await finish(uid)
    elif d == "more": await go(uid, "bname")
    elif d == "done": await finish(uid)
