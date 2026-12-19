from pyrogram import Client, filters
import core as K
from core import SET, owner, tgsend
from ui import T
import html

@Client.on_message(filters.command("addlog") & filters.private & owner)
async def addlog(c, m):
    if len(m.command) < 2 or not m.command[1].lstrip("-").isdigit():
        return await m.reply(T("Use: <code>/addlog -100xxxxxxxxxx</code>"))
    cid = int(m.command[1])
    r = await tgsend(cid, "✅ Log channel connected.")
    if not r.get("ok"):
        return await m.reply(T("❌ Could not post in that channel: {e}\nMake the bot an admin there.", e=html.escape(str(r.get("description")))))
    await SET.update_one({"_id": "log"}, {"$set": {"chat": cid}}, upsert=True)
    K.LOG["chat"] = cid
    await m.reply(T("✅ Log channel connected."))

@Client.on_message(filters.command("rmlog") & filters.private & owner)
async def rmlog(c, m):
    r = await SET.delete_one({"_id": "log"}); K.LOG["chat"] = None
    await m.reply(T("🗑 Log channel removed.") if r.deleted_count else T("No log channel was set."))
