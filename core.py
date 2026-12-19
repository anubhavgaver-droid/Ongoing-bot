import asyncio, datetime, html, logging, random, string, time
import aiohttp
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ReturnDocument
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup, WebAppInfo
from rapidfuzz import fuzz, process, utils
import config as C

db = AsyncIOMotorClient(C.MONGO_URI).storybot
S, U, V, SET, DEL = db.stories, db.users, db.views, db.settings, db.dels
VER, ST = db.verify, db.stats       # verification tokens, daily stats
bot = None                      # set by bot.py
st, sr = {}, {}                 # admin flow state, private search state
KB = {}                         # uid -> parts keyboard state
PENDING = {}                    # uid -> until when a verification is running (private search pauses)
CACHE = {}                      # short-lived API cache
CFG = {"autodel": 24,           # hours after which search results are deleted (0 = off)
       "verify": {"on": False, "domain": "", "key": "", "steps": 1, "hours": 24, "tut": ""},   # shortener token verification
       "files": {"db": 0, "protect": False, "ttl": 30},     # DB/index channel id, protect content, delete-after minutes
       "autorefresh": True}                                  # edit old group/channel posts when a story changes

async def save_cfg(key): await SET.update_one({"_id": key}, {"$set": {"v": CFG[key]}}, upsert=True)
LOG = {"chat": None}            # log channel id (kept in memory = no DB hit per log)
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

def story_kb(s):
    return IK([[B("📱 Open in Mini App", w=f"{C.BASE_URL}/app?s={s['_id']}")]])

def group_kb(s):
    b, a = links(s["_id"])
    return IK([[B("📱 Open in Mini App", u=a), B("🤖 Open in Bot", u=b)]])


# ---------- parts keyboard (custom reply keyboard, 2 x 2 grid, stays until closed) ----------
NAV_PREV, NAV_NEXT, NAV_ALL, NAV_PAGES, NAV_CLOSE, SEP = "◀️", "▶️", "👁 VIEW ALL", "↩️ PAGES", "❌", " · "

def part_label(s, b): return f"{b['t']}{SEP}{s['name']}"

def parts_text(s, note=None):
    f = CFG["files"]
    info = (f"⏳ Delivered files {f['ttl']:g} min baad delete ho jayengi" if f["ttl"] else "⏳ Auto-delete: OFF") + \
           f"\n🛡 Protection: {'ON (forward/save band)' if f['protect'] else 'OFF'}"
    return (f"📂 <b>SELECT FILES</b>\n🎧 <b>{html.escape(s['name'])}</b>\n\n" + (note + "\n\n" if note else "") +
            f"Which part would you like to receive?\nPlease use the keyboard options below.\n\n{info}")

def parts_markup(s, page=0, all_=False):
    items = list(enumerate(s["buttons"]))[::-1]                      # latest part first
    sl = items[:90] if all_ else items[page * 10:page * 10 + 10]     # 10 per page
    btns = [KeyboardButton(part_label(s, b)) for _, b in sl]
    rows = [btns[i:i + 2] for i in range(0, len(btns), 2)]
    if not all_ and len(items) > 10:
        rows.append([KeyboardButton(NAV_ALL)])
        nav = ([KeyboardButton(NAV_PREV)] if page > 0 else []) + ([KeyboardButton(NAV_NEXT)] if (page + 1) * 10 < len(items) else [])
        if nav: rows.append(nav)
    if all_: rows.append([KeyboardButton(NAV_PAGES)])
    rows.append([KeyboardButton(NAV_CLOSE)])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)

async def send_parts(m, s, page=0, all_=False, note=None):
    uid = m.chat.id; sr.pop(uid, None)
    if not s["buttons"]: return await m.reply("📭 Abhi is story ka koi part available nahi hai.")
    KB[uid] = {"code": s["_id"], "page": page, "all": all_}
    return await m.reply(parts_text(s, note), parse_mode=ParseMode.HTML, reply_markup=parts_markup(s, page, all_))


# ---------- fuzzy search ----------
_names = {"t": 0, "d": {}}
async def names():
    if time.time() - _names["t"] > 60:
        _names["d"] = {x["_id"]: x["name"] async for x in S.find({"_id": {"$type": "string"}, "name": {"$exists": True}}, {"name": 1})}
        _names["t"] = time.time()
    return _names["d"]

def bust(): _names["t"] = 0; CACHE.clear()

async def find(q, limit=10, cutoff=75):
    """returns [(name, score, code)] - exact name with some extra words around still matches"""
    return process.extract(q, await names(), scorer=fuzz.WRatio, processor=utils.default_process,
                           score_cutoff=cutoff, limit=limit)


# ---------- Telegram Bot API over one shared HTTP session (fast, no peer cache problems) ----------
_http = None
async def tg(method, **kw):
    global _http
    if _http is None or _http.closed: _http = aiohttp.ClientSession()
    async with _http.post(f"https://api.telegram.org/bot{C.BOT_TOKEN}/{method}", json=kw) as r:
        return await r.json()

async def http_get(url, params=None):
    global _http
    if _http is None or _http.closed: _http = aiohttp.ClientSession()
    async with _http.get(url, params=params, timeout=aiohttp.ClientTimeout(total=15)) as r:
        return await r.text()

async def tgsend(chat, text): return await tg("sendMessage", chat_id=chat, text=text[:4000], disable_web_page_preview=True)

async def init():
    await S.create_index("updated"); await S.create_index("views")
    await DEL.create_index("at")
    x = await SET.find_one({"_id": "log"}); LOG["chat"] = x and x.get("chat")
    x = await SET.find_one({"_id": "autodel"}); CFG["autodel"] = x.get("h", 24) if x else 24
    for k in ("verify", "files"):
        x = await SET.find_one({"_id": k})
        if x: CFG[k].update(x["v"])
    await VER.create_index("at", expireAfterSeconds=86400)
    x = await SET.find_one({"_id": "autorefresh"}); CFG["autorefresh"] = x["v"] if x else True

async def targets():
    x = await SET.find_one({"_id": "targets"}); return (x or {}).get("list", [])


# ---------- log channel (fire-and-forget: never slows the user) ----------
_sending = False
async def _log(text):
    global _sending
    _sending = True
    try: await tgsend(LOG["chat"], text)
    except Exception: pass
    finally: _sending = False

async def log(text):
    if LOG["chat"]: asyncio.create_task(_log(text))

class LogH(logging.Handler):       # forwards every ERROR in the bot to the log channel
    def emit(self, r):
        if r.levelno >= logging.ERROR and not _sending and LOG["chat"]:
            try: asyncio.get_event_loop().create_task(_log(f"#error\n{r.name}\n{self.format(r)[-900:]}"))
            except Exception: pass


# ---------- auto-delete of search results (stored in MongoDB, so restarts don't lose the schedule) ----------
async def _schedule(chat, msg):
    h = CFG["autodel"]
    if h: await DEL.insert_one({"chat": chat, "msg": msg, "at": time.time() + h * 3600})

async def schedule_after(chat, msg, secs):
    await DEL.insert_one({"chat": chat, "msg": msg, "at": time.time() + secs})

def keep(msg): asyncio.create_task(_schedule(msg.chat.id, msg.id))

async def schedule_regen(chat, code, idx, secs):
    await DEL.insert_one({"chat": chat, "msg": 0, "at": time.time() + secs, "regen": {"code": code, "idx": idx}})

async def sweeper():
    while True:
        try:
            due = [x async for x in DEL.find({"at": {"$lte": time.time()}}).limit(100)]
            done = []
            for x in due:
                if x.get("regen"):
                    g = x["regen"]
                    r = await tg("sendMessage", chat_id=x["chat"], text="🗑 Aapki file(s) delete ho gayi.\n\nDobara chahiye? Regenerate dabao.",
                                 reply_markup={"inline_keyboard": [[{"text": "♻️ Regenerate", "callback_data": f"rg:{g['code']}:{g['idx']}"}]]})
                else:
                    r = await tg("deleteMessage", chat_id=x["chat"], message_id=x["msg"])
                if r.get("error_code") == 429:
                    await asyncio.sleep(r.get("parameters", {}).get("retry_after", 5)); break
                done.append(x["_id"])           # done, or already gone / not allowed: either way stop retrying
            if done: await DEL.delete_many({"_id": {"$in": done}})
        except Exception: logging.exception("sweeper")
        await asyncio.sleep(60)


# ---------- story views: every view is counted per user ----------
async def track(u, s, where):
    if not u: return
    try:
        v = await V.find_one_and_update({"_id": f"{u.id}:{s['_id']}"},
            {"$inc": {"n": 1}, "$set": {"uid": u.id, "code": s["_id"], "t": time.time()}},
            upsert=True, return_document=ReturnDocument.AFTER)
        t = await U.find_one_and_update({"_id": u.id},
            {"$inc": {"views": 1}, "$setOnInsert": {"theme": "dark", "joined": time.time()}},
            upsert=True, return_document=ReturnDocument.AFTER)
        await log(f"#story_view\n👤 {u.first_name} ({u.id})\n📖 {s['name']}\n"
                  f"🔁 Is story ko: {v['n']} baar\n👁 Us user ke total views: {t['views']}\n📍 {where}")
    except Exception: logging.exception("track")

async def _bump(code): await S.update_one({"_id": code}, {"$inc": {"views": 1}})

async def send_story(m, code, group=False, auto=False):
    s = await S.find_one({"_id": code})
    if not s:
        if not group: await m.reply("❌ Story nahi mili.")
        return
    asyncio.create_task(_bump(code))
    x = await m.reply_photo(s["photo"], caption=cap(s), parse_mode=ParseMode.HTML,
                            reply_markup=group_kb(s) if group else story_kb(s))
    if auto: keep(x)
    if not group:
        y = await send_parts(m, s)
        if auto and y: keep(y)
    if m.from_user:        # anonymous admins / channel posts in groups have no user to count
        asyncio.create_task(track(m.from_user, s, f"group {m.chat.title}" if group else "bot"))


# ---------- notifications to groups / channels ----------
def notice(s, kind):
    h = html.escape
    state = "🏁 Story complete!" if s["status"] == "completed" else "🔄 Ongoing"
    d = s["desc"] if len(s["desc"]) < 450 else s["desc"][:450] + "…"
    L = ["🆕 <b>New Story Added!</b>" if kind == "new" else "🔔 <b>New Update!</b>", "",
         f"🎧 <b>{h(s['name'])}</b>", "",
         f"📺 <b>Platform:</b> {h(s['platform'])}", f"🌐 <b>Language:</b> {h(s['lang'])}",
         f"📊 <b>Status:</b> {state}", f"🎞 <b>Episodes:</b> {s['released']}/{s['total']}"]
    if kind != "new" and s["buttons"]: L.append(f"🆕 <b>Latest:</b> {h(s['buttons'][-1]['t'])}")
    return "\n".join(L + ["", f"📖 <i>{h(d)}</i>"])

def _kb(code):
    b, a = links(code)
    return {"inline_keyboard": [[{"text": "📱 Open in Mini App", "url": a}], [{"text": "🤖 Open in Bot", "url": b}]]}

async def _edit(s, p, kb):
    """Edit one old post in place. Returns 'ok', 'gone' (post deleted) or 'fail:<reason>'."""
    k = p["kind"] if len(s["buttons"]) == p["n"] else "update"
    r = await tg("editMessageCaption", chat_id=p["c"], message_id=p["m"], caption=notice(s, k),
                 parse_mode="HTML", reply_markup=kb)
    d = str(r.get("description", "")).lower()
    if r.get("ok") or "not modified" in d:
        p["kind"], p["n"] = k, len(s["buttons"]); return "ok"
    if r.get("error_code") == 429:
        await asyncio.sleep(r.get("parameters", {}).get("retry_after", 3)); return await _edit(s, p, kb)
    return "gone" if ("not found" in d or "can't be edited" in d) else "fail:" + d

async def refresh_posts(code):
    """Refresh every group/channel post of this story with the latest details. Returns (ok, failed, removed)."""
    s = await S.find_one({"_id": code})
    if not s or not s.get("posts"): return 0, 0, 0
    kb = _kb(code); ok = fail = gone = 0; keepers = []
    for p in s["posts"]:
        r = await _edit(s, p, kb)
        if r == "ok": ok += 1; keepers.append(p)
        elif r == "gone": gone += 1
        else: fail += 1; keepers.append(p)
        await asyncio.sleep(0.4)
    await S.update_one({"_id": code}, {"$set": {"posts": keepers}})
    return ok, fail, gone

_deb = {}
def touch(code):
    """Story changed: refresh its old posts shortly after (several quick edits = one refresh)."""
    if not CFG["autorefresh"]: return
    h = _deb.pop(code, None)
    if h: h.cancel()
    _deb[code] = asyncio.get_event_loop().call_later(5, lambda: asyncio.ensure_future(refresh_posts(code)))

async def notify(code, kind, tgs):
    """Post to the chosen chats. Where this story is already posted, the OLD post is refreshed instead of sending a new one."""
    s = await S.find_one({"_id": code}); kb = _kb(code)
    posts = s.get("posts", []); by = {p["c"]: p for p in posts}
    async def one(t):
        p = by.get(t["id"])
        if p:
            r = await _edit(s, p, kb)
            if r == "ok": return t, True, None
            if r != "gone": return t, False, r[5:]
            posts.remove(p)                                 # old post was deleted: send a fresh one
        r = await tg("sendPhoto", chat_id=t["id"], photo=s["photo"], caption=notice(s, kind), parse_mode="HTML", reply_markup=kb)
        if r.get("ok"): posts.append({"c": t["id"], "m": r["result"]["message_id"], "kind": kind, "n": len(s["buttons"])})
        return t, bool(r.get("ok")), r.get("description")
    res = await asyncio.gather(*[one(t) for t in tgs])
    await S.update_one({"_id": code}, {"$set": {"notified": True, "posts": posts}})
    await log(f"#notification\n📖 {s['name']}\n📤 {sum(1 for x in res if x[1])}/{len(res)} chats")
    return res
