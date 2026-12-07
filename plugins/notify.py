from pyrogram import Client, filters
from pyrogram.enums import ChatType, ParseMode
import config as C, core as K
from core import B, IK, SET, owner

NS = {}      # uid -> picker state
PICK = "📢 <b>Notification kahan bhejni hai?</b>\n\nGroup/channel chuno, phir Send dabao."

def kb(uid):
    n = NS[uid]
    rows = [[B(("✅ " if i in n["sel"] else "⬜ ") + t["title"][:30], f"nt:{i}")] for i, t in enumerate(n["tg"])]
    return IK(rows + [[B("☑️ Select All", "ntall")], [B("📤 Send", "ntsend"), B("⏭ Skip", "ntskip")]])

async def open_picker(uid, code, kind):
    tg = await K.targets()
    if not tg:
        return await K.bot.send_message(uid, "📢 Koi group/channel add nahi hai.\n\n"
                                        "`/addchat -100xxxxxxxxxx` se jodo (group me ho to wahin /addchat likho).")
    NS[uid] = {"code": code, "kind": kind, "tg": tg, "sel": set()}
    await K.bot.send_message(uid, PICK, reply_markup=kb(uid), parse_mode=ParseMode.HTML)

@Client.on_callback_query(filters.regex(r"^(nt:|ntall$|ntsend$|ntskip$|nf:|rf:)"))
async def cb(c, q):
    uid, d = q.from_user.id, q.data
    if uid != C.OWNER_ID: return await q.answer("Admin only", show_alert=True)
    if d.startswith("rf:"):
        ok, fail, gone = await K.refresh_posts(d[3:])
        if not (ok or fail or gone): return await q.answer("Is story ki koi post (group/channel) nahi mili", show_alert=True)
        return await q.answer(f"🔄 {ok} post refresh hui" + (f"\n⚠️ {fail} fail" if fail else "") + (f"\n🗑 {gone} post delete thi, list se hata di" if gone else ""), show_alert=True)
    if d.startswith("nf:"):
        s = await K.S.find_one({"_id": d[3:]}); await q.answer()
        return await open_picker(uid, d[3:], "update" if s and s.get("notified") else "new")
    n = NS.get(uid)
    if not n: return await q.answer("Session expire, Story Menu se dobara Notify dabao", show_alert=True)
    if d == "ntskip":
        NS.pop(uid); return await q.message.edit_text("⏭ Notification skip ki.")
    if d == "ntall": n["sel"] = set(range(len(n["tg"]))) if len(n["sel"]) < len(n["tg"]) else set()
    elif d.startswith("nt:"): n["sel"] ^= {int(d[3:])}
    elif d == "ntsend":
        if not n["sel"]: return await q.answer("Kam se kam ek chuno", show_alert=True)
        await q.message.edit_text("📤 Bhej raha hoon…")
        res = await K.notify(n["code"], n["kind"], [n["tg"][i] for i in sorted(n["sel"])])
        NS.pop(uid)
        lines = [("✅ " if ok else "❌ ") + t["title"] + ("" if ok else f" — {err}") for t, ok, err in res]
        return await q.message.edit_text("\n".join(lines), reply_markup=IK([[B("⬅️ Story Menu", "m:" + n["code"])]]))
    await q.message.edit_reply_markup(kb(uid))

@Client.on_message(filters.command("addchat") & owner)
async def addchat(c, m):
    if len(m.command) > 1 and m.command[1].lstrip("-").isdigit(): cid = int(m.command[1])
    elif m.chat.type in (ChatType.GROUP, ChatType.SUPERGROUP): cid = m.chat.id
    else: return await m.reply("Use: /addchat -100xxxxxxxxxx  (ya group me /addchat)")
    r = await K.tg("getChat", chat_id=cid)
    if not r.get("ok"): return await m.reply(f"❌ Chat nahi mila: {r.get('description')}\nPehle bot ko wahan add/admin banao.")
    title = r["result"].get("title") or str(cid)
    lst = [t for t in await K.targets() if t["id"] != cid] + [{"id": cid, "title": title}]
    await SET.update_one({"_id": "targets"}, {"$set": {"list": lst}}, upsert=True)
    await m.reply(f"✅ Add ho gaya: {title}")

@Client.on_message(filters.command("rmchat") & filters.private & owner)
async def rmchat(c, m):
    if len(m.command) < 2 or not m.command[1].lstrip("-").isdigit(): return await m.reply("Use: /rmchat -100xxxxxxxxxx")
    cid = int(m.command[1]); lst = [t for t in await K.targets() if t["id"] != cid]
    await SET.update_one({"_id": "targets"}, {"$set": {"list": lst}}, upsert=True)
    await m.reply("🗑 Hata diya.")

@Client.on_message(filters.command("chats") & filters.private & owner)
async def chats(c, m):
    lst = await K.targets()
    await m.reply("\n".join(f"• {t['title']} — `{t['id']}`" for t in lst) or "Koi chat add nahi hai.")

# Send a share link of a story (bot link or Mini App link) to the bot: every old post of that story is refreshed.
@Client.on_message(filters.private & filters.text & owner & ~K.flow & filters.regex(r"(?:start=s_|startapp=)([A-Za-z0-9]{6})"), group=-1)
async def refresh_by_link(c, m):
    code = m.matches[0].group(1)
    if not await K.S.find_one({"_id": code}): return
    ok, fail, gone = await K.refresh_posts(code)
    await m.reply(f"🔄 {ok} post refresh ho gayi" + (f"\n⚠️ {fail} fail" if fail else "") + (f"\n🗑 {gone} post delete thi" if gone else "")
                  if (ok or fail or gone) else "Is story ki koi post (group/channel) nahi mili.")
    m.stop_propagation()

@Client.on_message(filters.command("autorefresh") & filters.private & owner)
async def autorefresh(c, m):
    if len(m.command) > 1 and m.command[1].lower() in ("on", "off"):
        K.CFG["autorefresh"] = m.command[1].lower() == "on"
        await SET.update_one({"_id": "autorefresh"}, {"$set": {"v": K.CFG["autorefresh"]}}, upsert=True)
    await m.reply("🔄 Auto refresh: <b>" + ("ON" if K.CFG["autorefresh"] else "OFF") + "</b>\n\nON hone par story badalte hi purani posts apne aap edit ho jaati hain.\n<code>/autorefresh on</code> ya <code>/autorefresh off</code>", parse_mode=ParseMode.HTML)
