import html
from pyrogram import Client, filters
import core as K
from core import B, IK, S, FOL
from ui import T, panel

LIMIT = 25      # stories shown on the "Following" screen

async def list_screen(uid):
    items = [x async for x in FOL.find({"uid": uid}, {"code": 1}).sort("at", -1).limit(LIMIT)]
    names = {s["_id"]: s["name"] async for s in S.find({"_id": {"$in": [x["code"] for x in items]}}, {"name": 1})}
    rows = [[B(names[x["code"]][:30], "st:" + x["code"], raw=True), B("🔕", f"uf:{x['code']}:l")] for x in items if x["code"] in names]
    n = await FOL.count_documents({"uid": uid})
    body = T("You follow <b>{n}</b> stories.", n=n) if rows else T("You are not following any story yet.\nOpen a story and tap <b>Follow Story</b>.")
    return panel("🔔 Following", body, T("Tap a story to open it, or 🔕 to unfollow.") if rows else ""), IK(rows + [[B("⬅️ Back", "home")]])

@Client.on_message(filters.command("following") & filters.private)
async def following_cmd(c, m):
    txt, kb = await list_screen(m.from_user.id); await m.reply(txt, reply_markup=kb)

@Client.on_callback_query(filters.regex(r"^(fo|uf|fl):"))
async def cb(c, q):
    uid, p = q.from_user.id, q.data.split(":")
    if p[0] == "fl": await q.answer(); txt, kb = await list_screen(uid); return await q.message.edit_text(txt, reply_markup=kb)
    code, src = p[1], (p[2] if len(p) > 2 else "")
    s = await S.find_one({"_id": code}, {"photo": 0})
    if not s: return await q.answer(T("Story not found"), show_alert=True)
    on = p[0] == "fo"; await K.set_follow(uid, code, on)
    await q.answer(T("🔔 You will be alerted about every new episode") if on else T("🔕 Unfollowed"))
    if src == "l": txt, kb = await list_screen(uid); return await q.message.edit_text(txt, reply_markup=kb)
    if src == "n":                                   # from an alert message: keep it, just flip the second button
        rows = [[B("📖 Open Story", "st:" + code, style="success")], [B("🔕 Unfollow", f"uf:{code}:n", style="danger") if on else B("🔔 Follow Again", f"fo:{code}:n", style="primary")]]
        return await q.message.edit_reply_markup(IK(rows))
    await q.message.edit_reply_markup(K.story_kb(s, on))
