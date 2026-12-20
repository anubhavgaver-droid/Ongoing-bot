import html, platform, time
from pymongo.errors import DuplicateKeyError
from pyrogram import Client, filters
from pyrogram.enums import ParseMode
from pyrogram.types import ReplyKeyboardRemove
import config as C
import core as K
from plugins.files import on_verify, request
from core import B, IK, U, S, owner, st, sr, log, send_story, send_parts, keep
from ui import T, bq, panel, sc

H = ParseMode.HTML
LIST_PER = 8
TITLES = {"og": "🔄 Ongoing Stories", "cp": "✅ Completed Stories", "tr": "🔥 Trending Stories"}

# ---------- home page: clean, ongoing-story-bot style ----------
def home_kb(is_owner):
    rows = [[B("📱 Open Story Bot", w=f"{C.BASE_URL}/app")],
            [B("🔄 Ongoing", "ls:og:0"), B("✅ Completed", "ls:cp:0")],
            [B("🔥 Trending", "ls:tr:0"), B("🔎 How to Search", "how")],
            [B("🔔 Following", "fl:menu"), B("✨ Features", "feat")], [B("ℹ️ About", "about")]]
    if K.CFG["premium"]["on"]: rows.insert(1, [B("💎 Premium", "pu:menu")])
    if is_owner: rows.append([B("⚙️ Admin Panel", "adm")])
    return IK(rows)

async def welcome():
    on, dn, last = await K.home_stats()
    lines = [T("🔄 <b>{a}</b> Ongoing   •   ✅ <b>{b}</b> Completed", a=on, b=dn)]
    if last: lines.append(T("🆕 <b>Latest:</b> {n} — {p}", n=html.escape(last["name"]), p=html.escape(last["buttons"][-1]["t"])))
    return panel("📚 Ongoing Story Bot", "\n".join(lines),
                 T("Your favourite audio stories, with every new episode in one place.") + "\n" + T("🔎 Type a story name and I will find it."))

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
    u = m.from_user; st.pop(u.id, None); sr.pop(u.id, None); K.KB.pop(u.id, None); K.PENDING.pop(u.id, None); K.PW.pop(u.id, None)
    K.bg(U.update_one({"_id": u.id}, {"$unset": {"bl": ""}}))      # the user is back: broadcasts may reach them again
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
        if arg == "premium":                           # "Get Premium" from the Mini App profile
            from plugins.premium import user_screen
            txt, kb = await user_screen(u.id); return await m.reply(txt, reply_markup=kb)
        if arg.startswith("ep_"):                      # "Get Episodes" from the Mini App: open the episode keyboard right away
            s = await S.find_one({"_id": arg[3:]})
            return keep(await send_parts(m, s)) if s else await m.reply(T("❌ Story not found."))
    except ValueError:                           # broken / edited link
        return await m.reply(T("❌ This link is not valid. Type the story name to search again."))
    await m.reply(await welcome(), parse_mode=H, reply_markup=home_kb(u.id == C.OWNER_ID))

# ---------- story lists (Ongoing / Completed / Trending) ----------
async def story_list(kind, pg):
    f = {"_id": {"$type": "string"}, "name": {"$exists": True}}
    if kind != "tr": f["status"] = "ongoing" if kind == "og" else "completed"
    n = await S.count_documents(f)
    cur = S.find(f, {"name": 1, "released": 1, "total": 1, "views": 1}).sort("views" if kind == "tr" else "updated", -1)
    L = [x async for x in cur.skip(pg * LIST_PER).limit(LIST_PER)]
    if not L: return panel(TITLES[kind], T("No stories here yet.")), IK([[B("⬅️ Back", "home")]])
    rows = [[B(f"{x['name'][:34]} • {x['released']}/{x['total']}", "st:" + x["_id"], raw=True)] for x in L]
    nav = ([B("◀️ Prev", f"ls:{kind}:{pg - 1}")] if pg else []) + ([B("Next ▶️", f"ls:{kind}:{pg + 1}")] if (pg + 1) * LIST_PER < n else [])
    return panel(TITLES[kind], T("Total: <b>{n}</b>", n=n), T("Choose a story below 👇")), IK(rows + ([nav] if nav else []) + [[B("⬅️ Back", "home")]])

@Client.on_callback_query(filters.regex(r"^(feat|about|home|how|ls:|st:|ge:)"))
async def pages(c, q):
    d, back = q.data, IK([[B("⬅️ Back", "home")]])
    if d == "home":
        return await q.message.edit_text(await welcome(), parse_mode=H, reply_markup=home_kb(q.from_user.id == C.OWNER_ID))
    if d.startswith("ls:"):
        _, kind, pg = d.split(":")
        txt, kb = await story_list(kind, int(pg)); return await q.message.edit_text(txt, parse_mode=H, reply_markup=kb)
    if d.startswith("ge:"):                                # "Get Episodes" button under the story card
        s = await S.find_one({"_id": d[3:]})
        if not s: return await q.answer(T("Story not found"), show_alert=True)
        await q.answer(); return keep(await send_parts(q.message, s))
    if d.startswith("st:"):
        await q.answer(); return await send_story(q.message, d[3:], auto=True, user=q.from_user)
    if d == "how":
        body = "\n".join([T("• Send a story name. A few extra words are fine."), T("• In a group, write the name and I will post the story card."),
                           T("• Open the story in the Mini App, or pick a part from the keyboard."), T("• Tap a part and the file arrives (after verification, if enabled).")])
        return await q.message.edit_text(panel("🔎 How to Search", body), parse_mode=H, reply_markup=back)
    if d == "feat":
        body = "\n".join([T("🔎 Smart search with typo tolerance"), T("🔄 Ongoing, Completed and Trending lists"), T("👥 Search works in groups too"),
                           T("🔔 Follow stories and get an alert for every new episode"), T("📱 Mini App: Home, Explore, Trending, Profile"), T("🎨 Dark, Light and Pink themes"), T("🔗 Share links for the bot and the Mini App"),
                           T("📃 Episodes in pages of 10, with View All")])
        return await q.message.edit_text(panel("✨ Features", body, expand=True), parse_mode=H, reply_markup=back)
    body = "\n".join([T("📦 Version: {v}", v=html.escape(C.VERSION)), T("🐍 Python: {p}", p=platform.python_version()),
                       T("🧱 Built with: Pyrogram, MongoDB, aiohttp"), T("📱 Telegram Mini App: Yes"), T("👨‍💻 Developer: {d}", d=html.escape(C.DEV_NAME))])
    rows = ([[B("💬 Contact Developer", u=C.DEV_LINK)]] if C.DEV_LINK else []) + [[B("⬅️ Back", "home")]]
    await q.message.edit_text(panel("ℹ️ About Bot", body), parse_mode=H, reply_markup=IK(rows))

@Client.on_message(filters.command("cancel") & filters.private)
async def cancel(c, m):
    uid = m.from_user.id
    s, r = st.pop(uid, None), sr.pop(uid, None); K.PW.pop(uid, None)
    if s and s.get("msg"):
        try: await s["msg"].delete()
        except Exception: pass
    await m.reply(T("❌ Cancelled.") if (s or r) else T("There is no active task."), reply_markup=ReplyKeyboardRemove())
