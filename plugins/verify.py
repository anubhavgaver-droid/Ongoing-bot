import time
from pyrogram import Client, filters
from pyrogram.enums import ParseMode
import config as C, core as K
from core import B, IK, CFG, owner, st
from plugins.files import shorten

H = ParseMode.HTML
V = lambda: CFG["verify"]
F = lambda: CFG["files"]
ADS_STEPS = {"vdom", "vkey", "vtut", "dbid"}        # admin text-input steps handled here
BACK = lambda d: [B("« Back", d)]
TICK = lambda ok: "✅ " if ok else ""
okurl = lambda u: u.startswith(("http://", "https://")) and " " not in u

# ---------- Verification menu ----------
def menu_txt():
    v = V()
    return ("🔐 <b>Verification</b>\n\n<i>Users complete a shortener link (token verification) to unlock files. "
            "Choose 1/1, 1/2 or 1/3 steps and how long the access lasts.</i>\n\n"
            f"Shortener: <code>{v['domain'] or 'not set'}</code>\nSteps: <b>1/{v['steps']}</b>\nValidity: <b>{v['hours']:g} hours</b>")

def menu_kb():
    return IK([[B("🔗 Shortener Setup", "vf:sh")], [B("📖 Tutorial Link", "vf:tut")], [B("⏰ Steps & Validity", "vf:st")],
               [B("📊 Verified Today", "vf:today")], [B("🔐 Verification - " + ("✅" if V()["on"] else "❌"), "vf:tg")], BACK("adm2")])

def st_txt():
    v = V()
    return (f"⏰ <b>Steps & Validity</b>\n\n• <b>Steps</b>: user ko kitne shortener links karne hain (abhi 1/{v['steps']})\n"
            f"• <b>Validity</b>: verify hone ke baad kitni der free access (abhi {v['hours']:g} ghante)")

def st_kb():
    v = V()
    return IK([[B(TICK(v["steps"] == n) + f"1/{n}", f"vf:s:{n}") for n in (1, 2, 3)],
               [B(TICK(v["hours"] == h) + f"{h}h", f"vf:h:{h}") for h in (1, 3, 6, 12, 24, 48)], BACK("vf:menu")])

# ---------- File settings ----------
def fs_txt():
    f = F()
    return ("📁 <b>File Settings</b>\n\n"
            f"🗄 DB / Index channel: <code>{f['db'] or 'not set'}</code>\n🛡 Protect content: <b>{'ON' if f['protect'] else 'OFF'}</b>\n"
            f"⏱ Delete delivered files after: <b>{(str(f['ttl']) + ' min') if f['ttl'] else 'never'}</b>\n\n"
            "<i>Files isi channel me rehti hain. Bot ko is channel ka admin banao.</i>")

def fs_kb():
    f = F()
    return IK([[B("🗄 Set DB / Index Channel", "fs:db")], [B("📚 Index Guide", "fs:idx")],
               [B("🛡 Protect Content - " + ("✅" if f["protect"] else "❌"), "fs:pc")],
               [B(TICK(f["ttl"] == m) + ("Off" if m == 0 else f"{m}m"), f"fs:t:{m}") for m in (0, 5, 10, 30, 60, 120)], BACK("adm2")])

GUIDE = ("📚 <b>Index Guide</b>\n\n1️⃣ Pehle story bot me add karo (<b>Add Story</b> → ⏭ Skip).\n"
         "2️⃣ DB/Index channel me likho: <code>Story Naam EP 1 to 10</code>\n"
         "3️⃣ Us part ki saari files channel me bhejo.\n4️⃣ <code>done</code> likho. Button apne aap ban jayega.\n\n"
         "Agle part ke liye phir naam + EP likho. Galti ho to <code>cancel</code> likho.")

async def prompt(uid, step, text):
    st[uid] = {"d": {}, "step": step}
    st[uid]["msg"] = await K.bot.send_message(uid, text + "\n\n❌ Rokne ke liye /cancel")

async def ads_input(m, s):
    uid, t, step = m.from_user.id, m.text.strip(), s["step"]; back = IK([[B("« Verification Menu", "vf:menu")]])
    if step == "vdom":
        d = t.replace("https://", "").replace("http://", "").strip("/")
        if "." not in d or " " in d: return await m.reply("Domain sahi bhejo, jaise gplinks.in")
        V()["domain"] = d; await K.save_cfg("verify"); st.pop(uid); await m.reply(f"✅ Domain set: {d}", reply_markup=back)
    elif step == "vkey":
        V()["key"] = t; await K.save_cfg("verify"); st.pop(uid)
        try: await m.delete()                       # hide the key from the chat
        except Exception: pass
        await K.bot.send_message(uid, "✅ API key save ho gayi.", reply_markup=back)
    elif step == "vtut":
        if not okurl(t): return await m.reply("Sahi link bhejo (https://...).")
        V()["tut"] = t; await K.save_cfg("verify"); st.pop(uid); await m.reply("✅ Tutorial link set.", reply_markup=back)
    elif step == "dbid":
        await set_db(m, t); st.pop(uid, None)

async def set_db(m, t):
    if not t.lstrip("-").isdigit(): return await m.reply("Use: /setdb -100xxxxxxxxxx")
    r = await K.tg("sendMessage", chat_id=int(t), text="✅ DB / Index channel connected.")
    if not r.get("ok"): return await m.reply(f"❌ Channel me message nahi gaya: {r.get('description')}\nBot ko channel ka admin banao.")
    F()["db"] = int(t); await K.save_cfg("files"); await m.reply("✅ DB channel set ho gaya.", reply_markup=IK([[B("« File Settings", "fs:menu")]]))

@Client.on_message(filters.command("setdb") & filters.private & owner)
async def setdb(c, m):
    if len(m.command) < 2: return await m.reply("Use: /setdb -100xxxxxxxxxx")
    await set_db(m, m.command[1])

@Client.on_callback_query(filters.regex(r"^(vf|fs):"))
async def cb(c, q):
    uid, d, m = q.from_user.id, q.data, q.message
    if uid != C.OWNER_ID: return await q.answer("Admin only", show_alert=True)
    v, f = V(), F(); p = d.split(":")
    edit = lambda txt, kb: m.edit_text(txt, reply_markup=kb, parse_mode=H)
    if d == "vf:menu": return await edit(menu_txt(), menu_kb())
    if d == "vf:sh":
        key = ("•••• " + v["key"][-4:]) if v["key"] else "not set"
        return await edit(f"🔗 <b>Shortener Setup</b>\n\n<i>Koi bhi shortener jo <code>/api?api=KEY&url=LINK</code> support karta ho (gplinks, shrinkme, etc.).</i>\n\n"
                          f"Domain: <code>{v['domain'] or 'not set'}</code>\nAPI key: <code>{key}</code>",
                          IK([[B("Set Domain", "vf:dom")], [B("Set API Key", "vf:key")], [B("🧪 Test Shortener", "vf:test")],
                              [B("Remove Shortener", "vf:rm")], BACK("vf:menu")]))
    if d == "vf:dom": await q.answer(); return await prompt(uid, "vdom", "🔗 Shortener ka domain bhejo, jaise gplinks.in")
    if d == "vf:key": await q.answer(); return await prompt(uid, "vkey", "🔑 Shortener ki API key bhejo.")
    if d == "vf:rm":
        v["domain"] = v["key"] = ""; v["on"] = False; await K.save_cfg("verify"); await q.answer("Shortener hata diya, verification OFF")
        return await edit(menu_txt(), menu_kb())
    if d == "vf:test":
        if not (v["domain"] and v["key"]): return await q.answer("Pehle domain aur API key set karo", show_alert=True)
        await q.answer("Test kar raha hoon…"); r = await shorten(C.BASE_URL + "/")
        return await m.reply(f"🧪 Test: {r}" if r else "❌ Link nahi bana. Domain / API key check karo.", disable_web_page_preview=True)
    if d == "vf:tut":
        return await edit(f"📖 <b>Tutorial Link</b>\n\nUser ko 'How to verify' button me ye link dikhega.\n\nAbhi: <code>{v['tut'] or 'not set'}</code>",
                          IK([[B("Set Tutorial Link", "vf:tset")], [B("Remove", "vf:trm")], BACK("vf:menu")]))
    if d == "vf:tset": await q.answer(); return await prompt(uid, "vtut", "📖 Tutorial video/post ka link bhejo (https://...).")
    if d == "vf:trm":
        v["tut"] = ""; await K.save_cfg("verify"); await q.answer("Hata diya"); return await edit(menu_txt(), menu_kb())
    if d == "vf:st": return await edit(st_txt(), st_kb())
    if p[0] == "vf" and p[1] in ("s", "h"):
        v["steps" if p[1] == "s" else "hours"] = int(p[2]); await K.save_cfg("verify"); return await edit(st_txt(), st_kb())
    if d == "vf:today":
        x = await K.ST.find_one({"_id": time.strftime("%Y-%m-%d")}) or {}
        return await q.answer(f"📊 Aaj\n✅ Verified: {x.get('verified', 0)}\n📥 Files khuli: {x.get('opens', 0)}", show_alert=True)
    if d == "vf:tg":
        if not v["on"] and not (v["domain"] and v["key"]): return await q.answer("Pehle Shortener Setup karo", show_alert=True)
        if not v["on"] and not f["db"]: return await q.answer("Pehle File Settings me DB channel set karo", show_alert=True)
        v["on"] = not v["on"]; await K.save_cfg("verify"); return await edit(menu_txt(), menu_kb())
    # ----- file settings -----
    if d == "fs:menu": return await edit(fs_txt(), fs_kb())
    if d == "fs:idx": return await edit(GUIDE, IK([BACK("fs:menu")]))
    if d == "fs:db": await q.answer(); return await prompt(uid, "dbid", "🗄 DB / Index channel ki ID bhejo (-100...). Bot ko us channel me admin banao.")
    if d == "fs:pc": f["protect"] = not f["protect"]; await K.save_cfg("files"); return await edit(fs_txt(), fs_kb())
    if p[0] == "fs" and p[1] == "t": f["ttl"] = int(p[2]); await K.save_cfg("files"); return await edit(fs_txt(), fs_kb())
