import asyncio, datetime, html, logging, random, re, string, time
import aiohttp
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ReturnDocument
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup, WebAppInfo
from rapidfuzz import fuzz, process, utils
import config as C
from ui import sc, T, bq, panel

db = AsyncIOMotorClient(C.MONGO_URI).storybot
S, U, V, SET, DEL = db.stories, db.users, db.views, db.settings, db.dels
VER, ST, IDX, PAY, STR, FOL = db.verify, db.stats, db.idxm, db.pay, db.stream, db.follows   # verification tokens, daily stats, media seen in the index channel
bot = None                      # set by bot.py
st, sr = {}, {}                 # admin flow state, private search state
KB = {}                         # uid -> parts keyboard state
PW = {}                         # uid -> user who is about to send a payment screenshot
PENDING = {}                    # uid -> until when a verification is running (private search pauses)
CACHE = {}                      # short-lived API cache
CFG = {"autodel": 86400,        # SECONDS after which search results are deleted (0 = off)
       "verify": {"on": False, "domain": "", "key": "", "steps": 1, "valid_s": 86400, "gaps": [0, 0], "tut": "", "hide": True},      # ONGOING stories
       "verify2": {"on": False, "domain": "", "key": "", "steps": 1, "valid_s": 43200, "gaps": [0, 0], "tut": "", "hide": True},    # COMPLETED stories (own shortener, steps, gaps, validity)
       #   steps   = how many shortener verifications (1, 2 or 3)
       #   gaps    = seconds of free access after step 1 and after step 2, before the next step is asked (0 = ask at once)
       #   valid_s = seconds of free access after the LAST step
       "files": {"db": 0, "protect": False, "ttl_s": 1800},   # DB/index channel id, protect content, delete-after SECONDS (0 = never)
       "premium": {"on": True, "plans": [], "upi": "", "qr": "",          # plans: [{"id","name","days","price"}]
                   "remind": True,
                   "details": "⏭ No verification links, ever\n📤 Forwarding and saving allowed\n♾ Files stay in your chat (no auto-delete)\n🎬 Streaming player with speed control and sleep timer",
                   "perks": {"skipver": True, "fwd": True, "nodel": False, "stream": True}},
       "autorefresh": True}                                  # edit old group/channel posts when a story changes

async def save_cfg(key): await SET.update_one({"_id": key}, {"$set": {"v": CFG[key]}}, upsert=True)
LOG = {"chat": None}            # log channel id (kept in memory = no DB hit per log)
rid = lambda: "".join(random.choices(string.ascii_letters + string.digits, k=6))

# ---------- India time (Asia/Kolkata, UTC+5:30, no daylight saving) ----------
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30), "IST")
def ist(ts=None): return datetime.datetime.fromtimestamp(ts if ts is not None else time.time(), IST)
def today(): return ist().strftime("%Y-%m-%d")
def fmt_ist(ts): return ist(ts).strftime("%d %b, %I:%M %p").lstrip("0") + " IST"

# ---------- custom durations: "45m", "2h", "1d", "1d 12h", "90 min", "off" ----------
_U = {"s": 1, "sec": 1, "secs": 1, "second": 1, "seconds": 1, "m": 60, "min": 60, "mins": 60, "minute": 60, "minutes": 60,
      "h": 3600, "hr": 3600, "hrs": 3600, "hour": 3600, "hours": 3600, "ghanta": 3600, "ghante": 3600,
      "d": 86400, "day": 86400, "days": 86400, "din": 86400}
_P = re.compile(r"(\d+(?:\.\d+)?)\s*([a-z]+)")

def parse_dur(text, default="m"):
    """text -> seconds (int), or None when it cannot be understood. A bare number uses the `default` unit."""
    t = (text or "").strip().lower().replace(",", " ")
    if t in ("off", "no", "never", "instant", "now"): return 0
    if re.fullmatch(r"\d+(?:\.\d+)?", t): return int(float(t) * _U[default])
    left = _P.sub("", t).replace("and", "").replace("aur", "").strip()
    parts = _P.findall(t)
    if left or not parts or any(u not in _U for _, u in parts): return None
    return int(sum(float(n) * _U[u] for n, u in parts))

def fmt_dur(sec):
    sec = int(sec or 0)
    if sec <= 0: return "0"
    d, r = divmod(sec, 86400); h, r = divmod(r, 3600); m, s = divmod(r, 60)
    out = [f"{d}d" if d else "", f"{h}h" if h else "", f"{m}m" if m else "", f"{s}s" if s and not (d or h) else ""]
    return " ".join(x for x in out if x)

_tasks = set()
def bg(coro):
    """fire-and-forget that keeps a reference (Python may otherwise drop a running task)"""
    t = asyncio.ensure_future(coro); _tasks.add(t); t.add_done_callback(_tasks.discard); return t      # ensure_future accepts coroutines AND Motor's Future results

async def _flow(_, __, m): return bool(m.from_user) and m.from_user.id in st
async def _owner(_, __, m): return bool(m.from_user) and m.from_user.id == C.OWNER_ID
flow, owner = filters.create(_flow), filters.create(_owner)


try: from pyrogram.enums import ButtonStyle          # coloured inline buttons (Kurigram / Bot API 9.4+)
except ImportError: ButtonStyle = None

_RED = ("cancel", "delete", "remove", "stop", "clear", "reject")
_GREEN = ("get ", "verify", "done", "send", "save", "confirm", "episodes", "regenerate", "refresh")

def auto_style(t, raw=False):
    """primary (blue) by default, danger (red) for destructive / OFF buttons, success (green) for confirm / ON buttons"""
    l = t.lower()
    if raw: return "danger" if t.startswith("❌") else "success" if t.startswith("✅") else "primary"
    if "❌" in t or any(w in l for w in _RED): return "danger"
    if "✅" in t or t.startswith("📥") or any(w in l for w in _GREEN): return "success"
    return "primary"

def B(t, d=None, u=None, w=None, raw=False, style=None):
    """inline button; small-caps label unless raw=True (story / part names stay as they are); coloured automatically"""
    kw = dict(callback_data=d, url=u, web_app=WebAppInfo(url=w) if w else None)
    if ButtonStyle:
        kw["style"] = getattr(ButtonStyle, (style or auto_style(t, raw)).upper(), None)
    try: return InlineKeyboardButton(t if raw else sc(t), **kw)
    except TypeError: kw.pop("style", None); return InlineKeyboardButton(t if raw else sc(t), **kw)   # older library: no colours

def IK(rows): return InlineKeyboardMarkup(rows)

def links(c):
    return (f"https://t.me/{C.BOT_USERNAME}?start=s_{c}",
            f"https://t.me/{C.BOT_USERNAME}/{C.APP_SHORT}?startapp={c}")

def cap(s):
    h = html.escape
    state = "✅ Completed" if s["status"] == "completed" else "🔄 Ongoing"
    d = s["desc"] if len(s["desc"]) < 600 else s["desc"][:600] + "…"
    info = T("📺 <b>Platform:</b> {p}\n🌐 <b>Language:</b> {l}\n📊 <b>Status:</b> {st}\n🎞 <b>Episodes:</b> {r}/{t}",
             p=h(s["platform"]), l=h(s["lang"]), st=sc(state), r=s["released"], t=s["total"])
    return f"🎧 <b>{h(s['name'])}</b>\n\n{bq(info)}\n\n{bq('📖 ' + h(d), True)}"

def story_kb(s, following=False):
    rows = [[B("📱 Open in Mini App", w=f"{C.BASE_URL}/app?s={s['_id']}", style="primary")]]
    if s["buttons"]: rows.append([B("📥 Get Episodes", "ge:" + s["_id"], style="success")])    # the episode keyboard opens only on tap
    rows.append([B("🔕 Unfollow Story", "uf:" + s["_id"], style="danger") if following else B("🔔 Follow Story", "fo:" + s["_id"], style="primary")])
    return IK(rows)

def group_kb(s):
    b, a = links(s["_id"])
    return IK([[B("📱 Open in Mini App", u=a, style="primary"), B("🤖 Open in Bot", u=b, style="success")]])


# ---------- parts keyboard (custom reply keyboard, 2 x 2 grid, stays until closed) ----------
NAV_PREV, NAV_NEXT, NAV_ALL, NAV_PAGES, NAV_CLOSE, SEP = "◀️", "▶️", "👁 VIEW ALL", "↩️ PAGES", "❌", " · "
NAV_FULL = "📦 GET FULL EPISODES"        # sends every part, first to latest, in one go
PER, PER_ALL = 10, 60            # parts per page / per page in "view all" (a reply keyboard can hold ~100 buttons)

def part_label(s, b): return f"{b['t']}{SEP}{s['name']}"

def n_pages(s, all_=False): return max(1, -(-len(s["buttons"]) // (PER_ALL if all_ else PER)))

def parts_text(s, note=None):
    f = CFG["files"]
    life = T("⏳ Files auto-delete after <b>{t}</b>", t=fmt_dur(f["ttl_s"])) if f["ttl_s"] else T("⏳ Auto-delete: <b>off</b>")
    prot = T("🛡 Protection: <b>{p}</b>", p=sc("ON" if f["protect"] else "OFF"))
    body = T("Choose the part you want from the keyboard below.") + f"\n\n{life}\n{prot}"
    return (f"📂 <b>{sc('Select Files')}</b>\n🎧 <b>{html.escape(s['name'])}</b>\n\n" + (note + "\n\n" if note else "") + bq(body))

def parts_markup(s, page=0, all_=False):
    """returns (keyboard, {button text -> part index})"""
    items = list(enumerate(s["buttons"]))[::-1]                      # latest part first
    per = PER_ALL if all_ else PER; page = max(0, min(page, n_pages(s, all_) - 1))
    sl = items[page * per:(page + 1) * per]
    seen, mp, btns = set(), {}, []
    for i, b in sl:
        lab = part_label(s, b)
        if lab in seen: lab += f" #{i + 1}"                           # two parts with the same name stay separate
        seen.add(lab); mp[lab] = i; btns.append(KeyboardButton(lab))
    rows = [btns[i:i + 2] for i in range(0, len(btns), 2)]
    nav = ([KeyboardButton(NAV_PREV)] if page > 0 else []) + ([KeyboardButton(NAV_NEXT)] if (page + 1) * per < len(items) else [])
    if nav: rows.append(nav)
    if all_: rows.append([KeyboardButton(NAV_PAGES)])
    elif len(items) > PER: rows.append([KeyboardButton(NAV_ALL)])
    rows.append([KeyboardButton(NAV_FULL)])
    rows.append([KeyboardButton(NAV_CLOSE)])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True), mp

async def send_parts(m, s, page=0, all_=False, note=None):
    uid = m.chat.id; sr.pop(uid, None)
    if not s["buttons"]: return await m.reply(T("📭 No parts are available for this story yet."), parse_mode=ParseMode.HTML)
    page = max(0, min(page, n_pages(s, all_) - 1))
    kb, mp = parts_markup(s, page, all_)
    KB[uid] = {"code": s["_id"], "page": page, "all": all_, "map": mp}
    if note is None and n_pages(s, all_) > 1: note = T("📃 {w} {a}/{b}", w="All Parts" if all_ else "Page", a=page + 1, b=n_pages(s, all_))
    return await m.reply(parts_text(s, note), parse_mode=ParseMode.HTML, reply_markup=kb)


# ---------- fuzzy search ----------
_names = {"t": 0, "d": {}}
async def names():
    if time.time() - _names["t"] > 60:
        _names["d"] = {x["_id"]: x["name"] async for x in S.find({"_id": {"$type": "string"}, "name": {"$exists": True}}, {"name": 1})}
        _names["t"] = time.time()
    return _names["d"]

def bust(): _names["t"] = 0; _hs["t"] = 0; CACHE.clear()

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

try:                                   # "no link preview" option: its name differs between Pyrogram / Kurigram versions
    from pyrogram.types import LinkPreviewOptions
    NOPREV = {"link_preview_options": LinkPreviewOptions(is_disabled=True)}
except ImportError:
    NOPREV = {"disable_web_page_preview": True}

async def tgsend(chat, text): return await tg("sendMessage", chat_id=chat, text=text[:4000], disable_web_page_preview=True)

async def init():
    await S.create_index("updated"); await S.create_index("views")
    await DEL.create_index("at")
    await IDX.create_index("at", expireAfterSeconds=172800)
    await STR.create_index("at", expireAfterSeconds=172800)
    x = await SET.find_one({"_id": "log"}); LOG["chat"] = x and x.get("chat")
    x = await SET.find_one({"_id": "autodel"})
    CFG["autodel"] = (x.get("s") if x.get("s") is not None else x.get("h", 24) * 3600) if x else 86400   # old docs stored hours
    for k in ("verify", "verify2", "files", "premium"):
        x = await SET.find_one({"_id": k})
        if x: CFG[k].update(x["v"])
    for k, d in {"skipver": True, "fwd": True, "nodel": False, "stream": True}.items(): CFG["premium"]["perks"].setdefault(k, d)
    await U.create_index("pu"); await FOL.create_index("code"); await FOL.create_index("uid")
    v, f = CFG["verify"], CFG["files"]                  # old settings stored hours / minutes: convert once
    if "hours" in v: v["valid_s"] = int(v.pop("hours") * 3600)
    if "ttl" in f: f["ttl_s"] = int(f.pop("ttl") * 60)
    for v in (CFG["verify"], CFG["verify2"]):
        v["steps"] = min(3, max(1, int(v.get("steps", 1)))); v["gaps"] = (list(v.get("gaps", [])) + [0, 0])[:2]
    await VER.create_index("at", expireAfterSeconds=86400)
    x = await SET.find_one({"_id": "autorefresh"}); CFG["autorefresh"] = x["v"] if x else True

# ---------- follow story ----------
async def is_following(uid, code): return bool(await FOL.find_one({"_id": f"{uid}:{code}"}, {"_id": 1}))

async def set_follow(uid, code, on):
    if on: await FOL.update_one({"_id": f"{uid}:{code}"}, {"$set": {"uid": uid, "code": code, "at": time.time()}}, upsert=True)
    else: await FOL.delete_one({"_id": f"{uid}:{code}"})

async def notify_followers(code, labels):
    """DM everyone who follows the story: new part(s) were added"""
    s = await S.find_one({"_id": code}, {"photo": 0})
    if not s or not labels: return
    names = "\n".join(T("🆕 <b>{l}</b>", l=html.escape(x)) for x in labels[:6]) + (T("\n… and {n} more", n=len(labels) - 6) if len(labels) > 6 else "")
    text = panel("🔔 New Episode Added", f"🎧 <b>{html.escape(s['name'])}</b>\n{names}\n" + T("🎞 Episodes: {r}/{t}", r=s["released"], t=s["total"]),
                 T("You get this because you follow this story."))
    kb = {"inline_keyboard": [[{"text": sc("📖 Open Story"), "style": "success", "callback_data": "st:" + code}],
                              [{"text": sc("🔕 Unfollow"), "style": "danger", "callback_data": f"uf:{code}:n"}]]}
    sent = gone = 0
    async for f in FOL.find({"code": code}, {"uid": 1}):
        for _ in range(2):
            r = await tg("sendMessage", chat_id=f["uid"], text=text, parse_mode="HTML", reply_markup=kb)
            if r.get("error_code") == 429: await asyncio.sleep(r.get("parameters", {}).get("retry_after", 3) + 1); continue
            break
        if r.get("ok"): sent += 1
        elif r.get("error_code") in (400, 403): await FOL.delete_one({"_id": f["_id"]}); gone += 1     # blocked the bot / deleted account
        await asyncio.sleep(0.05)
    await log(f"#follow_alert\n📖 {s['name']}\n🆕 {', '.join(labels)}\n📤 Sent: {sent}   🚫 Removed (blocked): {gone}")

# ---------- premium expiry reminders ----------
async def _remind(flt, flag, kind):
    now = time.time()
    async for u in U.find({**flt, "$expr": {"$ne": ["$" + flag, "$pu"]}}, {"pu": 1}).limit(500):
        until = u["pu"]; days = max(1, -(-int(until - now) // 86400))
        if kind == "soon":
            txt = panel("⏳ Premium Expiring Soon", T("Your premium ends in <b>{n}</b> day(s).\n🕒 <b>Ends:</b> {u}", n=days, u=fmt_ist(until)),
                        T("Renew now to keep skipping verification, streaming and your other perks."))
        else:
            txt = panel("⌛ Premium Expired", T("Your premium plan ended on {u}.", u=fmt_ist(until)), T("Renew to get your perks back."))
        mark = {flag: until, **({"pr3": until} if flag == "pr1" else {})}
        await U.update_one({"_id": u["_id"]}, {"$set": mark})         # marked first: never reminded twice for the same expiry
        try: await bot.send_message(u["_id"], txt, reply_markup=IK([[B("💎 Renew Premium", "pu:new", style="success")]]))
        except Exception: pass
        await asyncio.sleep(0.05)

async def premium_reminders():
    while True:
        try:
            p = CFG["premium"]
            if p["on"] and p.get("remind", True):
                now = time.time()
                await _remind({"pu": {"$gt": now, "$lte": now + 86400}}, "pr1", "soon")             # last day
                await _remind({"pu": {"$gt": now + 86400, "$lte": now + 3 * 86400}}, "pr3", "soon")  # 3 days before
                await _remind({"pu": {"$gt": now - 86400, "$lte": now}}, "pre", "expired")          # just expired
        except Exception: logging.exception("premium_reminders")
        await asyncio.sleep(1800)

# ---------- premium ----------
async def is_premium(uid):
    if not CFG["premium"]["on"]: return False
    u = await U.find_one({"_id": uid}, {"pu": 1})
    return bool(u) and u.get("pu", 0) > time.time()

async def perk(uid, name):
    """True when premium is ON, the user is premium and this perk is switched on"""
    return bool(CFG["premium"]["perks"].get(name)) and await is_premium(uid)

async def grant(uid, secs):
    """adds `secs` of premium (extends an active plan); returns the new expiry timestamp"""
    u = await U.find_one({"_id": uid}, {"pu": 1}) or {}
    until = max(time.time(), u.get("pu", 0)) + secs
    await U.update_one({"_id": uid}, {"$set": {"pu": until}}, upsert=True)
    return until

async def set_autodel(secs):
    CFG["autodel"] = int(secs)
    await SET.update_one({"_id": "autodel"}, {"$set": {"s": int(secs)}}, upsert=True)

_hs = {"t": 0, "d": None}
async def home_stats():
    """(ongoing, completed, latest story) for the home page, cached for a minute"""
    if time.time() - _hs["t"] > 60 or _hs["d"] is None:
        f = {"_id": {"$type": "string"}, "name": {"$exists": True}}
        on, dn = await S.count_documents({**f, "status": "ongoing"}), await S.count_documents({**f, "status": "completed"})
        last = await S.find_one({**f, "buttons.0": {"$exists": True}}, {"name": 1, "buttons": 1}, sort=[("updated", -1)])
        _hs["d"], _hs["t"] = (on, dn, last), time.time()
    return _hs["d"]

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


# ---------- auto-delete (stored in MongoDB, so restarts don't lose the schedule) ----------
async def _schedule(chat, msg):
    sec = CFG["autodel"]
    if sec: await DEL.insert_one({"chat": chat, "msg": msg, "at": time.time() + sec})

async def schedule_after(chat, msg, secs):
    await DEL.insert_one({"chat": chat, "msg": msg, "at": time.time() + secs})

async def schedule_many(chat, msgs, secs):
    if msgs: await DEL.insert_many([{"chat": chat, "msg": i, "at": time.time() + secs} for i in msgs])

def keep(msg):
    if msg: bg(_schedule(msg.chat.id, msg.id))

async def schedule_regen(chat, code, idx, secs):
    await DEL.insert_one({"chat": chat, "msg": 0, "at": time.time() + secs, "regen": {"code": code, "idx": idx}})

async def _sweep_one(x, sem):
    async with sem:
        try:
            if x.get("regen"):
                g = x["regen"]
                return x["_id"], await tg("sendMessage", chat_id=x["chat"], text=panel("🗑 Files Deleted", T("Your files were removed automatically.\nTap below if you need them again."), "", False), parse_mode="HTML",
                                          reply_markup={"inline_keyboard": [[{"text": sc("♻️ Regenerate"), "style": "success", "callback_data": f"rg:{g['code']}:{g['idx']}"}]]})
            return x["_id"], await tg("deleteMessage", chat_id=x["chat"], message_id=x["msg"])
        except Exception:
            return x["_id"], {"error_code": 599}              # network problem: try again next round

async def sweeper():
    sem = asyncio.Semaphore(10)
    while True:
        busy = False
        try:
            due = [x async for x in DEL.find({"at": {"$lte": time.time()}}).sort("at", 1).limit(300)]
            busy = len(due) >= 300                        # backlog: do not wait before the next round
            res = await asyncio.gather(*[_sweep_one(x, sem) for x in due])
            done, wait = [], 0
            for i, r in res:
                ec = r.get("error_code")
                if ec == 429: wait = max(wait, r.get("parameters", {}).get("retry_after", 5))
                elif ec and ec >= 500: pass               # Telegram/network hiccup: keep it, retry next round
                else: done.append(i)                      # deleted, or already gone / not allowed: stop retrying
            if done: await DEL.delete_many({"_id": {"$in": done}})
            if wait: await asyncio.sleep(min(wait, 30))
        except Exception: logging.exception("sweeper")
        await asyncio.sleep(2 if busy else 20)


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
                  f"🔁 Opened this story: {v['n']} time(s)\n👁 User's total views: {t['views']}\n📍 {where}")
    except Exception: logging.exception("track")

async def _bump(code): await S.update_one({"_id": code}, {"$inc": {"views": 1}})

async def send_story(m, code, group=False, auto=False, user=None):
    s = await S.find_one({"_id": code})
    if not s:
        if not group: await m.reply(T("❌ Story not found."), parse_mode=ParseMode.HTML)
        return
    bg(_bump(code))
    u = user or m.from_user
    following = bool(u) and not group and await is_following(u.id, code)
    x = await m.reply_photo(s["photo"], caption=cap(s), parse_mode=ParseMode.HTML,
                            reply_markup=group_kb(s) if group else story_kb(s, following))
    if auto: keep(x)                                        # no episode keyboard yet: the user opens it with "Get Episodes"
    if u and not u.is_bot:        # anonymous admins / channel posts in groups have no user to count
        bg(track(u, s, f"group {m.chat.title}" if group else "bot"))


# ---------- notifications to groups / channels ----------
def notice(s, kind):
    h = html.escape
    state = "🏁 Story Complete!" if s["status"] == "completed" else "🔄 Ongoing"
    d = s["desc"] if len(s["desc"]) < 450 else s["desc"][:450] + "…"
    L = [T("📺 <b>Platform:</b> {p}", p=h(s["platform"])), T("🌐 <b>Language:</b> {l}", l=h(s["lang"])),
         T("📊 <b>Status:</b> {s}", s=sc(state)), T("🎞 <b>Episodes:</b> {r}/{t}", r=s["released"], t=s["total"])]
    if kind != "new" and s["buttons"]: L.append(T("🆕 <b>Latest:</b> {x}", x=h(s["buttons"][-1]["t"])))
    head = sc("🆕 New Story Added!" if kind == "new" else "🔔 New Update!")
    return f"<b>{head}</b>\n\n🎧 <b>{h(s['name'])}</b>\n\n{bq(chr(10).join(L))}\n\n{bq('📖 ' + h(d), True)}"

def _kb(code):
    b, a = links(code)
    return {"inline_keyboard": [[{"text": sc("📱 Open in Mini App"), "style": "primary", "url": a}], [{"text": sc("🤖 Open in Bot"), "style": "success", "url": b}]]}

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
    await log(f"#notification\n📖 {s['name']}\n📤 Sent to {sum(1 for x in res if x[1])}/{len(res)} chats")
    return res
