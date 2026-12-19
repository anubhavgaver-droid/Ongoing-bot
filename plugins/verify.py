from pyrogram import Client, filters
from pyrogram.enums import ParseMode
import config as C, core as K
from core import B, IK, CFG, owner, st
from plugins.files import shorten

H = ParseMode.HTML
V = lambda: CFG["verify"]
F = lambda: CFG["files"]
ADMIN_STEPS = {"vdom", "vkey", "vtut", "dbid", "dur"}      # admin text-input steps handled here
BACK = lambda d: [B("« Back", d)]
TICK = lambda ok: "✅ " if ok else ""
okurl = lambda u: u.startswith(("http://", "https://")) and " " not in u

# ---------- custom time pickers (one screen type for every duration setting) ----------
H1, D1 = 3600, 86400
KINDS = {   # kind -> title, default unit for a bare number, presets (seconds), where Back goes, label of 0
    "val": dict(title="⏰ Verification Validity", unit="h", back="vf:st", zero=None,
                presets=[H1, 3 * H1, 6 * H1, 12 * H1, D1, 2 * D1, 7 * D1], note="Last step ke baad itni der files free rahengi."),
    "g1": dict(title="⏱ Gap: Step 1 → Step 2", unit="h", back="vf:st", zero="Instant",
               presets=[1800, H1, 3 * H1, 6 * H1, 12 * H1, D1], note="Step 1 ke baad itni der free, phir Step 2 maanga jayega (India time)."),
    "g2": dict(title="⏱ Gap: Step 2 → Step 3", unit="h", back="vf:st", zero="Instant",
               presets=[1800, H1, 3 * H1, 6 * H1, 12 * H1, D1], note="Step 2 ke baad itni der free, phir Step 3 maanga jayega (India time)."),
    "ttl": dict(title="⏱ Delete Delivered Files After", unit="m", back="fs:menu", zero="Off",
                presets=[300, 600, 1800, H1, 6 * H1, 12 * H1, D1, 2 * D1, 7 * D1], note="Bheji gayi files itni der baad delete hongi."),
    "ad": dict(title="🧹 Auto Delete Search Results", unit="m", back="adm2", zero="Off",
               presets=[300, 600, 1800, H1, 6 * H1, 12 * H1, D1], note="Search results / story cards itni der baad delete honge. Naya time sirf aage ke results par lagta hai."),
}

def cur(kind):
    if kind == "val": return V()["valid_s"]
    if kind in ("g1", "g2"): return V()["gaps"][int(kind[1]) - 1]
    if kind == "ttl": return F()["ttl_s"]
    return CFG["autodel"]

def lab(kind, secs): return KINDS[kind]["zero"] if not secs and KINDS[kind]["zero"] else K.fmt_dur(secs)

async def apply(kind, secs):
    if kind == "val": V()["valid_s"] = secs
    elif kind in ("g1", "g2"): V()["gaps"][int(kind[1]) - 1] = secs
    if kind in ("val", "g1", "g2"): await K.save_cfg("verify")
    elif kind == "ttl": F()["ttl_s"] = secs; await K.save_cfg("files")
    else: await K.set_autodel(secs)

def dur_screen(kind):
    k, c = KINDS[kind], cur(kind)
    txt = (f"<b>{k['title']}</b>\n\n<i>{k['note']}</i>\n\nAbhi: <b>{lab(kind, c)}</b>\n\n"
           "✏️ <b>Custom</b> dabake kuch bhi likho, jaise <code>45m</code>, <code>2h</code>, <code>1d</code>, <code>2d 6h</code>, <code>90 min</code>"
           + (f" ya <code>0</code> ({k['zero']})." if k["zero"] else "."))
    pre = ([0] if k["zero"] else []) + k["presets"]
    btns = [B(TICK(c == p) + lab(kind, p), f"dv:{kind}:{p}") for p in pre]
    rows = [btns[i:i + 3] for i in range(0, len(btns), 3)]
    custom = c not in pre
    rows.append([B(TICK(custom) + ("Custom: " + K.fmt_dur(c) if custom else "Custom"), f"dv:{kind}:c")])
    return txt, IK(rows + [BACK(k["back"])])

# ---------- Verification menu ----------
def menu_txt():
    v = V(); g = v["gaps"]
    gap = "".join(f"\nGap {i}→{i + 1}: <b>{lab('g' + str(i), g[i - 1])}</b>" for i in range(1, v["steps"]))
    return ("🔐 <b>Verification</b>\n\n<i>Users shortener link complete karke files unlock karte hain. "
            "1/1, 1/2 ya 1/3 steps chuno, har step ke beech ka gap aur access ki validity khud set karo. Time India (IST) me.</i>\n\n"
            f"Shortener: <code>{v['domain'] or 'not set'}</code>\nSteps: <b>1/{v['steps']}</b>{gap}\nValidity (last step ke baad): <b>{K.fmt_dur(v['valid_s'])}</b>")

def menu_kb():
    return IK([[B("🔗 Shortener Setup", "vf:sh")], [B("📖 Tutorial Link", "vf:tut")], [B("⏰ Steps, Gap & Validity", "vf:st")],
               [B("📊 Verified Today", "vf:today")], [B("🔐 Verification - " + ("✅" if V()["on"] else "❌"), "vf:tg")], BACK("adm2")])

def st_txt():
    v = V(); g = v["gaps"]
    lines = [f"⏰ <b>Steps, Gap & Validity</b>\n\n• <b>Steps</b>: 1/{v['steps']}"]
    for i in range(1, v["steps"]): lines.append(f"• <b>Gap {i}→{i + 1}</b>: Step {i} ke baad {lab('g' + str(i), g[i - 1])} free, phir Step {i + 1}")
    lines.append(f"• <b>Validity</b>: last step ke baad {K.fmt_dur(v['valid_s'])} free")
    lines.append("\n<i>Gap = pehli verification ke baad doosri kitni der baad maangi jaye. Instant = turant agla step.</i>")
    return "\n".join(lines)

def st_kb():
    v = V()
    rows = [[B(TICK(v["steps"] == n) + f"1/{n}", f"vf:s:{n}") for n in (1, 2, 3)]]
    rows += [[B(f"⏱ Gap {i}→{i + 1}: {lab('g' + str(i), v['gaps'][i - 1])}", f"dv:g{i}:show")] for i in range(1, v["steps"])]
    rows.append([B(f"⏰ Validity: {K.fmt_dur(v['valid_s'])}", "dv:val:show")])
    return IK(rows + [BACK("vf:menu")])

# ---------- File settings ----------
def fs_txt():
    f = F()
    return ("📁 <b>File Settings</b>\n\n"
            f"🗄 DB / Index channel: <code>{f['db'] or 'not set'}</code>\n🛡 Protect content: <b>{'ON' if f['protect'] else 'OFF'}</b>\n"
            f"⏱ Delete delivered files after: <b>{lab('ttl', f['ttl_s']) if not f['ttl_s'] else K.fmt_dur(f['ttl_s'])}</b>\n\n"
            "<i>Files isi channel me rehti hain. Bot ko is channel ka admin banao.</i>")

def fs_kb():
    f = F()
    return IK([[B("🗄 Set DB / Index Channel", "fs:db")], [B("📚 Index Guide", "fs:idx")],
               [B("🛡 Protect Content - " + ("✅" if f["protect"] else "❌"), "fs:pc")],
               [B("⏱ Delete After: " + lab("ttl", f["ttl_s"]), "dv:ttl:show")], BACK("adm2")])

GUIDE = ("📚 <b>Index Guide</b>\n\n1️⃣ Pehle story bot me add karo (<b>Add Story</b> → ⏭ Skip).\n"
         "2️⃣ DB/Index channel me likho: <code>Story Naam EP 1 to 10</code>\n"
         "3️⃣ Us part ki saari files channel me bhejo (ek saath ya ek-ek karke, dono chalta hai).\n"
         "4️⃣ <code>done</code> likho. Bot saari files ID order me padh ke button bana dega.\n\n"
         "Agle part ke liye phir naam + EP likho. Galti ho to <code>cancel</code> likho.")

async def prompt(uid, step, text, **extra):
    st[uid] = {"d": {}, "step": step, **extra}
    st[uid]["msg"] = await K.bot.send_message(uid, text + "\n\n❌ Rokne ke liye /cancel")

async def admin_input(m, s):
    uid, t, step = m.from_user.id, m.text.strip(), s["step"]; back = IK([[B("« Verification Menu", "vf:menu")]])
    if step == "dur":
        kind = s["kind"]; k = KINDS[kind]; secs = K.parse_dur(t, k["unit"])
        if secs is None: return await m.reply("❌ Samajh nahi aaya. Aise likho: 45m, 2h, 1d, 2d 6h  (ya 0)")
        if secs == 0 and not k["zero"]: return await m.reply("❌ Is setting me 0 nahi chalega. Kam se kam 1m likho.")
        if secs and not 60 <= secs <= 365 * 86400: return await m.reply("❌ Time 1 minute se 365 din ke beech me rakho.")
        await apply(kind, secs); st.pop(uid, None)
        return await m.reply(f"✅ {k['title']}: <b>{lab(kind, secs)}</b>", parse_mode=H, reply_markup=IK([[B("« Back", k["back"])]]))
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

@Client.on_callback_query(filters.regex(r"^(vf|fs|dv):"))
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
    if p[0] == "vf" and p[1] == "s":
        v["steps"] = int(p[2]); await K.save_cfg("verify"); return await edit(st_txt(), st_kb())
    if p[0] == "dv":                                  # custom-time pickers
        kind, val = p[1], p[2]
        if kind not in KINDS: return await q.answer()
        if val == "c":
            await q.answer(); k = KINDS[kind]
            return await prompt(uid, "dur", f"✏️ <b>{k['title']}</b>\nApna time bhejo, jaise 45m, 2h, 1d, 2d 6h" + (" (ya 0)" if k["zero"] else "") + ".", kind=kind)
        if val != "show": await apply(kind, int(val))
        return await edit(*dur_screen(kind))
    if d == "vf:today":
        x = await K.ST.find_one({"_id": K.today()}) or {}
        return await q.answer(f"📊 Aaj (IST)\n✅ Fully verified: {x.get('verified', 0)}\n🔸 Beech ke steps: {x.get('steps_done', 0)}\n📥 Files khuli: {x.get('opens', 0)}", show_alert=True)
    if d == "vf:tg":
        if not v["on"] and not (v["domain"] and v["key"]): return await q.answer("Pehle Shortener Setup karo", show_alert=True)
        if not v["on"] and not f["db"]: return await q.answer("Pehle File Settings me DB channel set karo", show_alert=True)
        v["on"] = not v["on"]; await K.save_cfg("verify"); return await edit(menu_txt(), menu_kb())
    # ----- file settings -----
    if d == "fs:menu": return await edit(fs_txt(), fs_kb())
    if d == "fs:idx": return await edit(GUIDE, IK([BACK("fs:menu")]))
    if d == "fs:db": await q.answer(); return await prompt(uid, "dbid", "🗄 DB / Index channel ki ID bhejo (-100...). Bot ko us channel me admin banao.")
    if d == "fs:pc": f["protect"] = not f["protect"]; await K.save_cfg("files"); return await edit(fs_txt(), fs_kb())
