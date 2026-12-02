import asyncio, html, logging, random, string, time
import aiohttp
from motor.motor_asyncio import AsyncIOMotorClient
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from rapidfuzz import fuzz, process, utils
import config as C

db = AsyncIOMotorClient(C.MONGO_URI).storybot
S, U, SET = db.stories, db.users, db.settings
bot = None                      # set by bot.py
st, sr = {}, {}                 # admin flow state, private search state
rid = lambda: "".join(random.choices(string.ascii_letters + string.digits, k=6))

async def _flow(_, __, m): return bool(m.from_user) and m.from_user.id in st
async def _owner(_, __, m): return bool(m.from_user) and m.from_user.id == C.OWNER_ID
flow, owner = filters.create(_flow), filters.create(_owner)


def B(t, d=None, u=None, w=None):
    return InlineKeyboardButton(t, callback_data=d, url=u, web_app=WebAppInfo(url=w) if w else None)

def IK(rows): return InlineKeyboardMarkup(rows)

def links(c):
    return (f"https://t.me/{C.BOT_USERNAME}?start=s_{c}",
            f"https://t.me/{C.BOT_USERNAME}/{C.APP_SHORT}?startapp={c}")

def cap(s):
    h = html.escape
    state = "✅ Completed" if s["status"] == "completed" else "🔄 Ongoing"
    d = s["desc"] if len(s["desc"]) < 600 else s["desc"][:600] + "…"
    return (f"🎧 <b>{h(s['name'])}</b>\n\n📺 <b>Platform:</b> {h(s['platform'])}\n🌐 <b>Language:</b> {h(s['lang'])}\n"
            f"📊 <b>Status:</b> {state}\n🎞 <b>Episodes:</b> {s['released']}/{s['total']}\n\n📖 <i>{h(d)}</i>")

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

def group_kb(s):
    b, a = links(s["_id"])
    return IK([[B("📱 Open in Mini App", u=a), B("🤖 Open in Bot", u=b)]])


# ---------- fuzzy search ----------
_names = {"t": 0, "d": {}}
async def names():
    if time.time() - _names["t"] > 60:
        _names["d"] = {x["_id"]: x["name"] async for x in S.find({"_id": {"$type": "string"}, "name": {"$exists": True}}, {"name": 1})}
        _names["t"] = time.time()
    return _names["d"]

def bust(): _names["t"] = 0

async def find(q, limit=10, cutoff=75):
    """returns [(name, score, code)] - exact name with some extra words around still matches"""
    return process.extract(q, await names(), scorer=fuzz.WRatio, processor=utils.default_process,
                           score_cutoff=cutoff, limit=limit)


# ---------- log channel ----------
_sending = False
async def log(text):
    global _sending
    s = await SET.find_one({"_id": "log"})
    if not s: return
    _sending = True
    try: await tgsend(s["chat"], text)
    except Exception: pass
    finally: _sending = False

async def tgsend(chat, text):      # plain Bot API call: works even after restart (no peer cache needed)
    async with aiohttp.ClientSession() as ses:
        async with ses.post(f"https://api.telegram.org/bot{C.BOT_TOKEN}/sendMessage",
                            json={"chat_id": chat, "text": text[:4000], "disable_web_page_preview": True}) as r:
            return await r.json()

class LogH(logging.Handler):       # forwards every ERROR in the bot to the log channel
    def emit(self, r):
        if r.levelno >= logging.ERROR and not _sending:
            try: asyncio.get_event_loop().create_task(log(f"#error\n{r.name}\n{self.format(r)[-900:]}"))
            except Exception: pass

async def send_story(m, code, group=False):
    s = await S.find_one_and_update({"_id": code}, {"$inc": {"views": 1}})
    if not s:
        if not group: await m.reply("❌ Story nahi mili.")
        return
    await m.reply_photo(s["photo"], caption=cap(s), parse_mode=ParseMode.HTML, reply_markup=group_kb(s) if group else story_kb(s))
    u = m.from_user
    where = f"group {m.chat.title}" if group else "bot"
    await log(f"#story_view\n👤 {u.first_name} ({u.id})\n📖 {s['name']}\n📍 {where}")
