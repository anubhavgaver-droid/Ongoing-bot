from pyrogram import Client, filters
from pyrogram.enums import ParseMode
import config as C, core as K
from core import owner
from plugins.verify import dur_screen
from ui import T

# Search-result auto delete. The picker (presets + Custom) lives in plugins/verify.py (kind "ad"), same as every other time setting.

@Client.on_message(filters.command("autodel") & filters.private & owner)
async def cmd(c, m):
    if len(m.command) > 1:                      # /autodel 30m   /autodel 2h   /autodel 1d   /autodel off   (bare number = hours)
        secs = K.parse_dur(" ".join(m.command[1:]), "h")
        if secs is None or (secs and not 60 <= secs <= 365 * 86400):
            return await m.reply(T("Use: /autodel 10m   /autodel 6h   /autodel 2d   /autodel off"))
        await K.set_autodel(secs)
    txt, kb = dur_screen("ad")
    await m.reply(txt, reply_markup=kb, parse_mode=ParseMode.HTML)

@Client.on_callback_query(filters.regex(r"^ad:"))
async def cb(c, q):
    if q.from_user.id != C.OWNER_ID: return await q.answer(T("Admin only"), show_alert=True)
    txt, kb = dur_screen("ad")
    await q.message.edit_text(txt, reply_markup=kb, parse_mode=ParseMode.HTML)
