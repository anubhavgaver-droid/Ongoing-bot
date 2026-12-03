from pyrogram import Client, filters
import core as K
from core import SET, owner, tgsend

@Client.on_message(filters.command("addlog") & filters.private & owner)
async def addlog(c, m):
    if len(m.command) < 2 or not m.command[1].lstrip("-").isdigit():
        return await m.reply("Use: `/addlog -100xxxxxxxxxx`")
    cid = int(m.command[1])
    r = await tgsend(cid, "✅ Log channel connected.")
    if not r.get("ok"):
        return await m.reply(f"❌ Channel me message nahi gaya: {r.get('description')}\nBot ko channel ka admin banao.")
    await SET.update_one({"_id": "log"}, {"$set": {"chat": cid}}, upsert=True)
    K.LOG["chat"] = cid
    await m.reply("✅ Log channel add ho gaya.")

@Client.on_message(filters.command("rmlog") & filters.private & owner)
async def rmlog(c, m):
    r = await SET.delete_one({"_id": "log"}); K.LOG["chat"] = None
    await m.reply("🗑 Log channel hata diya." if r.deleted_count else "Koi log channel set nahi tha.")
