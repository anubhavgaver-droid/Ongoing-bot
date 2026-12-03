from pyrogram import Client, filters
from pyrogram.enums import ParseMode
import config as C, core as K
from core import B, IK, SET, owner

def txt():
    h = K.CFG["autodel"]
    now = f"<b>{h:g} ghante</b> baad delete honge." if h else "<b>delete nahi</b> honge (OFF)."
    return f"🧹 <b>Auto Delete</b>\n\nSearch results {now}\n\nNaya time sirf aage aane wale results par lagega.\nKoi bhi time: <code>/autodel 6</code>"

KB = IK([[B("12 ghante", "ad:12"), B("24 ghante", "ad:24")], [B("❌ Off", "ad:0")], [B("⬅️ Back", "adm2")]])

async def setv(h):
    K.CFG["autodel"] = h
    await SET.update_one({"_id": "autodel"}, {"$set": {"h": h}}, upsert=True)

@Client.on_message(filters.command("autodel") & filters.private & owner)
async def cmd(c, m):
    if len(m.command) > 1:
        a = m.command[1].lower()
        try: h = 0 if a == "off" else float(a)
        except ValueError: return await m.reply("Use: /autodel 12   ya   /autodel off")
        if h < 0: return await m.reply("Time 0 se bada hona chahiye.")
        await setv(h)
    await m.reply(txt(), reply_markup=KB, parse_mode=ParseMode.HTML)

@Client.on_callback_query(filters.regex(r"^ad:"))
async def cb(c, q):
    if q.from_user.id != C.OWNER_ID: return await q.answer("Admin only", show_alert=True)
    v = q.data[3:]
    if v != "show": await setv(float(v))
    await q.message.edit_text(txt(), reply_markup=KB, parse_mode=ParseMode.HTML)
