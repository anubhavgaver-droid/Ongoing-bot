from pyrogram import Client, filters
from pyrogram.types import KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove
import time
from core import PENDING, S, flow, find, keep, log, names, send_story, story_kb, sr

CMDS = ["start", "admin", "addlog", "rmlog", "cancel", "addchat", "rmchat", "chats", "autodel", "setdb", "autorefresh"]
NAV = ("◀️", "▶️", "❌")

def search_kb(uid):
    r = sr[uid]; p = r["p"]
    rows = [[KeyboardButton(n)] for n in r["n"][p * 10:p * 10 + 10]]
    nav = []
    if p > 0: nav.append(KeyboardButton("◀️"))
    if (p + 1) * 10 < len(r["n"]): nav.append(KeyboardButton("▶️"))
    nav.append(KeyboardButton("❌"))
    return ReplyKeyboardMarkup(rows + [nav], resize_keyboard=True)

@Client.on_message(filters.private & filters.text & ~filters.command(CMDS) & ~flow)
async def pm_search(c, m):
    uid, t = m.from_user.id, m.text.strip()
    if PENDING.get(uid, 0) > time.time() or (t not in NAV and t.startswith(("🎉", "🔐", "📥", "⏳", "✅", "❌", "📎"))): return   # verification running / bot-style text
    r = sr.get(uid)
    if r and t in NAV:
        if t == "❌":
            sr.pop(uid); return await m.reply("Closed.", reply_markup=ReplyKeyboardRemove())
        r["p"] += 1 if t == "▶️" else -1
        return keep(await m.reply(f"Page {r['p'] + 1}", reply_markup=search_kb(uid)))
    code = next((k for k, v in (await names()).items() if v == t), None)   # tapped a result button
    if code: return await send_story(m, code, auto=True)
    res = await find(t, 30, 70)
    if not res:
        await log(f"#search_miss\n👤 {uid}\n💬 {t[:120]}")
        return await m.reply("❌ Koi story nahi mili.")
    if len(res) == 1: return await send_story(m, res[0][2], auto=True)
    sr[uid] = {"n": [x[0] for x in res], "p": 0}
    keep(await m.reply(f"🔎 {len(res)} result mile", reply_markup=search_kb(uid)))

@Client.on_message(filters.group & filters.text & ~filters.command(CMDS))
async def group_search(c, m):
    t = (m.text or "").strip()
    if not 3 <= len(t) <= 80: return
    res = await find(t, 1, 88)          # strict cutoff so normal chat doesn't trigger it
    if res: await send_story(m, res[0][2], group=True, auto=True)

@Client.on_callback_query(filters.regex(r"^(pg|all):"))
async def pages(c, q):
    p = q.data.split(":"); s = await S.find_one({"_id": p[1]})
    if not s: return await q.answer("Story nahi mili", show_alert=True)
    await q.message.edit_reply_markup(story_kb(s, int(p[2]) if p[0] == "pg" else 0, p[0] == "all"))
