import time
from pyrogram import Client, filters
from pyrogram.types import KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove
import core as K
from core import (KB, NAV_ALL, NAV_CLOSE, NAV_NEXT, NAV_PAGES, NAV_PREV, PENDING, S, SEP, flow, find, keep, log,
                  names, send_parts, send_story, sr)
from plugins.files import request

CMDS = ["start", "admin", "addlog", "rmlog", "cancel", "addchat", "rmchat", "chats", "autodel", "setdb", "autorefresh"]
BOT_TEXT = ("🎉", "🔐", "📥", "⏳", "✅", "❌", "📎", "🗑")       # texts that look like bot messages are never searched

def search_kb(uid):
    r = sr[uid]; p = r["p"]
    rows = [[KeyboardButton(n)] for n in r["n"][p * 10:p * 10 + 10]]
    nav = []
    if p > 0: nav.append(KeyboardButton(NAV_PREV))
    if (p + 1) * 10 < len(r["n"]): nav.append(KeyboardButton(NAV_NEXT))
    nav.append(KeyboardButton(NAV_CLOSE))
    return ReplyKeyboardMarkup(rows + [nav], resize_keyboard=True)

@Client.on_message(filters.private & filters.text & ~filters.command(CMDS) & ~flow)
async def pm_search(c, m):
    uid, t = m.from_user.id, m.text.strip()
    navs = (NAV_PREV, NAV_NEXT, NAV_ALL, NAV_PAGES, NAV_CLOSE)
    if SEP not in t and (PENDING.get(uid, 0) > time.time() or (t not in navs and t.startswith(BOT_TEXT))): return   # verification running / bot-style text (part taps always work)
    if t == NAV_CLOSE:
        KB.pop(uid, None); sr.pop(uid, None)
        return await m.reply("Closed.", reply_markup=ReplyKeyboardRemove())
    k = KB.get(uid)                                              # ---- parts keyboard navigation
    if k and t in (NAV_PREV, NAV_NEXT, NAV_ALL, NAV_PAGES):
        s = await S.find_one({"_id": k["code"]})
        if not s: KB.pop(uid, None); return
        if t == NAV_ALL: k["all"] = True
        elif t == NAV_PAGES: k["all"] = False; k["page"] = 0
        else: k["page"] += 1 if t == NAV_NEXT else -1
        pages = max(1, -(-len(s["buttons"]) // 10))
        note = "📃 All parts" if k["all"] else f"📃 Page {k['page'] + 1}/{pages}"
        return keep(await send_parts(m, s, k["page"], k["all"], note))
    r = sr.get(uid)                                              # ---- search-result keyboard navigation
    if r and t in (NAV_PREV, NAV_NEXT):
        r["p"] += 1 if t == NAV_NEXT else -1
        return keep(await m.reply(f"Page {r['p'] + 1}", reply_markup=search_kb(uid)))
    if SEP in t:                                                 # ---- a part was tapped: "EP 1 to 10 · Story name"
        label, name = t.rsplit(SEP, 1)
        code = next((k_ for k_, v in (await names()).items() if v == name), None)
        if code:
            s = await S.find_one({"_id": code})
            for i, b in enumerate(s["buttons"]):
                if b["t"] == label: return await request(uid, code, i)
    code = next((k_ for k_, v in (await names()).items() if v == t), None)   # tapped a story from the results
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
