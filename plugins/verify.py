from pyrogram import Client, filters
from pyrogram.enums import ParseMode
import config as C, core as K
from core import B, IK, CFG, owner, st
from ui import T, bq, panel, sc
from plugins.files import shorten

H = ParseMode.HTML
AK = {"k": "verify"}                      # which setup the admin is editing: "verify" = ongoing stories, "verify2" = completed stories
V = lambda: CFG[AK["k"]]
KNAME = lambda: T("🔄 Ongoing Stories") if AK["k"] == "verify" else T("✅ Completed Stories")
F = lambda: CFG["files"]
ADMIN_STEPS = {"vdom", "vkey", "vtut", "dbid", "dur"}      # admin text-input steps handled here
BACK = lambda d: [B("« Back", d)]
TICK = lambda ok: "✅ " if ok else ""
okurl = lambda u: u.startswith(("http://", "https://")) and " " not in u

# ---------- custom time pickers (one screen type for every duration setting) ----------
H1, D1 = 3600, 86400
KINDS = {   # kind -> title, default unit for a bare number, presets (seconds), where Back goes, label of 0
    "val": dict(title="⏰ Verification Validity", unit="h", back="vf:st", zero=None,
                presets=[H1, 3 * H1, 6 * H1, 12 * H1, D1, 2 * D1, 7 * D1], note="How long files stay free after the last verification step."),
    "g1": dict(title="⏱ Gap: Step 1 → Step 2", unit="h", back="vf:st", zero="Instant",
               presets=[1800, H1, 3 * H1, 6 * H1, 12 * H1, D1], note="Free access after Step 1. Step 2 is requested once this time is over (India time)."),
    "g2": dict(title="⏱ Gap: Step 2 → Step 3", unit="h", back="vf:st", zero="Instant",
               presets=[1800, H1, 3 * H1, 6 * H1, 12 * H1, D1], note="Free access after Step 2. Step 3 is requested once this time is over (India time)."),
    "ttl": dict(title="⏱ Delete Delivered Files After", unit="m", back="fs:menu", zero="Off",
                presets=[300, 600, 1800, H1, 6 * H1, 12 * H1, D1, 2 * D1, 7 * D1], note="Delivered files are removed from the user's chat after this time."),
    "ad": dict(title="🧹 Auto Delete Search Results", unit="m", back="adm2", zero="Off",
               presets=[300, 600, 1800, H1, 6 * H1, 12 * H1, D1], note="Search results and story cards are removed after this time. A new value applies to future results only."),
}

def cur(kind):
    if kind == "val": return V()["valid_s"]
    if kind in ("g1", "g2"): return V()["gaps"][int(kind[1]) - 1]
    if kind == "ttl": return F()["ttl_s"]
    return CFG["autodel"]

def lab(kind, secs): return sc(KINDS[kind]["zero"]) if not secs and KINDS[kind]["zero"] else K.fmt_dur(secs)

async def apply(kind, secs):
    if kind == "val": V()["valid_s"] = secs
    elif kind in ("g1", "g2"): V()["gaps"][int(kind[1]) - 1] = secs
    if kind in ("val", "g1", "g2"): await K.save_cfg(AK["k"])
    elif kind == "ttl": F()["ttl_s"] = secs; await K.save_cfg("files")
    else: await K.set_autodel(secs)

def dur_screen(kind):
    k, c = KINDS[kind], cur(kind)
    body = (T(k["note"]) + "\n\n" + T("Current: <b>{c}</b>", c=lab(kind, c)))
    foot = (T("✏️ Tap <b>Custom</b> and type any time, for example") + " <code>45m</code> <code>2h</code> <code>1d</code> <code>2d 6h</code> <code>90 min</code>"
            + (T(" or <code>0</code> ({z}).", z=sc(k["zero"])) if k["zero"] else "."))
    pre = ([0] if k["zero"] else []) + k["presets"]
    btns = [B(TICK(c == p) + lab(kind, p), f"dv:{kind}:{p}") for p in pre]
    rows = [btns[i:i + 3] for i in range(0, len(btns), 3)]
    custom = c not in pre
    rows.append([B(TICK(custom) + ("Custom: " + K.fmt_dur(c) if custom else "Custom"), f"dv:{kind}:c")])
    return panel(k["title"], body, foot), IK(rows + [BACK(k["back"])])

# ---------- Verification menu ----------
def menu_txt():
    v = V(); g = v["gaps"]
    lines = [T("🔗 Shortener: <code>{d}</code>", d=v["domain"] or sc("not set")), T("🪜 Steps: <b>1/{n}</b>", n=v["steps"])]
    lines += [T("⏱ Gap {a} → {b}: <b>{g}</b>", a=i, b=i + 1, g=lab("g" + str(i), g[i - 1])) for i in range(1, v["steps"])]
    lines.append(T("⏰ Validity after last step: <b>{x}</b>", x=K.fmt_dur(v["valid_s"])))
    lines.append(T("🌐 Hide shortener link: <b>{h}</b>", h=sc("ON" if v.get("hide", True) else "OFF")))
    lines.append(T("🌏 Time zone: <b>IST (UTC+5:30)</b>"))
    lines.insert(0, T("📌 Setup for: <b>{k}</b>", k=KNAME()))
    return panel("🔐 Verification", "\n".join(lines),
                 T("Users unlock files by completing shortener links. Choose the steps, the gap between them and the access time."))

def menu_kb():
    return IK([[B("🔗 Shortener Setup", "vf:sh")], [B("📖 Tutorial Link", "vf:tut")], [B("⏰ Steps, Gap & Validity", "vf:st")],
               [B("📊 Verified Today", "vf:today")], [B("🌐 Hide Shortener Link - " + ("✅" if V().get("hide", True) else "❌"), "vf:hide")],
               [B("🔐 Verification - " + ("✅" if V()["on"] else "❌"), "vf:tg")], BACK("vf:pick")])

def st_txt():
    v = V(); g = v["gaps"]
    lines = [T("🪜 Steps: <b>1/{n}</b>", n=v["steps"])]
    for i in range(1, v["steps"]):
        lines.append(T("⏱ Gap {a} → {b}: free for <b>{g}</b> after Step {a}, then Step {b}", a=i, b=i + 1, g=lab("g" + str(i), g[i - 1])))
    lines.append(T("⏰ Validity: free for <b>{x}</b> after the last step", x=K.fmt_dur(v["valid_s"])))
    return panel("⏰ Steps, Gap & Validity", "\n".join(lines),
                 T("Gap = how long after one verification the next one is requested. Instant = the next step comes right away."))

def st_kb():
    v = V()
    rows = [[B(TICK(v["steps"] == n) + f"1/{n}", f"vf:s:{n}") for n in (1, 2, 3)]]
    rows += [[B(f"⏱ Gap {i} → {i + 1}: {lab('g' + str(i), v['gaps'][i - 1])}", f"dv:g{i}:show")] for i in range(1, v["steps"])]
    rows.append([B(f"⏰ Validity: {K.fmt_dur(v['valid_s'])}", "dv:val:show")])
    return IK(rows + [BACK("vf:menu")])

# ---------- File settings ----------
def fs_txt():
    f = F()
    body = "\n".join([T("🗄 DB / Index channel: <code>{c}</code>", c=f["db"] or sc("not set")),
                      T("🛡 Protect content: <b>{p}</b>", p=sc("ON" if f["protect"] else "OFF")),
                      T("⏱ Delete delivered files after: <b>{t}</b>", t=lab("ttl", f["ttl_s"]))])
    return panel("📁 File Settings", body, T("Files are stored in the DB channel. Make the bot an admin there."))

def fs_kb():
    f = F()
    return IK([[B("🗄 Set DB / Index Channel", "fs:db")], [B("📚 Index Guide", "fs:idx")],
               [B("🛡 Protect Content - " + ("✅" if f["protect"] else "❌"), "fs:pc")],
               [B("⏱ Delete After: " + lab("ttl", f["ttl_s"]), "dv:ttl:show")], BACK("adm2")])

GUIDE = panel("📚 Index Guide", "\n".join([
    T("1️⃣ Add the story in the bot first (<b>Add Story</b> → ⏭ Skip)."),
    T("2️⃣ In the DB / Index channel write: <code>Story Name EP 1 to 10</code>"),
    T("3️⃣ Send all files of that part to the channel (together or one by one, both work)."),
    T("4️⃣ Write <code>done</code>. The bot reads every file in ID order and creates the button.")]),
    T("For the next part write the name and EP again. Made a mistake? Write <code>cancel</code>."), True)

async def prompt(uid, step, text, **extra):
    state = st.setdefault(uid, {})
    state.setdefault("d", {})
    state["step"] = step
    if extra:
        state.update(extra)
    state["msg"] = await K.bot.send_message(uid, text + "\n\n" + T("❌ Send /cancel to stop."), parse_mode=H)

async def admin_input(m, s):
    uid, t, step = m.from_user.id, m.text.strip(), s["step"]; back = IK([[B("« Verification Menu", "vf:menu")]])
    if step == "dur":
        kind = s["kind"]; k = KINDS[kind]; secs = K.parse_dur(t, k["unit"])
        if secs is None: return await m.reply(T("❌ I could not understand that. Try <code>45m</code>, <code>2h</code>, <code>1d</code> or <code>2d 6h</code> (or <code>0</code>)."))
        if secs == 0 and not k["zero"]: return await m.reply(T("❌ Zero is not allowed here. Enter at least <code>1m</code>."))
        if secs and not 60 <= secs <= 365 * 86400: return await m.reply(T("❌ Please use a time between 1 minute and 365 days."))
        await apply(kind, secs); st.pop(uid, None)
        return await m.reply(panel("✅ Saved", T("{t}: <b>{v}</b>", t=T(k["title"]), v=lab(kind, secs))), reply_markup=IK([[B("« Back", k["back"])]]))
    if step == "vdom":
        d = t.replace("https://", "").replace("http://", "").strip("/")
        if "." not in d or " " in d: return await m.reply(T("❌ Send a valid domain, for example <code>gplinks.in</code>"))
        V()["domain"] = d; await K.save_cfg(AK["k"]); st.pop(uid); await m.reply(T("✅ Domain saved: <code>{d}</code>", d=d), reply_markup=back)
    elif step == "vkey":
        V()["key"] = t; await K.save_cfg(AK["k"]); st.pop(uid)
        try: await m.delete()                       # hide the key from the chat
        except Exception: pass
        await K.bot.send_message(uid, T("✅ API key saved."), parse_mode=H, reply_markup=back)
    elif step == "vtut":
        if not okurl(t): return await m.reply(T("❌ Send a valid link (https://...)."))
        V()["tut"] = t; await K.save_cfg(AK["k"]); st.pop(uid); await m.reply(T("✅ Tutorial link saved."), reply_markup=back)
    elif step == "dbid":
        await set_db(m, t); st.pop(uid, None)

async def set_db(m, t):
    if not t.lstrip("-").isdigit(): return await m.reply(T("Use: /setdb -100xxxxxxxxxx"))
    r = await K.tg("sendMessage", chat_id=int(t), text="✅ DB / Index channel connected.")
    if not r.get("ok"): return await m.reply(T("❌ Could not post in that channel: {e}\nMake the bot an admin there.", e=r.get("description")))
    F()["db"] = int(t); await K.save_cfg("files"); await m.reply(T("✅ DB channel connected."), reply_markup=IK([[B("« File Settings", "fs:menu")]]))

@Client.on_message(filters.command("setdb") & filters.private & owner)
async def setdb(c, m):
    if len(m.command) < 2: return await m.reply(T("Use: /setdb -100xxxxxxxxxx"))
    await set_db(m, m.command[1])

@Client.on_callback_query(filters.regex(r"^(vf|fs|dv):"))
async def cb(c, q):
    uid, d, m = q.from_user.id, q.data, q.message
    if uid != C.OWNER_ID: return await q.answer(T("Admin only"), show_alert=True)
    v, f = V(), F(); p = d.split(":")
    edit = lambda txt, kb: m.edit_text(txt, reply_markup=kb, parse_mode=H)
    if d == "vf:pick":
        a, b = CFG["verify"], CFG["verify2"]; tick = lambda x: "✅" if x["on"] else "❌"
        return await edit(panel("🔐 Verification", T("🔄 Ongoing: {a}  ({s}-step, {v})\n✅ Completed: {b}  ({s2}-step, {v2})", a=tick(a), s=a["steps"], v=K.fmt_dur(a["valid_s"]), b=tick(b), s2=b["steps"], v2=K.fmt_dur(b["valid_s"])),
                                T("Each story type has its own shortener, steps, gaps and validity.")),
                          IK([[B("🔄 Ongoing Stories", "vf:k:verify")], [B("✅ Completed Stories", "vf:k:verify2")], BACK("adm2")]))
    if d.startswith("vf:k:"):
        AK["k"] = "verify2" if d == "vf:k:verify2" else "verify"; return await edit(menu_txt(), menu_kb())
    if d == "vf:menu": return await edit(menu_txt(), menu_kb())
    if d == "vf:hide":
        v["hide"] = not v.get("hide", True); await K.save_cfg(AK["k"]); return await edit(menu_txt(), menu_kb())
    if d == "vf:sh":
        key = ("•••• " + v["key"][-4:]) if v["key"] else "not set"
        body = T("Domain: <code>{d}</code>\nAPI key: <code>{k}</code>", d=v["domain"] or sc("not set"), k=key)
        return await edit(panel("🔗 Shortener Setup", body, T("Works with any shortener that supports <code>/api?api=KEY&url=LINK</code> (gplinks, shrinkme and others).")),
                          IK([[B("Set Domain", "vf:dom")], [B("Set API Key", "vf:key")], [B("🧪 Test Shortener", "vf:test")],
                              [B("Remove Shortener", "vf:rm")], BACK("vf:menu")]))
    if d == "vf:dom": await q.answer(); return await prompt(uid, "vdom", T("🔗 Send the shortener domain, for example <code>gplinks.in</code>"))
    if d == "vf:key": await q.answer(); return await prompt(uid, "vkey", T("🔑 Send the shortener API key."))
    if d == "vf:rm":
        v["domain"] = v["key"] = ""; v["on"] = False; await K.save_cfg(AK["k"]); await q.answer(T("Shortener removed. Verification is OFF."))
        return await edit(menu_txt(), menu_kb())
    if d == "vf:test":
        if not (v["domain"] and v["key"]): return await q.answer(T("Set the domain and API key first"), show_alert=True)
        await q.answer(T("Testing…")); r = await shorten(C.BASE_URL + "/", v)
        return await m.reply(T("🧪 Test result: {r}", r=r) if r else T("❌ Could not create a link. Check the domain and API key."), disable_web_page_preview=True)
    if d == "vf:tut":
        return await edit(panel("📖 Tutorial Link", T("Current: <code>{t}</code>", t=v["tut"] or sc("not set")), T("Users see this link under the 'How to verify' button.")),
                          IK([[B("Set Tutorial Link", "vf:tset")], [B("Remove", "vf:trm")], BACK("vf:menu")]))
    if d == "vf:tset": await q.answer(); return await prompt(uid, "vtut", T("📖 Send the tutorial video / post link (https://...)."))
    if d == "vf:trm":
        v["tut"] = ""; await K.save_cfg(AK["k"]); await q.answer(T("Removed")); return await edit(menu_txt(), menu_kb())
    if d == "vf:st": return await edit(st_txt(), st_kb())
    if p[0] == "vf" and p[1] == "s":
        v["steps"] = int(p[2]); await K.save_cfg(AK["k"]); return await edit(st_txt(), st_kb())
    if p[0] == "dv":                                  # custom-time pickers
        kind, val = p[1], p[2]
        if kind not in KINDS: return await q.answer()
        if val == "c":
            await q.answer(); k = KINDS[kind]
            return await prompt(uid, "dur", f"✏️ <b>{T(k['title'])}</b>\n" + T("Send your time, for example <code>45m</code>, <code>2h</code>, <code>1d</code> or <code>2d 6h</code>") + (T(" (or <code>0</code>)") if k["zero"] else "."), kind=kind)
        if val != "show": await apply(kind, int(val))
        return await edit(*dur_screen(kind))
    if d == "vf:today":
        x = await K.ST.find_one({"_id": K.today()}) or {}
        return await q.answer(T("📊 Today (IST)\n✅ Fully verified: {a}\n🔸 Middle steps: {b}\n📥 Files opened: {c}", a=x.get("verified", 0), b=x.get("steps_done", 0), c=x.get("opens", 0)), show_alert=True)
    if d == "vf:tg":
        if not v["on"] and not (v["domain"] and v["key"]): return await q.answer(T("Set up the shortener first"), show_alert=True)
        if not v["on"] and not f["db"]: return await q.answer(T("Set the DB channel in File Settings first"), show_alert=True)
        v["on"] = not v["on"]; await K.save_cfg(AK["k"]); return await edit(menu_txt(), menu_kb())
    # ----- file settings -----
    if d == "fs:menu": return await edit(fs_txt(), fs_kb())
    if d == "fs:idx": return await edit(GUIDE, IK([BACK("fs:menu")]))
    if d == "fs:db": await q.answer(); return await prompt(uid, "dbid", T("🗄 Send the DB / Index channel ID (-100...). Make the bot an admin there."))
    if d == "fs:pc": f["protect"] = not f["protect"]; await K.save_cfg("files"); return await edit(fs_txt(), fs_kb())
