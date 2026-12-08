import asyncio, time
from pyrogram import Client, filters
from pyrogram.enums import ParseMode
import config as C, core as K
from core import B, IK, S, st, flow, rid, links, bust, log
from plugins.notify import open_picker
from plugins.ads import ads_input, ADS_STEPS
from pyrogram.types import ReplyKeyboardMarkup, ReplyKeyboardRemove

def fix_url(t):
    """Telegram rejects the whole message if one button URL is invalid, so check every link."""
    t = t.strip()
    if t.startswith(("t.me/", "telegram.me/")): t = "https://" + t
    return t if t.startswith(("http://", "https://", "tg://")) and " " not in t else None

CMDS = ["start", "admin", "addlog", "rmlog", "cancel", "addchat", "rmchat", "chats", "autodel", "setdb", "autorefresh"]
HINT = "\n\n❌ Rokne ke liye /cancel"
SF = {"_id": {"$type": "string"}, "name": {"$exists": True}}      # only stories made by this bot
ADM = IK([[B("➕ Add Story", "add")], [B("📚 Manage Stories", "mng")], [B("🎯 Monetag Ads", "mt:menu")],
                [B("📁 File Settings", "fs:menu")], [B("🧹 Auto Delete", "ad:show")]])
Q = {"name": "📝 Story ka naam?", "total": "🔢 Total episodes kitne?",
     "released": "📡 Ab tak kitne episodes aa chuke?", "desc": "📖 Description bhejo.",
     "photo": "🖼 Story ki photo bhejo.", "bname": "🔘 Button ka naam? (jaise Episode 1 to 10)",
     "bsrc": "📎 Is button ke liye <b>file(s)</b> bhejo (ek ya kai), phir ✅ Done dabao.",
     "burl": "🔗 Is button ka link bhejo (https://...).", "elink": "🎧 Complete story ka external link bhejo.",
     "newlink": "🔗 Naya link bhejo.", "ueps": "📡 Ab tak kitne episodes aa chuke?"}

@Client.on_message(filters.command("admin") & filters.private & K.owner)
async def admin_cmd(c, m): await m.reply("⚙️ Admin Panel", reply_markup=ADM)

async def ask(uid, text, kb=None, html=False):
    s = st[uid]
    if s.get("msg"):
        try: await s["msg"].delete()
        except Exception: pass
    s["msg"] = await K.bot.send_message(uid, text, reply_markup=kb, **({"parse_mode": ParseMode.HTML} if html else {}))

async def go(uid, step):
    st[uid]["step"] = step
    if step == "platform": await ask(uid, "📺 Platform chuno:" + HINT, IK([[B(p, "pf:" + p)] for p in C.PLATFORMS]))
    elif step == "lang": await ask(uid, "🌐 Language (medium) chuno:" + HINT, IK([[B(l, "lg:" + l)] for l in C.LANGS]))
    elif step == "status": await ask(uid, "Story ongoing hai ya completed?" + HINT,
                                     IK([[B("🔄 Ongoing", "stt:ongoing"), B("✅ Completed", "stt:completed")]]))
    elif step == "more": await ask(uid, "✅ Button save ho gaya." + HINT, IK([[B("➕ Add more button", "more"), B("✅ Done", "done")]]))
    elif step == "btype":
        await ask(uid, "➕ Ye button kis tarah ka hoga?" + HINT,
                  IK([[B("📁 File(s) - bot khud bhejega", "bt:file")], [B("🔗 External Link", "bt:link")]]))
    elif step == "bsrc":
        st[uid]["d"]["_f"] = []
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
    if step in ADS_STEPS: return await ads_input(m, s)
    if step in ("total", "released", "ueps") and not t.isdigit(): return await m.reply("Number bhejo.")
    if step in ("burl", "newlink", "elink"):
        t = fix_url(t)
        if not t: return await m.reply("❌ Sahi link bhejo, jaise https://example.com")
    if step == "ueps":
        x = await S.find_one({"_id": code}); n = int(t)
        await S.update_one({"_id": code}, {"$set": {"released": n, "total": max(n, x["total"]), "updated": time.time()}})
        return await fin(uid, "✅ Episodes update ho gaye.", code)
    if step == "newlink":
        x = await S.find_one({"_id": code}); i = s["idx"]
        if i == "c": upd = {"complete_url": t}
        elif int(i) < len(x["buttons"]): upd = {f"buttons.{int(i)}.u": t}
        else: return await fin(uid, "❌ Button nahi mila.", code)
        upd["updated"] = time.time()
        await S.update_one({"_id": code}, {"$set": upd})
        return await fin(uid, "✅ Link badal diya.", code)
    if step == "name": d["name"] = t; nx = "total"
    elif step == "total": d["total"] = int(t); nx = "status"
    elif step == "released": d["released"] = int(t); nx = "desc"
    elif step == "desc": d["desc"] = t; nx = "photo"
    elif step == "bname": d["_b"] = t; nx = "btype"
    elif step == "btype": return await m.reply("Upar diye gaye buttons se File ya Link chuno.")
    elif step == "burl": d["buttons"].append({"t": d.pop("_b"), "u": t}); nx = "more"
    elif step == "bsrc":
        if t == "❌ Cancel":
            st.pop(uid); return await m.reply("❌ Cancel ho gaya.", reply_markup=ReplyKeyboardRemove())
        if t == "✅ Done":
            for _ in range(120):                       # wait (max 60 s) for files still being saved
                if not s.get("pend"): break
                await asyncio.sleep(0.5)
            if not d.get("_f"): return await m.reply("Pehle kam se kam ek file bhejo.")
            d["buttons"].append({"t": d.pop("_b"), "f": d.pop("_f")})
            if s.get("cm"):
                try: await s["cm"].delete()
                except Exception: pass
                s["cm"] = None
        else: return await m.reply("File bhejo, phir ✅ Done dabao.")
        x = await m.reply("✅ Saved", reply_markup=ReplyKeyboardRemove())
        try: await x.delete()
        except Exception: pass
        nx = "more"
    elif step == "elink":
        if code:
            x = await S.find_one({"_id": code})
            await S.update_one({"_id": code}, {"$set": {"status": "completed", "complete_url": t,
                                                         "released": x["total"], "updated": time.time()}})
            return await fin(uid, "✅ Story complete ho gayi.", code)
        d["complete_url"] = t; return await finish(uid)
    else: return
    try: await m.delete()
    except Exception: pass
    await go(uid, nx)

MEDIA = (filters.photo | filters.document | filters.video | filters.audio | filters.voice | filters.animation | filters.video_note)

@Client.on_message(filters.private & MEDIA & flow)
async def flow_media(c, m):
    uid = m.from_user.id; s = st.get(uid)
    if not s: return
    if s["step"] == "photo" and m.photo:
        s["d"]["photo"] = m.photo.file_id
        await m.delete()
        return await go(uid, "elink" if s["d"]["status"] == "completed" else "bname")
    if s["step"] != "bsrc": return
    db = K.CFG["files"]["db"]
    if not db: return await m.reply("❌ Pehle DB channel set karo: /setdb -100xxxxxxxxxx")
    s["pend"] = s.get("pend", 0) + 1            # Telegram delivers quick uploads in parallel: count them so Done can wait
    try:
        async with s.setdefault("lock", asyncio.Lock()):     # one copy at a time = files keep the order you sent
            r = await K.tg("copyMessage", chat_id=db, from_chat_id=uid, message_id=m.id)
            if not r.get("ok"): return await m.reply(f"❌ DB channel me save nahi hui: {r.get('description')}")
            files = s["d"].setdefault("_f", [])
            files.append(r["result"]["message_id"])
            txt = f"📎 {len(files)} file(s) save hui. Aur bhejo ya ✅ Done dabao."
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
    else:
        code = rid()
        d.update(_id=code, views=0, created=time.time(), updated=time.time())
        d.setdefault("complete_url", ""); d.setdefault("released", d["total"])
        await S.insert_one(d); bust()
        await log(f"#new_story\n📖 {d['name']} ({d['platform']})")
    b, a = links(code)
    await K.bot.send_message(uid, f"✅ Story save ho gayi!\n\n🤖 Bot link:\n{b}\n\n📱 Mini App link:\n{a}",
                             disable_web_page_preview=True,
                             reply_markup=IK([[B("⬅️ Story Menu", "m:" + code)]]))
    bust(); K.touch(code)
    await open_picker(uid, code, "update" if s.get("code") else "new")

async def story_menu(m, code):
    s = await S.find_one({"_id": code})
    if not s: return await m.edit_text("Story nahi mili.", reply_markup=IK([[B("⬅️ Back", "mng")]]))
    stt = B("🔄 Mark Ongoing", "so:" + code) if s["status"] == "completed" else B("✅ Mark Complete", "cmp:" + code)
    kb = IK([[B("➕ Add Button", "ab:" + code), B("➖ Remove Button", "rb:" + code)],
             [B("🔗 Change Link", "cl:" + code), stt],
             [B("📡 Update Episodes", "ue:" + code), B("📎 Share Links", "lk:" + code)],
             [B("📢 Send Notification", "nf:" + code), B("🔄 Refresh Posts", "rf:" + code)],
             [B("🗑 Delete Story", "del:" + code)], [B("⬅️ Back", "mng")]])
    await m.edit_text(f"📖 {s['name']}\n{s['status'].title()} • {s['released']}/{s['total']} ep • "
                      f"{len(s['buttons'])} buttons • 📌 {len(s.get('posts', []))} posts", reply_markup=kb)

def btn_list(s, prefix, extra=None):
    k = s["_id"]
    rows = [[B(("❌ " if prefix == "rbx" else "✏️ ") + b["t"][:35], f"{prefix}:{k}:{i}")] for i, b in enumerate(s["buttons"][:50])]
    if extra: rows.insert(0, extra)
    return IK(rows + [[B("⬅️ Back", "m:" + k)]])

@Client.on_callback_query(filters.regex(r"^(adm|add|mng|bt:|m:|lk:|del:|dy:|ab:|rb:|rbx:|cl:|clx:|cmp:|so:|ue:|pf:|lg:|stt:|more$|done$)"))
async def cb(c, q):
    uid, d, m = q.from_user.id, q.data, q.message
    if uid != C.OWNER_ID: return await q.answer("Admin only", show_alert=True)
    if d == "adm2": return await m.edit_text("⚙️ Admin Panel", reply_markup=ADM)
    if d == "adm": return await m.reply("⚙️ Admin Panel", reply_markup=ADM)
    if d == "add":
        st[uid] = {"d": {"buttons": []}}; return await go(uid, "platform")
    if d == "mng":
        L = [x async for x in S.find(SF, {"name": 1}).sort("updated", -1).limit(50)]
        if not L: return await m.edit_text("Abhi koi story nahi hai.", reply_markup=IK([[B("⬅️ Back", "adm2")]]))
        return await m.edit_text("📚 Story chuno:", reply_markup=IK(
            [[B(x["name"][:40], "m:" + x["_id"])] for x in L] + [[B("⬅️ Back", "adm2")]]))
    if d.startswith("m:"): return await story_menu(m, d[2:])
    if d.startswith("lk:"):
        b, a = links(d[3:]); return await m.reply(f"🤖 {b}\n\n📱 {a}", disable_web_page_preview=True)
    if d.startswith("del:"):
        return await m.edit_text("⚠️ Pakka delete karein?", reply_markup=IK(
            [[B("✅ Haan", "dy:" + d[4:]), B("❌ Nahi", "m:" + d[4:])]]))
    if d.startswith("dy:"):
        await S.delete_one({"_id": d[3:]}); bust()
        import server; server.pc.pop(d[3:], None)
        return await m.edit_text("🗑 Delete ho gayi.", reply_markup=IK([[B("⬅️ Manage", "mng")]]))
    if d.startswith("so:"):
        await S.update_one({"_id": d[3:]}, {"$set": {"status": "ongoing", "updated": time.time()}})
        K.touch(d[3:]); await q.answer("Ongoing kar diya"); return await story_menu(m, d[3:])
    if d.startswith("rb:"):
        s = await S.find_one({"_id": d[3:]})
        if not s["buttons"]: return await q.answer("Is story me koi button nahi hai", show_alert=True)
        return await m.edit_text("Kaun sa button hatana hai?", reply_markup=btn_list(s, "rbx"))
    if d.startswith("rbx:"):
        _, k, i = d.split(":"); s = await S.find_one({"_id": k}); bs = s["buttons"]
        if int(i) < len(bs): bs.pop(int(i))
        await S.update_one({"_id": k}, {"$set": {"buttons": bs, "updated": time.time()}})
        K.touch(k); await q.answer("Button hata diya"); return await story_menu(m, k)
    if d.startswith("cl:"):
        s = await S.find_one({"_id": d[3:]})
        extra = [B("🎧 Complete story link", f"clx:{s['_id']}:c")] if s["status"] == "completed" else None
        if not s["buttons"] and not extra: return await q.answer("Koi link nahi hai", show_alert=True)
        return await m.edit_text("Kiska link badalna hai?", reply_markup=btn_list(s, "clx", extra))
    if d.startswith("clx:"):
        _, k, i = d.split(":"); x = await S.find_one({"_id": k})
        if i != "c" and "f" in x["buttons"][int(i)]:
            return await q.answer("Ye file button hai. Isko Remove karke nayi file ke saath Add karo.", show_alert=True)
        st[uid] = {"d": {"buttons": []}, "code": k, "idx": i}
        return await go(uid, "newlink")
    if d.startswith("ue:"):
        st[uid] = {"d": {"buttons": []}, "code": d[3:]}; return await go(uid, "ueps")
    if d.startswith(("ab:", "cmp:")):
        k = d.split(":")[1]; st[uid] = {"d": {"buttons": []}, "code": k}
        return await go(uid, "bname" if d.startswith("ab:") else "elink")
    if uid not in st: return await q.answer("Session expire, dobara /admin", show_alert=True)
    sd = st[uid]["d"]
    if d.startswith("pf:"): sd["platform"] = d[3:]; await go(uid, "lang")
    elif d.startswith("lg:"): sd["lang"] = d[3:]; await go(uid, "name")
    elif d.startswith("stt:"):
        sd["status"] = d[4:]
        if d[4:] == "completed": sd["released"] = sd["total"]
        await go(uid, "released" if d[4:] == "ongoing" else "desc")
    elif d.startswith("bt:"): await go(uid, "bsrc" if d[3:] == "file" else "burl")
    elif d == "more": await go(uid, "bname")
    elif d == "done": await finish(uid)
