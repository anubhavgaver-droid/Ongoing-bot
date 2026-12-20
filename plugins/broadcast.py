import asyncio, html, time
from pyrogram import Client, filters
import config as C, core as K
from core import B, IK, U, owner, st
from ui import T, panel, sc
from plugins.verify import prompt

BC = {"run": False, "stop": False, "draft": None}
BC_STEPS = {"bcmsg"}                       # admin step handled here (the message to broadcast)
AUD = {"all": "👥 All Users", "prem": "💎 Premium Users", "free": "🆓 Free Users"}

def flt(aud):
    now = time.time(); f = {"reg": True, "bl": {"$ne": True}}          # only users who started the bot and did not block it
    if aud == "prem": f["pu"] = {"$gt": now}
    elif aud == "free": f["$or"] = [{"pu": {"$exists": False}}, {"pu": {"$lte": now}}]
    return f

async def counts():
    a = await U.count_documents(flt("all")); p = await U.count_documents(flt("prem")); return {"all": a, "prem": p, "free": a - p}

async def menu():
    n = await counts()
    body = "\n".join(T("{l}: <b>{n}</b>", l=T(AUD[k]), n=n[k]) for k in AUD)
    kb = IK([[B(f"{AUD[k]} ({n[k]})", "bc:a:" + k)] for k in AUD] + [[B("« Back", "adm2")]])
    return panel("📣 Broadcast", body, T("Choose who should receive the message.")), kb

@Client.on_message(filters.command("broadcast") & filters.private & owner)
async def cmd(c, m):
    txt, kb = await menu(); await m.reply(txt, reply_markup=kb)

async def bc_capture(m, s):
    """the admin sent the message that has to be broadcast (any text / photo / video / document / audio)"""
    uid, aud = m.from_user.id, s["aud"]; st.pop(uid, None)
    BC["draft"] = {"chat": m.chat.id, "mid": m.id, "aud": aud}
    n = (await counts())[aud]
    await m.reply(panel("📣 Ready to Send", T("Audience: <b>{a}</b>\n👥 Recipients: <b>{n}</b>", a=T(AUD[aud]), n=n), T("The message above will be sent exactly as it is.")),
                  reply_markup=IK([[B(f"✅ Send to {n} Users", "bc:go")], [B("❌ Cancel", "bc:x")]]), quote=True)

def bar(done, total):
    n = 0 if not total else int(done / total * 10); return "▰" * n + "▱" * (10 - n) + f" {0 if not total else int(done / total * 100)}%"

async def run(msg, dr):
    BC.update(run=True, stop=False)
    users = [x["_id"] async for x in U.find(flt(dr["aud"]), {"_id": 1})]
    total, sent, blocked, failed, last, t0 = len(users), 0, 0, 0, 0, time.time()
    sem = asyncio.Semaphore(20)
    stop_kb = IK([[B("⏹ Stop", "bc:stop")]])
    async def one(uid):
        nonlocal sent, blocked, failed
        async with sem:
            if BC["stop"]: return
            for _ in range(3):
                r = await K.tg("copyMessage", chat_id=uid, from_chat_id=dr["chat"], message_id=dr["mid"])
                if r.get("error_code") == 429: await asyncio.sleep(r.get("parameters", {}).get("retry_after", 3) + 1); continue
                break
            if r.get("ok"): sent += 1
            elif r.get("error_code") in (400, 403): blocked += 1; await U.update_one({"_id": uid}, {"$set": {"bl": True}})     # blocked the bot: skipped next time
            else: failed += 1
    async def show(final=None):
        body = T("{b}\n📤 Sent: <b>{s}</b> / {t}\n🚫 Blocked: <b>{x}</b>\n⚠️ Failed: <b>{f}</b>", b=bar(sent + blocked + failed, total), s=sent, t=total, x=blocked, f=failed)
        try: await msg.edit_text(panel(final or "📣 Broadcasting…", body, T("⏱ Time: {t}s", t=int(time.time() - t0))), reply_markup=None if final else stop_kb)
        except Exception: pass
    try:
        for i in range(0, total, 25):                    # about 25 messages per second, safely under Telegram's limit
            if BC["stop"]: break
            await asyncio.gather(*[one(u) for u in users[i:i + 25]]); await asyncio.sleep(1)
            if time.time() - last > 3: last = time.time(); await show()
    finally:
        stopped = BC["stop"]; BC.update(run=False, stop=False)
    await show("⏹ Broadcast Stopped" if stopped else "✅ Broadcast Finished")
    await K.log(f"#broadcast\n👥 {AUD[dr['aud']]}\n📤 Sent: {sent}/{total}\n🚫 Blocked: {blocked}   ⚠️ Failed: {failed}\n{'⏹ Stopped by admin' if stopped else '✅ Finished'}")

@Client.on_callback_query(filters.regex(r"^bc:"))
async def cb(c, q):
    uid, d, m = q.from_user.id, q.data, q.message; p = d.split(":")
    if uid != C.OWNER_ID: return await q.answer(T("Admin only"), show_alert=True)
    if d == "bc:menu": txt, kb = await menu(); return await m.edit_text(txt, reply_markup=kb)
    if p[1] == "a":
        if BC["run"]: return await q.answer(T("A broadcast is already running"), show_alert=True)
        await q.answer()
        return await prompt(uid, "bcmsg", T("📣 Send the message to broadcast: text, photo, video, document or audio, with a caption if you like.\nAudience: <b>{a}</b>", a=T(AUD[p[2]])), aud=p[2])
    if d == "bc:x": BC["draft"] = None; return await m.edit_text(T("❌ Broadcast cancelled."))
    if d == "bc:stop": BC["stop"] = True; return await q.answer(T("Stopping…"))
    if d == "bc:go":
        if BC["run"]: return await q.answer(T("A broadcast is already running"), show_alert=True)
        if not BC["draft"]: return await q.answer(T("Nothing to send. Start again."), show_alert=True)
        dr, BC["draft"] = BC["draft"], None; await q.answer(T("Started")); K.bg(run(m, dr))
