from pyrogram import Client, filters
from pyrogram.enums import ChatType, ParseMode
import config as C, core as K
from core import B, IK, SET, owner
from ui import T, bq, panel, sc
import html

NS = {}      # uid -> picker state
PICK = panel("📢 Send Notification", T("Choose the groups / channels below."), T("Tap <b>Send</b> when you are ready."))

def kb(uid):
    n = NS[uid]
    rows = [[B(("✅ " if i in n["sel"] else "⬜ ") + t["title"][:30], f"nt:{i}", raw=True)] for i, t in enumerate(n["tg"])]
    return IK(rows + [[B("☑️ Select All", "ntall")], [B("📤 Send", "ntsend"), B("⏭ Skip", "ntskip")]])

async def open_picker(uid, code, kind):
    tg = await K.targets()
    if not tg:
        return await K.bot.send_message(uid, panel("📢 No Chats Added", T("Add one with <code>/addchat -100xxxxxxxxxx</code>."), T("Inside a group, simply send /addchat there.")))
    NS[uid] = {"code": code, "kind": kind, "tg": tg, "sel": set()}
    await K.bot.send_message(uid, PICK, reply_markup=kb(uid), parse_mode=ParseMode.HTML)

@Client.on_callback_query(filters.regex(r"^(nt:|ntall$|ntsend$|ntskip$|nf:|rf:)"))
async def cb(c, q):
    uid, d = q.from_user.id, q.data
    if uid != C.OWNER_ID: return await q.answer(T("Admin only"), show_alert=True)
    if d.startswith("rf:"):
        ok, fail, gone = await K.refresh_posts(d[3:])
        if not (ok or fail or gone): return await q.answer(T("No posts of this story were found"), show_alert=True)
        return await q.answer(T("🔄 {a} post(s) refreshed", a=ok) + (T("\n⚠️ {b} failed", b=fail) if fail else "") + (T("\n🗑 {c} deleted post(s) removed from the list", c=gone) if gone else ""), show_alert=True)
    if d.startswith("nf:"):
        s = await K.S.find_one({"_id": d[3:]}); await q.answer()
        return await open_picker(uid, d[3:], "update" if s and s.get("notified") else "new")
    n = NS.get(uid)
    if not n: return await q.answer(T("Session expired. Open Notify from the Story Menu again."), show_alert=True)
    if d == "ntskip":
        NS.pop(uid); return await q.message.edit_text(T("⏭ Notification skipped."))
    if d == "ntall": n["sel"] = set(range(len(n["tg"]))) if len(n["sel"]) < len(n["tg"]) else set()
    elif d.startswith("nt:"): n["sel"] ^= {int(d[3:])}
    elif d == "ntsend":
        if not n["sel"]: return await q.answer(T("Select at least one chat"), show_alert=True)
        await q.message.edit_text(T("📤 Sending…"))
        res = await K.notify(n["code"], n["kind"], [n["tg"][i] for i in sorted(n["sel"])])
        NS.pop(uid)
        lines = [("✅ " if ok else "❌ ") + html.escape(t["title"]) + ("" if ok else f" — {html.escape(str(err))}") for t, ok, err in res]
        return await q.message.edit_text(panel("📢 Notification Result", "\n".join(lines)), reply_markup=IK([[B("⬅️ Story Menu", "m:" + n["code"])]]))
    await q.message.edit_reply_markup(kb(uid))

@Client.on_message(filters.command("addchat") & owner)
async def addchat(c, m):
    if len(m.command) > 1 and m.command[1].lstrip("-").isdigit(): cid = int(m.command[1])
    elif m.chat.type in (ChatType.GROUP, ChatType.SUPERGROUP): cid = m.chat.id
    else: return await m.reply(T("Use: /addchat -100xxxxxxxxxx  (or send /addchat inside a group)"))
    r = await K.tg("getChat", chat_id=cid)
    if not r.get("ok"): return await m.reply(T("❌ Chat not found: {e}\nAdd the bot there as an admin first.", e=html.escape(str(r.get("description")))))
    title = r["result"].get("title") or str(cid)
    lst = [t for t in await K.targets() if t["id"] != cid] + [{"id": cid, "title": title}]
    await SET.update_one({"_id": "targets"}, {"$set": {"list": lst}}, upsert=True)
    await m.reply(T("✅ Chat added: {t}", t=html.escape(title)))

@Client.on_message(filters.command("rmchat") & filters.private & owner)
async def rmchat(c, m):
    if len(m.command) < 2 or not m.command[1].lstrip("-").isdigit(): return await m.reply(T("Use: /rmchat -100xxxxxxxxxx"))
    cid = int(m.command[1]); lst = [t for t in await K.targets() if t["id"] != cid]
    await SET.update_one({"_id": "targets"}, {"$set": {"list": lst}}, upsert=True)
    await m.reply(T("🗑 Chat removed."))

@Client.on_message(filters.command("chats") & filters.private & owner)
async def chats(c, m):
    lst = await K.targets()
    await m.reply(panel("📋 Connected Chats", "\n".join(f"• {html.escape(t['title'])} — <code>{t['id']}</code>" for t in lst), expand=True) if lst else T("No chats added yet."))

# Send a share link of a story (bot link or Mini App link) to the bot: every old post of that story is refreshed.
@Client.on_message(filters.private & filters.text & owner & ~K.flow & filters.regex(r"(?:start=s_|startapp=)([A-Za-z0-9]{6})"), group=-1)
async def refresh_by_link(c, m):
    code = m.matches[0].group(1)
    if not await K.S.find_one({"_id": code}): return
    ok, fail, gone = await K.refresh_posts(code)
    await m.reply(panel("🔄 Refresh Result", T("✅ Refreshed: <b>{a}</b>", a=ok) + (T("\n⚠️ Failed: <b>{b}</b>", b=fail) if fail else "") + (T("\n🗑 Deleted posts removed: <b>{c}</b>", c=gone) if gone else ""))
                  if (ok or fail or gone) else T("No posts of this story were found."))
    m.stop_propagation()

@Client.on_message(filters.command("autorefresh") & filters.private & owner)
async def autorefresh(c, m):
    if len(m.command) > 1 and m.command[1].lower() in ("on", "off"):
        K.CFG["autorefresh"] = m.command[1].lower() == "on"
        await SET.update_one({"_id": "autorefresh"}, {"$set": {"v": K.CFG["autorefresh"]}}, upsert=True)
    await m.reply(panel("🔄 Auto Refresh", T("Status: <b>{s}</b>", s=sc("ON" if K.CFG["autorefresh"] else "OFF")),
                        T("When ON, old posts are edited automatically whenever a story changes.\nUse <code>/autorefresh on</code> or <code>/autorefresh off</code>.")))
