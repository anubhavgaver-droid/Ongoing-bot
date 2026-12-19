import html, platform, time
from pymongo.errors import DuplicateKeyError
from pyrogram import Client, filters
from pyrogram.enums import ParseMode
from pyrogram.types import ReplyKeyboardRemove
import config as C
import core as K
from plugins.files import on_verify, request
from core import B, IK, U, S, owner, st, sr, log, send_story

H = ParseMode.HTML
LIST_PER = 8
TITLES = {"og": "🔄 Ongoing Stories", "cp": "✅ Completed Stories", "tr": "🔥 Trending Stories"}

# ---------- home page: clean, ongoing-story-board style ----------
def home_kb(is_owner):
    rows = [[B("📱 Open Story Board", w=f"{C.BASE_URL}/app")],
            [B("🔄 Ongoing", "ls:og:0"), B("✅ Completed", "ls:cp:0")],
            [B("🔥 Trending", "ls:tr:0"), B("🔎 How to Search", "how")],
            [B("✨ Features", "feat"), B("ℹ️ About", "about")]]
    if is_owner: rows.append([B("⚙️ Admin Panel", "adm")])
    return IK(rows)

async def welcome():
    on, dn, last = await K.home_stats()
    t = ("📚 <b>Ongoing Story Board</b>\n\n"
         "Apni pasandida audio stories ke naye episodes — ek hi jagah, sabse pehle.\n\n"
         f"🔄 <b>{on}</b> Ongoing   •   ✅ <b>{dn}</b> Completed")
    if last: t += f"\n🆕 Latest: <b>{html.escape(last['name'])}</b> — {html.escape(last['buttons'][-1]['t'])}"
    return t + "\n\n🔎 <i>Story ka naam likho, main dhoondh dunga.</i>"

REG = set()      # users already registered since boot: no DB call on repeat /start

async def register(u):
    """True only the first time this user ever starts the bot."""
    if u.id in REG: return False
    REG.add(u.id)
    r = await U.update_one({"_id": u.id, "reg": {"$ne": True}}, {"$set": {"reg": True, "name": u.first_name}})
    if r.modified_count: return True
    try:
        await U.insert_one({"_id": u.id, "reg": True, "name": u.first_name, "theme": "dark", "joined": time.time(), "views": 0})
        return True
    except DuplicateKeyError: return False

@Client.on_message(filters.command("start") & filters.private)
async def start(c, m):
    u = m.from_user; st.pop(u.id, None); sr.pop(u.id, None); K.KB.pop(u.id, None); K.PENDING.pop(u.id, None)
    if await register(u):
        await log(f"#new_user\n👤 {u.first_name} ({u.id}){' @' + u.username if u.username else ''}")
    arg = m.command[1] if len(m.command) > 1 else ""
    try:
        if arg.startswith("vf_"):
            _, tok, sk = arg.split("_"); return await on_verify(u.id, tok, sk)
        if arg.startswith("f_"):
            _, code, i = arg.split("_"); return await request(u.id, code, int(i))
        if arg.startswith("s_"):
            return await send_story(m, arg[2:])
    except ValueError:                           # broken / edited link
        return await m.reply("❌ Ye link sahi nahi hai. Story ka naam likh ke dobara dhoondho.")
    await m.reply(await welcome(), parse_mode=H, reply_markup=home_kb(u.id == C.OWNER_ID))

# ---------- story lists (Ongoing / Completed / Trending) ----------
async def story_list(kind, pg):
    f = {"_id": {"$type": "string"}, "name": {"$exists": True}}
    if kind != "tr": f["status"] = "ongoing" if kind == "og" else "completed"
    n = await S.count_documents(f)
    cur = S.find(f, {"name": 1, "released": 1, "total": 1, "views": 1}).sort("views" if kind == "tr" else "updated", -1)
    L = [x async for x in cur.skip(pg * LIST_PER).limit(LIST_PER)]
    if not L: return f"{TITLES[kind]}\n\nAbhi yahan koi story nahi hai.", IK([[B("⬅️ Back", "home")]])
    rows = [[B(f"{x['name'][:34]} • {x['released']}/{x['total']}", "st:" + x["_id"])] for x in L]
    nav = ([B("◀️ Prev", f"ls:{kind}:{pg - 1}")] if pg else []) + ([B("Next ▶️", f"ls:{kind}:{pg + 1}")] if (pg + 1) * LIST_PER < n else [])
    return f"<b>{TITLES[kind]}</b>  ({n})\n\nStory chuno 👇", IK(rows + ([nav] if nav else []) + [[B("⬅️ Back", "home")]])

@Client.on_callback_query(filters.regex(r"^(feat|about|home|how|ls:|st:)"))
async def pages(c, q):
    d, back = q.data, IK([[B("⬅️ Back", "home")]])
    if d == "home":
        return await q.message.edit_text(await welcome(), parse_mode=H, reply_markup=home_kb(q.from_user.id == C.OWNER_ID))
    if d.startswith("ls:"):
        _, kind, pg = d.split(":")
        txt, kb = await story_list(kind, int(pg)); return await q.message.edit_text(txt, parse_mode=H, reply_markup=kb)
    if d.startswith("st:"):
        await q.answer(); return await send_story(q.message, d[3:], auto=True, user=q.from_user)
    if d == "how":
        t = ("🔎 <b>How to Search</b>\n\n• Story ka naam bhejo — thode extra words bhi chalte hain\n"
             "• Group me bhi naam likho, main story card bhej dunga\n"
             "• Story khulne par <b>Open in Mini App</b> ya neeche ke keyboard se part chuno\n"
             "• Part chunne par file aa jayegi (verification ho to pehle wo)")
        return await q.message.edit_text(t, parse_mode=H, reply_markup=back)
    if d == "feat":
        t = ("✨ <b>Features</b>\n\n🔎 Smart search: naam ke saath thode extra words bhi chalte hain\n"
             "🔄 Ongoing / Completed / Trending lists\n👥 Group me bhi search\n📱 Mini App: Home, Explore, Trending, Profile\n"
             "🎨 Dark, Light aur Pink themes\n🔗 Har story ka share link (Bot aur Mini App)\n"
             "📃 Episodes 10-10 ke pages me, View All ke saath")
        return await q.message.edit_text(t, parse_mode=H, reply_markup=back)
    t = (f"ℹ️ <b>About Bot</b>\n\n📦 Version: {html.escape(C.VERSION)}\n🐍 Python: {platform.python_version()}\n"
         f"🧱 Based on: Pyrogram, MongoDB, aiohttp\n📱 Telegram Mini App: Yes\n\n👨‍💻 <b>Developer:</b> {html.escape(C.DEV_NAME)}")
    rows = ([[B("💬 Contact Developer", u=C.DEV_LINK)]] if C.DEV_LINK else []) + [[B("⬅️ Back", "home")]]
    await q.message.edit_text(t, parse_mode=H, reply_markup=IK(rows))

@Client.on_message(filters.command("cancel") & filters.private)
async def cancel(c, m):
    uid = m.from_user.id
    s, r = st.pop(uid, None), sr.pop(uid, None)
    if s and s.get("msg"):
        try: await s["msg"].delete()
        except Exception: pass
    await m.reply("❌ Cancel ho gaya." if (s or r) else "Abhi koi task nahi chal raha.", reply_markup=ReplyKeyboardRemove())
