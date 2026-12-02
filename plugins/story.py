import time
from pyrogram import Client, filters
import config as C, core as K
from core import B, IK, S, st, flow, owner, rid, links, bust, log

ADM = IK([[B("➕ Add Story", "add")], [B("📚 Manage Stories", "mng")]])
Q = {"name": "📝 Story ka naam?", "total": "🔢 Total episodes kitne?",
     "released": "📡 Ab tak kitne episodes aa chuke?", "desc": "📖 Description bhejo.",
     "photo": "🖼 Story ki photo bhejo.", "bname": "🔘 Button ka naam? (jaise Episode 1 to 10)",
     "burl": "🔗 Is button ka link bhejo.", "elink": "🎧 Complete story ka external link bhejo."}

@Client.on_message(filters.command("admin") & filters.private & owner)
async def admin_cmd(c, m): await m.reply("⚙️ Admin Panel", reply_markup=ADM)

async def ask(uid, text, kb=None):
    s = st[uid]
    if s.get("msg"):
        try: await s["msg"].delete()
        except Exception: pass
    s["msg"] = await K.bot.send_message(uid, text, reply_markup=kb)

async def go(uid, step):
    st[uid]["step"] = step
    if step == "platform": await ask(uid, "📺 Platform chuno:", IK([[B(p, "pf:" + p)] for p in C.PLATFORMS]))
    elif step == "lang": await ask(uid, "🌐 Language (medium) chuno:", IK([[B(l, "lg:" + l)] for l in C.LANGS]))
    elif step == "status": await ask(uid, "Story ongoing hai ya completed?",
                                     IK([[B("🔄 Ongoing", "stt:ongoing"), B("✅ Completed", "stt:completed")]]))
    elif step == "more": await ask(uid, "✅ Button save ho gaya.", IK([[B("➕ Add more button", "more"), B("✅ Done", "done")]]))
    else: await ask(uid, Q[step])

@Client.on_message(filters.private & filters.text & flow & ~filters.command(["start", "admin", "addlog", "rmlog"]))
async def flow_text(c, m):
    uid, s = m.from_user.id, st[m.from_user.id]
    d, step, t = s["d"], s["step"], m.text.strip()
    if step in ("total", "released") and not t.isdigit(): return await m.reply("Number bhejo.")
    if step == "name": d["name"] = t; nx = "total"
    elif step == "total": d["total"] = int(t); nx = "status"
    elif step == "released": d["released"] = int(t); nx = "desc"
    elif step == "desc": d["desc"] = t; nx = "photo"
    elif step == "bname": d["_b"] = t; nx = "burl"
    elif step == "burl": d["buttons"].append({"t": d.pop("_b"), "u": t}); nx = "more"
    elif step == "elink":
        if s.get("code"):
            await S.update_one({"_id": s["code"]}, {"$set": {"status": "completed", "complete_url": t, "updated": time.time()}})
            await ask(uid, "✅ Story complete ho gayi."); st.pop(uid); return
        d["complete_url"] = t; return await finish(uid)
    else: return
    try: await m.delete()
    except Exception: pass
    await go(uid, nx)

@Client.on_message(filters.private & filters.photo & flow)
async def flow_photo(c, m):
    uid = m.from_user.id
    if st[uid]["step"] == "photo":
        st[uid]["d"]["photo"] = m.photo.file_id
        await m.delete()
        await go(uid, "elink" if st[uid]["d"]["status"] == "completed" else "bname")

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
                             disable_web_page_preview=True)

@Client.on_callback_query(filters.regex(r"^(adm|add|mng|m:|lk:|del:|dy:|ab:|cmp:|pf:|lg:|stt:|more$|done$)"))
async def cb(c, q):
    uid, d, m = q.from_user.id, q.data, q.message
    if uid != C.OWNER_ID: return await q.answer("Admin only", show_alert=True)
    if d == "adm": return await m.reply("⚙️ Admin Panel", reply_markup=ADM)
    if d == "add":
        st[uid] = {"d": {"buttons": []}}; return await go(uid, "platform")
    if d == "mng":
        L = [x async for x in S.find({}, {"name": 1}).sort("updated", -1).limit(30)]
        return await m.reply("📚 Story chuno:", reply_markup=IK([[B(x["name"], "m:" + x["_id"])] for x in L]))
    if d.startswith("m:"):
        k = d[2:]
        return await m.reply("Kya karna hai?", reply_markup=IK([
            [B("➕ Add Button", "ab:" + k), B("✅ Mark Complete", "cmp:" + k)],
            [B("🔗 Share Links", "lk:" + k), B("🗑 Delete", "del:" + k)]]))
    if d.startswith("lk:"):
        b, a = links(d[3:]); return await m.reply(f"🤖 {b}\n\n📱 {a}", disable_web_page_preview=True)
    if d.startswith("del:"):
        return await m.reply("Pakka delete karein?", reply_markup=IK([[B("✅ Haan", "dy:" + d[4:]), B("❌ Nahi", "m:" + d[4:])]]))
    if d.startswith("dy:"):
        await S.delete_one({"_id": d[3:]}); bust()
        import server; server.pc.pop(d[3:], None)
        return await m.edit_text("🗑 Delete ho gayi.")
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
    elif d == "more": await go(uid, "bname")
    elif d == "done": await finish(uid)
