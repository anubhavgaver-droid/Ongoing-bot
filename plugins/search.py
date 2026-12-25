import asyncio, time
from pyrogram import Client, filters
from pyrogram.types import KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove
import core as K
from core import (KB, NAV_ALL, NAV_FULL, NAV_CLOSE, NAV_NEXT, NAV_PAGES, NAV_PREV, PENDING, S, SEP, flow, find, keep, log,
                  names, send_parts, send_story, sr)
from plugins.files import request
from ui import T

CMDS = ["start", "admin", "addlog", "rmlog", "cancel", "addchat", "rmchat", "chats", "autodel", "setdb", "autorefresh"]
GC = {}         # (group, story) -> last time the card was sent
# never search the bot's own messages (broadcast / notifications), other bots or commands
USER_MSG = filters.incoming & ~filters.me & ~filters.bot & ~filters.via_bot & ~filters.regex(r"^/")
BOT_TEXT = ("🎉", "🔐", "📥", "⏳", "✅", "❌", "📎", "🗑")       # texts that look like bot messages are never searched

def search_kb(uid):
    r = sr[uid]; p = r["p"]
    rows = [[KeyboardButton(n)] for n in r["n"][p * 10:p * 10 + 10]]
    nav = []
    if p > 0: nav.append(KeyboardButton(NAV_PREV))
    if (p + 1) * 10 < len(r["n"]): nav.append(KeyboardButton(NAV_NEXT))
    nav.append(KeyboardButton(NAV_CLOSE))
    return ReplyKeyboardMarkup(rows + [nav], resize_keyboard=True)

@Client.on_message(filters.private & filters.text & USER_MSG & ~flow)
async def pm_search(c, m):
    uid, t = m.from_user.id, m.text.strip()
    navs = (NAV_PREV, NAV_NEXT, NAV_ALL, NAV_PAGES, NAV_CLOSE, NAV_FULL)
    if SEP not in t and (PENDING.get(uid, 0) > time.time() or (t not in navs and t.startswith(BOT_TEXT))): return   # verification running / bot-style text (part taps always work)
    if t == NAV_CLOSE:
        KB.pop(uid, None); sr.pop(uid, None)
        return await m.reply(T("✅ Keyboard closed."), reply_markup=ReplyKeyboardRemove())
    k, r = KB.get(uid), sr.get(uid)
    if t == NAV_FULL:                                            # ---- "Get Full Episodes": every part, first to latest
        if not k: return await m.reply(T("⌛ This keyboard has expired. Type the story name again."), reply_markup=ReplyKeyboardRemove())
        K.bg(K.tg("deleteMessage", chat_id=uid, message_id=m.id))
        return await request(uid, k["code"], -1)
    if t in (NAV_PREV, NAV_NEXT, NAV_ALL, NAV_PAGES):
        if k:                                                    # ---- parts keyboard navigation
            s = await S.find_one({"_id": k["code"]})
            if not s: KB.pop(uid, None); return await m.reply(T("❌ Story not found."), reply_markup=ReplyKeyboardRemove())
            if t == NAV_ALL: k["all"], k["page"] = True, 0
            elif t == NAV_PAGES: k["all"], k["page"] = False, 0
            else: k["page"] += 1 if t == NAV_NEXT else -1
            k["page"] = max(0, min(k["page"], K.n_pages(s, k["all"]) - 1))
            return keep(await send_parts(m, s, k["page"], k["all"]))
        if r and t in (NAV_PREV, NAV_NEXT):                      # ---- search-result keyboard navigation
            r["p"] = max(0, r["p"] + (1 if t == NAV_NEXT else -1))
            return keep(await m.reply(T("📃 Page {p}", p=r["p"] + 1), reply_markup=search_kb(uid)))
        return await m.reply(T("⌛ This keyboard has expired. Type the story name again."), reply_markup=ReplyKeyboardRemove())
    if SEP in t:                                                 # ---- a part was tapped: "EP 1 to 10 · Story name"
        code = idx = None
        if k and t in k.get("map", {}): code, idx = k["code"], k["map"][t]          # exact part from the keyboard we sent
        else:                                                    # keyboard state lost (restart): find it by name
            label, name = t.rsplit(SEP, 1)
            code = next((k_ for k_, v in (await names()).items() if v == name), None)
            s = code and await S.find_one({"_id": code})
            idx = next((i for i, b in enumerate(s["buttons"]) if b["t"] == label), None) if s else None
        if code is not None and idx is not None:
            K.bg(K.tg("deleteMessage", chat_id=uid, message_id=m.id))         # keep the chat clean: remove the tapped label
            return await request(uid, code, idx)
        return await m.reply(T("❌ This part is no longer available. Open the story again."))
    code = next((k_ for k_, v in (await names()).items() if v == t), None)   # tapped a story from the results
    if code: return await send_story(m, code, auto=True)
    res = await find(t, 30, 70)
    if not res:
        await log(f"#search_miss\n👤 {uid}\n💬 {t[:120]}")
        return await m.reply(T("❌ No story found. Try a different spelling."))
    if len(res) == 1: return await send_story(m, res[0][2], auto=True)
    KB.pop(uid, None); sr[uid] = {"n": [x[0] for x in res], "p": 0}      # new results replace an old parts keyboard
    keep(await m.reply(T("🔎 {n} results found", n=len(res)), reply_markup=search_kb(uid)))

@Client.on_message(filters.group & filters.text & USER_MSG & ~filters.linked_channel)
async def group_search(c, m):
    t = (m.text or "").strip()
    if not 3 <= len(t) <= 80: return
    res = await find(t, 1, 88)          # strict cutoff so normal chat doesn't trigger it
    if not res: return
    key, now = (m.chat.id, res[0][2]), time.time()
    if now - GC.get(key, 0) < 60: return                         # same story in the same group: not again within 1 minute
    if len(GC) > 2000: GC.clear()
    GC[key] = now
    await send_story(m, res[0][2], group=True, auto=True)
