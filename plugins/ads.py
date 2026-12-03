import time
from pyrogram import Client, filters
from pyrogram.enums import ParseMode
import config as C, core as K
from core import B, IK, CFG, owner, st

H = ParseMode.HTML
A = lambda: CFG["ads"]
F = lambda: CFG["files"]
MODES = {"every": "Every link", "some": "Some links", "alt": "Alternate links", "time": "By time"}
ADS_STEPS = {"zone", "nval", "dbid"}
BACK = lambda d: [B("« Back", d)]
TICK = lambda ok: "✅ " if ok else ""

# ---------- Monetag menu ----------
def menu_txt():
    a = A()
    return ("🎯 <b>Monetag Ads</b>\n\n<i>Users watch a short ad in a web app to unlock files and you earn from your own "
            "Monetag account. Ads can be asked on every link, some links, alternate links, or by time.</i>\n\n"
            f"Mode: <b>{MODES[a['mode']]}</b>\nZone ID: <code>{a['zone'] or 'not set'}</code>\nSteps: <b>{a['steps']}</b>")

def menu_kb():
    return IK([[B("🔑 Monetag Account", "mt:acc")], [B("🎬 Ads Tutorial", "mt:tut")], [B("🎛 Ads Mode", "mt:mode")],
               [B("⏰ Steps & Time", "mt:st")], [B("🎓 Total Ads Watched Today", "mt:today")],
               [B("🎯 Monetag Ads - " + ("✅" if A()["on"] else "❌"), "mt:tg")], BACK("adm2")])

def mode_kb():
    a = A(); return IK([[B(TICK(a["mode"] == k) + v, "mt:m:" + k)] for k, v in MODES.items()] + [BACK("mt:menu")])

def st_txt():
    a = A()
    return (f"⏰ <b>Steps & Time</b>\n\n• <b>Steps</b>: ads to watch per verification (now {a['steps']})\n"
            f"• <b>Time</b>: ad-free period in <i>By time</i> mode (now {a['time']:g} min)\n"
            f"• <b>Links N</b>: <i>Some links</i> mode asks 1 ad after every N links (now {a['n']})")

def st_kb():
    a = A()
    return IK([[B(TICK(a["steps"] == n) + f"{n} step", f"mt:s:{n}") for n in (1, 2, 3)],
               [B(TICK(a["time"] == m) + (f"{m}m" if m < 60 else f"{m // 60}h"), f"mt:t:{m}") for m in (15, 30, 60, 360, 720, 1440)],
               [B(TICK(a["n"] == n) + f"N={n}", f"mt:n:{n}") for n in (2, 3, 5, 10)], BACK("mt:menu")])

# ---------- File settings ----------
def fs_txt():
    f = F()
    return ("📁 <b>File Settings</b>\n\n"
            f"🗄 DB channel: <code>{f['db'] or 'not set'}</code>\n🛡 Protect content: <b>{'ON' if f['protect'] else 'OFF'}</b>\n"
            f"⏱ Delete delivered files after: <b>{(str(f['ttl']) + ' min') if f['ttl'] else 'never'}</b>\n\n"
            "<i>Bot files DB channel me save karta hai. Bot ko us channel ka admin banao.</i>")

def fs_kb():
    f = F()
    return IK([[B("🗄 Set DB Channel", "fs:db")], [B("🛡 Protect Content - " + ("✅" if f["protect"] else "❌"), "fs:pc")],
               [B(TICK(f["ttl"] == m) + ("Off" if m == 0 else f"{m}m"), f"fs:t:{m}") for m in (0, 5, 10, 30, 60, 120)],
               BACK("adm2")])

async def prompt(uid, step, text):
    st[uid] = {"d": {}, "step": step}
    st[uid]["msg"] = await K.bot.send_message(uid, text + "\n\n❌ Rokne ke liye /cancel")

async def ads_input(m, s):
    uid, t, step = m.from_user.id, m.text.strip(), s["step"]
    ok = IK([[B("« Menu", "adm")]])
    if step == "zone":
        if not t.isdigit(): return await m.reply("Zone ID sirf number hota hai.")
        A()["zone"] = t; await K.save_cfg("ads"); st.pop(uid); await m.reply(f"✅ Zone ID set: {t}", reply_markup=IK([[B("« Monetag Menu", "mt:menu")]]))
    elif step == "nval":
        if not t.isdigit() or int(t) < 1: return await m.reply("1 ya usse bada number bhejo.")
        A()["n"] = int(t); await K.save_cfg("ads"); st.pop(uid); await m.reply(f"✅ Ab har {t} links ke baad 1 ad.", reply_markup=IK([[B("« Monetag Menu", "mt:menu")]]))
    elif step == "dbid":
        await set_db(m, t); st.pop(uid, None)

async def set_db(m, t):
    if not t.lstrip("-").isdigit(): return await m.reply("Use: /setdb -100xxxxxxxxxx")
    r = await K.tg("sendMessage", chat_id=int(t), text="✅ DB channel connected.")
    if not r.get("ok"): return await m.reply(f"❌ Channel me message nahi gaya: {r.get('description')}\nBot ko channel ka admin banao.")
    F()["db"] = int(t); await K.save_cfg("files"); await m.reply("✅ DB channel set ho gaya.", reply_markup=IK([[B("« File Settings", "fs:menu")]]))

@Client.on_message(filters.command("setdb") & filters.private & owner)
async def setdb(c, m):
    if len(m.command) < 2: return await m.reply("Use: /setdb -100xxxxxxxxxx")
    await set_db(m, m.command[1])

@Client.on_callback_query(filters.regex(r"^(mt|fs):"))
async def cb(c, q):
    uid, d, m = q.from_user.id, q.data, q.message
    if uid != C.OWNER_ID: return await q.answer("Admin only", show_alert=True)
    a, f = A(), F(); p = d.split(":")
    if d == "mt:menu": return await m.edit_text(menu_txt(), reply_markup=menu_kb(), parse_mode=H)
    if d == "mt:acc":
        return await m.edit_text(f"🔑 <b>Monetag Account</b>\n\n<i>Zone ID: your Monetag Telegram Mini App zone (rewarded interstitial). "
            f"In your Monetag account add your bot @{C.BOT_USERNAME} as your Telegram Mini App, create a zone and send its ID here.</i>\n\n"
            f"Web app URL: <code>{C.BASE_URL}/ad</code>\n\nZone ID: <code>{a['zone'] or 'not set'}</code>", parse_mode=H,
            reply_markup=IK([[B("Set Zone ID", "mt:zone")], [B("Delete Zone ID", "mt:zdel")], BACK("mt:menu")]))
    if d == "mt:zone": await q.answer(); return await prompt(uid, "zone", "🔑 Apna Monetag Zone ID bhejo.")
    if d == "mt:zdel":
        a["zone"] = ""; a["on"] = False; await K.save_cfg("ads"); await q.answer("Zone ID delete ho gaya, ads OFF")
        return await m.edit_text(menu_txt(), reply_markup=menu_kb(), parse_mode=H)
    if d == "mt:tut":
        return await m.edit_text("🎬 <b>Ads Tutorial</b>\n\n1️⃣ monetag.com par account banao → <b>Telegram Mini App</b> tab.\n"
            f"2️⃣ <b>Add app</b> → URL: <code>{C.BASE_URL}/ad</code> (bot: @{C.BOT_USERNAME}).\n3️⃣ Us app ke liye <b>Rewarded Interstitial</b> zone banao.\n"
            "4️⃣ Zone ID copy karke <b>Monetag Account → Set Zone ID</b> me bhejo.\n5️⃣ <b>Ads Mode</b> chuno aur neeche ads <b>ON</b> karo.\n\n"
            "<i>Ad kaise dikhta hai ye Monetag approve karne ke baad hi chalega.</i>", parse_mode=H, reply_markup=IK([BACK("mt:menu")]))
    if d == "mt:mode":
        return await m.edit_text("🎛 <b>Ads Mode</b>\n\n• <b>Every link</b>: ads on every link a user opens.\n• <b>Some links</b>: 1 ad after every N links (you set N).\n"
            "• <b>Alternate links</b>: ads on 1st link, no ads on 2nd, ads on 3rd...\n• <b>By time</b>: after the ad(s) the user gets no ads for the time you set.", parse_mode=H, reply_markup=mode_kb())
    if p[0] == "mt" and p[1] == "m":
        a["mode"] = p[2]; await K.save_cfg("ads")
        if p[2] == "some": await q.answer(); return await prompt(uid, "nval", "🔢 Har kitne links ke baad 1 ad dikhana hai? (number bhejo)")
        await q.answer(MODES[p[2]] + " set"); return await m.edit_reply_markup(mode_kb())
    if d == "mt:st": return await m.edit_text(st_txt(), reply_markup=st_kb(), parse_mode=H)
    if p[0] == "mt" and p[1] in ("s", "t", "n"):
        a[{"s": "steps", "t": "time", "n": "n"}[p[1]]] = int(p[2]); await K.save_cfg("ads")
        return await m.edit_text(st_txt(), reply_markup=st_kb(), parse_mode=H)
    if d == "mt:today":
        x = await K.ST.find_one({"_id": time.strftime("%Y-%m-%d")}) or {}
        return await q.answer(f"📊 Aaj\n🎬 Ads dekhe gaye: {x.get('ads', 0)}\n📥 Files khuli: {x.get('opens', 0)}", show_alert=True)
    if d == "mt:tg":
        if not a["on"] and not a["zone"]: return await q.answer("Pehle Zone ID set karo", show_alert=True)
        if not a["on"] and not f["db"]: return await q.answer("Pehle File Settings me DB channel set karo", show_alert=True)
        a["on"] = not a["on"]; await K.save_cfg("ads")
        return await m.edit_text(menu_txt(), reply_markup=menu_kb(), parse_mode=H)
    # ----- file settings -----
    if d == "fs:menu": return await m.edit_text(fs_txt(), reply_markup=fs_kb(), parse_mode=H)
    if d == "fs:db": await q.answer(); return await prompt(uid, "dbid", "🗄 DB channel ki ID bhejo (-100...). Bot ko us channel me admin banao.")
    if d == "fs:pc":
        f["protect"] = not f["protect"]; await K.save_cfg("files")
        return await m.edit_text(fs_txt(), reply_markup=fs_kb(), parse_mode=H)
    if p[0] == "fs" and p[1] == "t":
        f["ttl"] = int(p[2]); await K.save_cfg("files")
        return await m.edit_text(fs_txt(), reply_markup=fs_kb(), parse_mode=H)
