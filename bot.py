import asyncio, hashlib, hmac, json, random, re, string, time
from urllib.parse import parse_qsl
from aiohttp import web
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ReturnDocument
from pyrogram import Client, filters, idle
from pyrogram.types import (InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton,
                            ReplyKeyboardMarkup, ReplyKeyboardRemove, WebAppInfo)
import config as C

db = AsyncIOMotorClient(C.MONGO_URI).storybot
S, U = db.stories, db.users
bot = Client("storybot", C.API_ID, C.API_HASH, bot_token=C.BOT_TOKEN, in_memory=True)
st, sr, pc = {}, {}, {}          # admin flow state, search state, photo cache
rid = lambda: "".join(random.choices(string.ascii_letters + string.digits, k=6))
is_admin = lambda m: m.from_user.id == C.OWNER_ID


def B(t, d=None, u=None, w=None):
    return InlineKeyboardButton(t, callback_data=d, url=u, web_app=WebAppInfo(url=w) if w else None)

def IK(rows): return InlineKeyboardMarkup(rows)

def links(c):
    return (f"https://t.me/{C.BOT_USERNAME}?start=s_{c}",
            f"https://t.me/{C.BOT_USERNAME}/{C.APP_SHORT}?startapp={c}")

def cap(s):
    state = "✅ Completed" if s["status"] == "completed" else "🔄 Ongoing"
    return (f"🎧 **{s['name']}**\n\n📺 {s['platform']} • 🌐 {s['lang']}\n"
            f"{state} • {s['released']}/{s['total']} episodes\n\n{s['desc']}")

def story_kb(s, page=0, all_=False):
    if s["status"] == "completed" and s.get("complete_url"):
        rows = [[B("🎧 Click here to listen complete story", u=s["complete_url"])]]
    else:
        bs = s["buttons"]
        rows = [[B(b["t"], u=b["u"])] for b in (bs if all_ else bs[page * 10:page * 10 + 10])]
        if not all_:
            nav = []
            if page > 0: nav.append(B("⬅️ Back", f"pg:{s['_id']}:{page - 1}"))
            if (page + 1) * 10 < len(bs): nav.append(B("Next ➡️", f"pg:{s['_id']}:{page + 1}"))
            if nav: rows.append(nav)
            if len(bs) > 10: rows.append([B("📜 View All", f"all:{s['_id']}")])
    rows.append([B("📱 Open in Mini App", w=f"{C.BASE_URL}/app?s={s['_id']}")])
    return IK(rows)

async def send_story(m, code):
    s = await S.find_one_and_update({"_id": code}, {"$inc": {"views": 1}})
    if not s: return await m.reply("❌ Story nahi mili.")
    await m.reply_photo(s["photo"], caption=cap(s), reply_markup=story_kb(s))

def search_kb(uid):
    r = sr[uid]; p = r["p"]
    rows = [[KeyboardButton(n)] for n in r["n"][p * 10:p * 10 + 10]]
    nav = []
    if p > 0: nav.append(KeyboardButton("⬅️ Back"))
    if (p + 1) * 10 < len(r["n"]): nav.append(KeyboardButton("Next ➡️"))
    nav.append(KeyboardButton("❌ Close"))
    return ReplyKeyboardMarkup(rows + [nav], resize_keyboard=True)


# ---------------- user side ----------------
@bot.on_message(filters.command("start") & filters.private)
async def start(c, m):
    await U.update_one({"_id": m.from_user.id},
                       {"$setOnInsert": {"theme": "dark", "joined": time.time()},
                        "$set": {"name": m.from_user.first_name}}, upsert=True)
    if len(m.command) > 1 and m.command[1].startswith("s_"):
        return await send_story(m, m.command[1][2:])
    rows = [[B("📱 Open Mini App", w=f"{C.BASE_URL}/app")], [B("🔥 Trending", "tr"), B("🆕 Latest", "lt")]]
    if is_admin(m): rows.append([B("⚙️ Admin Panel", "adm")])
    await m.reply("👋 Welcome to my Mini App!\n\nStory ka naam likho search karne ke liye.", reply_markup=IK(rows))

@bot.on_message(filters.command("admin") & filters.private)
async def admin_cmd(c, m):
    if is_admin(m): await m.reply("⚙️ Admin Panel", reply_markup=ADM)

ADM = IK([[B("➕ Add Story", "add")], [B("📚 Manage Stories", "mng")]])

@bot.on_message(filters.private & filters.text & ~filters.command(["start", "admin"]))
async def text(c, m):
    uid, t = m.from_user.id, m.text.strip()
    if uid in st: return await flow(m)
    r = sr.get(uid)
    if r and t in ("⬅️ Back", "Next ➡️", "❌ Close"):
        if t == "❌ Close":
            sr.pop(uid); return await m.reply("Closed.", reply_markup=ReplyKeyboardRemove())
        r["p"] += 1 if t.startswith("Next") else -1
        return await m.reply(f"Page {r['p'] + 1}", reply_markup=search_kb(uid))
    s = await S.find_one({"name": t})
    if s: return await send_story(m, s["_id"])
    res = [x["name"] async for x in S.find({"name": {"$regex": re.escape(t), "$options": "i"}}).sort("updated", -1)]
    if not res: return await m.reply("❌ Koi story nahi mili.")
    sr[uid] = {"n": res, "p": 0}
    await m.reply(f"🔎 {len(res)} result mile", reply_markup=search_kb(uid))


# ---------------- admin add-story flow ----------------
Q = {"name": "📝 Story ka naam?", "total": "🔢 Total episodes kitne?",
     "released": "📡 Ab tak kitne episodes aa chuke?", "desc": "📖 Description bhejo.",
     "photo": "🖼 Story ki photo bhejo.", "bname": "🔘 Button ka naam? (jaise Episode 1 to 10)",
     "burl": "🔗 Is button ka link bhejo.", "elink": "🎧 Complete story ka external link bhejo."}

async def ask(uid, text, kb=None):
    s = st[uid]
    if s.get("msg"):
        try: await s["msg"].delete()
        except Exception: pass
    s["msg"] = await bot.send_message(uid, text, reply_markup=kb)

async def go(uid, step):
    st[uid]["step"] = step
    if step == "platform": await ask(uid, "📺 Platform chuno:", IK([[B(p, "pf:" + p)] for p in C.PLATFORMS]))
    elif step == "lang": await ask(uid, "🌐 Language (medium) chuno:", IK([[B(l, "lg:" + l)] for l in C.LANGS]))
    elif step == "status": await ask(uid, "Story ongoing hai ya completed?",
                                     IK([[B("🔄 Ongoing", "stt:ongoing"), B("✅ Completed", "stt:completed")]]))
    elif step == "more": await ask(uid, "✅ Button save ho gaya.", IK([[B("➕ Add more button", "more"), B("✅ Done", "done")]]))
    else: await ask(uid, Q[step])

async def flow(m):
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

@bot.on_message(filters.private & filters.photo)
async def photo(c, m):
    uid = m.from_user.id
    if uid in st and st[uid]["step"] == "photo":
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
        await S.insert_one(d)
    b, a = links(code)
    await bot.send_message(uid, f"✅ Story save ho gayi!\n\n🤖 Bot link:\n{b}\n\n📱 Mini App link:\n{a}", disable_web_page_preview=True)


# ---------------- callbacks ----------------
@bot.on_callback_query()
async def cb(c, q):
    uid, d, m = q.from_user.id, q.data, q.message
    if d.startswith("sv:"): return await send_story(m, d[3:])
    if d.startswith(("pg:", "all:")):
        p = d.split(":"); s = await S.find_one({"_id": p[1]})
        return await m.edit_reply_markup(story_kb(s, int(p[2]) if p[0] == "pg" else 0, p[0] == "all"))
    if d in ("tr", "lt"):
        L = [x async for x in S.find().sort("views" if d == "tr" else "updated", -1).limit(10)]
        rows = [[B(f"{i + 1}. {x['name']}", "sv:" + x["_id"])] for i, x in enumerate(L)]
        return await m.reply("🔥 Trending" if d == "tr" else "🆕 Latest", reply_markup=IK(rows))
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
        await S.delete_one({"_id": d[3:]}); pc.pop(d[3:], None); return await m.edit_text("🗑 Delete ho gayi.")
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


# ---------------- web server / Mini App API ----------------
def verify(init):
    try:
        p = dict(parse_qsl(init, keep_blank_values=True)); h = p.pop("hash")
        chk = "\n".join(f"{k}={v}" for k, v in sorted(p.items()))
        key = hmac.new(b"WebAppData", C.BOT_TOKEN.encode(), hashlib.sha256).digest()
        if hmac.new(key, chk.encode(), hashlib.sha256).hexdigest() == h: return json.loads(p["user"])
    except Exception: pass

def out(x): x["id"] = x.pop("_id"); return x
J = web.json_response

async def api_list(r):
    q, sort = r.query.get("q", ""), r.query.get("sort", "new")
    f = {"name": {"$regex": re.escape(q), "$options": "i"}} if q else {}
    cur = S.find(f, {"buttons": 0, "photo": 0}).sort("views" if sort == "trending" else "updated", -1).limit(50)
    return J([out(x) async for x in cur])

async def api_story(r):
    s = await S.find_one_and_update({"_id": r.match_info["c"]}, {"$inc": {"views": 1}}, projection={"photo": 0})
    return J(out(s)) if s else J({}, status=404)

async def api_me(r):
    u = verify(r.headers.get("X-Init", ""))
    if not u: return J({}, status=401)
    d = await U.find_one_and_update({"_id": u["id"]}, {"$setOnInsert": {"theme": "dark", "joined": time.time()}},
                                    upsert=True, return_document=ReturnDocument.AFTER)
    return J({"id": u["id"], "name": u.get("first_name", ""), "username": u.get("username", ""),
              "photo": u.get("photo_url", ""), "theme": d["theme"], "joined": d["joined"],
              "base": f"https://t.me/{C.BOT_USERNAME}/{C.APP_SHORT}"})

async def api_theme(r):
    u = verify(r.headers.get("X-Init", ""))
    if not u: return J({}, status=401)
    th = (await r.json()).get("theme")
    if th in ("dark", "light", "pink"): await U.update_one({"_id": u["id"]}, {"$set": {"theme": th}})
    return J({"ok": 1})

async def photo_route(r):
    c = r.match_info["c"]
    if c not in pc:
        s = await S.find_one({"_id": c})
        if not s: return web.Response(status=404)
        pc[c] = (await bot.download_media(s["photo"], in_memory=True)).getvalue()
    return web.Response(body=pc[c], content_type="image/jpeg", headers={"Cache-Control": "public,max-age=86400"})

async def main():
    await bot.start()
    app = web.Application()
    app.add_routes([web.get("/", lambda r: web.Response(text="OK")),
                    web.get("/app", lambda r: web.FileResponse("app/index.html")),
                    web.static("/static", "app"),
                    web.get("/api/stories", api_list), web.get("/api/story/{c}", api_story),
                    web.get("/api/me", api_me), web.post("/api/theme", api_theme),
                    web.get("/photo/{c}", photo_route)])
    run = web.AppRunner(app); await run.setup()
    await web.TCPSite(run, "0.0.0.0", C.PORT).start()
    await idle()

if __name__ == "__main__":
    asyncio.get_event_loop().run_until_complete(main())
