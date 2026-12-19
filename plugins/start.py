import platform, time
from pymongo.errors import DuplicateKeyError
from pyrogram import Client, filters
from pyrogram.types import ReplyKeyboardRemove
import config as C
import core as K
from plugins.files import on_verify, request
from core import B, IK, U, owner, st, sr, log, send_story

def home_kb(is_owner):
    rows = [[B("📱 Open Mini App", w=f"{C.BASE_URL}/app")],
            [B("✨ Features", "feat"), B("👨‍💻 About & Developer", "about")]]
    if is_owner: rows.append([B("⚙️ Admin Panel", "adm")])
    return IK(rows)

WELCOME = ("👋 **Welcome to my Mini App!**\n\n🎧 Apni pasandida stories ke episodes yahan ek jagah paao.\n"
           "🔎 Story ka naam likho, main dhoondh dunga.")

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
    u = m.from_user; st.pop(u.id, None); sr.pop(u.id, None); K.PENDING.pop(u.id, None)
    if await register(u):
        await log(f"#new_user\n👤 {u.first_name} ({u.id}){' @' + u.username if u.username else ''}")
    if len(m.command) > 1 and m.command[1].startswith("vf_"):
        _, tok, sk = m.command[1].split("_"); return await on_verify(u.id, tok, sk)
    if len(m.command) > 1 and m.command[1].startswith("f_"):
        _, code, i = m.command[1].split("_"); return await request(u.id, code, int(i))
    if len(m.command) > 1 and m.command[1].startswith("s_"):
        return await send_story(m, m.command[1][2:])
    await m.reply(WELCOME, reply_markup=home_kb(u.id == C.OWNER_ID))

@Client.on_callback_query(filters.regex(r"^(feat|about|home)$"))
async def pages(c, q):
    back = IK([[B("⬅️ Back", "home")]])
    if q.data == "home":
        return await q.message.edit_text(WELCOME, reply_markup=home_kb(q.from_user.id == C.OWNER_ID))
    if q.data == "feat":
        t = ("✨ **Features**\n\n🔎 Smart search: naam ke saath thode extra words bhi chalte hain\n"
             "👥 Group me bhi search\n📱 Mini App: Home, Explore, Trending, Profile\n"
             "🎨 Dark, Light aur Pink themes\n🔗 Har story ka share link (Bot aur Mini App)\n"
             "📃 Episodes 10-10 ke pages me, View All ke saath")
        return await q.message.edit_text(t, reply_markup=back)
    t = (f"ℹ️ **About Bot**\n\n📦 Version: {C.VERSION}\n🐍 Python: {platform.python_version()}\n"
         f"🧱 Based on: Pyrogram, MongoDB, aiohttp\n📱 Telegram Mini App: Yes\n\n"
         f"👨‍💻 **Developer:** {C.DEV_NAME}")
    rows = ([[B("💬 Contact Developer", u=C.DEV_LINK)]] if C.DEV_LINK else []) + [[B("⬅️ Back", "home")]]
    await q.message.edit_text(t, reply_markup=IK(rows))

@Client.on_message(filters.command("cancel") & filters.private)
async def cancel(c, m):
    uid = m.from_user.id
    s, r = st.pop(uid, None), sr.pop(uid, None)
    if s and s.get("msg"):
        try: await s["msg"].delete()
        except Exception: pass
    await m.reply("❌ Cancel ho gaya." if (s or r) else "Abhi koi task nahi chal raha.", reply_markup=ReplyKeyboardRemove())
