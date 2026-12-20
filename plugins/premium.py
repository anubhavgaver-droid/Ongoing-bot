import html, re, time
from pyrogram import Client, filters
from pyrogram.enums import ParseMode
import config as C, core as K
from core import B, IK, CFG, U, owner, st, rid
from ui import T, bq, panel, sc
from plugins.verify import prompt

H = ParseMode.HTML
P = lambda: CFG["premium"]
DAY = 86400
PM_STEPS = {"pmid", "pmrm", "pmdur", "pmplan", "pmdet", "pmupi", "pmqr"}      # admin text/photo steps handled here
TICK = lambda ok: "✅ " if ok else "❌ "
BACK = lambda d, t="« Back": [B(t, d)]
PERKS = {"skipver": "⏭ Skip Verification", "fwd": "📤 Allow Forwarding & Saving", "nodel": "♾ Keep Files (No Auto-Delete)", "stream": "🎬 Streaming Player"}
DEFAULT_DETAILS = CFG["premium"]["details"]
money = lambda x: f"{float(x):g}"

# =====================================================================================================
#  ADMIN: Premium Menu
# =====================================================================================================
async def stats():
    now = time.time()
    active = await U.count_documents({"pu": {"$gt": now}})
    ever = await U.count_documents({"pu": {"$exists": True}})
    pend = await K.PAY.count_documents({"status": "pending"})
    agg = await K.PAY.aggregate([{"$match": {"status": "approved"}}, {"$group": {"_id": None, "t": {"$sum": "$plan.price"}, "n": {"$sum": 1}}}]).to_list(1)
    return active, ever, pend, (agg[0]["t"] if agg else 0), (agg[0]["n"] if agg else 0)

async def menu_txt():
    p = P(); active, ever, pend, rev, paid = await stats()
    body = "\n".join([T("💎 Premium: <b>{s}</b>", s=sc("ON" if p["on"] else "OFF")),
                      T("👥 Active users: <b>{a}</b>  (ever: {e})", a=active, e=ever),
                      T("🧾 Pending payments: <b>{n}</b>", n=pend),
                      T("💰 Approved payments: <b>{n}</b>  (₹{r})", n=paid, r=money(rev)),
                      T("💳 Plans: <b>{n}</b>", n=len(p["plans"])),
                      T("🏦 UPI: <b>{u}</b>   🖼 QR: <b>{q}</b>", u=sc("set" if p["upi"] else "not set"), q=sc("set" if p["qr"] else "not set"))])
    return panel("💎 Premium Menu", body, T("Add or remove users, set plans, payment details and perks."))

def menu_kb():
    return IK([[B("💎 Premium - " + ("✅" if P()["on"] else "❌"), "pm:tg")],
               [B("➕ Add User", "pm:add"), B("➖ Remove User", "pm:rm")],
               [B("👥 Premium Users", "pm:list")],
               [B("💳 Plans", "pm:plans"), B("📝 Plan Details", "pm:det")],
               [B("💰 UPI & QR", "pm:pay"), B("⚙️ Perks", "pm:perks")],
               [B("🔔 Expiry Reminders - " + ("✅" if P().get("remind", True) else "❌"), "pm:rem")], BACK("adm2")])

def plans_screen():
    pl = P()["plans"]
    body = "\n".join(T("{i}. <b>{n}</b> — {d} days — ₹{p}", i=i, n=html.escape(x["name"]), d=x["days"], p=money(x["price"])) for i, x in enumerate(pl, 1)) or T("No plans yet.")
    rows = [[B("➕ Add Plan", "pm:padd")]] + [[B("🗑 " + x["name"], "pm:pd:" + x["id"], raw=True)] for x in pl]
    return panel("💳 Premium Plans", body, T("Users see these plans when they tap Premium.")), IK(rows + [BACK("pm:menu")])

def perks_screen():
    pk = P()["perks"]
    rows = [[B(TICK(pk[k]) + lab, "pm:pk:" + k)] for k, lab in PERKS.items()]
    return panel("⚙️ Premium Perks", T("Choose what premium users get."), T("Applies only while premium is ON and the user's plan is active.")), IK(rows + [BACK("pm:menu")])

def pay_screen():
    p = P()
    body = T("🏦 UPI ID: {u}\n🖼 QR image: <b>{q}</b>", u=f"<code>{html.escape(p['upi'])}</code>" if p["upi"] else sc("not set"), q=sc("set" if p["qr"] else "not set"))
    rows = [[B("🏦 Set UPI ID", "pm:upi"), B("🖼 Set QR Image", "pm:qr")]] + ([[B("🗑 Remove QR", "pm:qrx")]] if p["qr"] else [])
    return panel("💰 UPI & QR", body, T("Shown to users on the payment screen.")), IK(rows + [BACK("pm:menu")])

def dur_kb(target):
    rows = [[B(f"💎 {x['name']} • {x['days']}d", f"pm:ad:{target}:{x['days']}", raw=True)] for x in P()["plans"]]
    rows.append([B(f"{d} Days", f"pm:ad:{target}:{d}") for d in (7, 30, 90, 365)])
    return IK(rows + [[B("✏️ Custom", f"pm:ac:{target}")], BACK("pm:menu", "❌ Cancel")])

async def give(target, secs):
    """adds premium and tells the user; returns the expiry"""
    until = await K.grant(target, secs)
    try:
        await K.bot.send_message(target, panel("🎉 Premium Activated", T("⏳ <b>Valid till:</b> {u}", u=K.fmt_ist(until)),
                                              T("Enjoy your premium perks. Thank you for the support!")))
    except Exception: pass
    return until

async def pm_input(m, s):
    uid, t, step = m.from_user.id, m.text.strip(), s["step"]; back = IK([BACK("pm:menu", "« Premium Menu")])
    if step in ("pmid", "pmrm"):
        if not t.isdigit(): return await m.reply(T("❌ Send a numeric Telegram user ID."))
        target = int(t); st.pop(uid, None)
        if step == "pmid":
            return await m.reply(panel("➕ Add Premium", T("User ID: <code>{u}</code>", u=target), T("Choose the duration 👇")), reply_markup=dur_kb(target))
        u = await U.find_one({"_id": target})
        if not (u and u.get("pu", 0) > time.time()): return await m.reply(T("ℹ️ This user does not have active premium."), reply_markup=back)
        await U.update_one({"_id": target}, {"$unset": {"pu": ""}})
        try: await K.bot.send_message(target, panel("💎 Premium Ended", T("Your premium plan was removed by the admin.")))
        except Exception: pass
        return await m.reply(T("✅ Premium removed for <code>{u}</code>.", u=target), reply_markup=back)
    if step == "pmdur":
        secs = K.parse_dur(t, "d")
        if not secs or not 3600 <= secs <= 3650 * DAY: return await m.reply(T("❌ Send a time such as <code>30d</code>, <code>90d</code> or <code>1d 12h</code>."))
        target = s["uid"]; st.pop(uid, None); until = await give(target, secs)
        return await m.reply(panel("✅ Premium Added", T("User: <code>{u}</code>\n⏳ Valid till: <b>{t}</b>", u=target, t=K.fmt_ist(until))), reply_markup=back)
    if step == "pmplan":
        parts = [x.strip() for x in t.split("|")]
        try:
            assert len(parts) == 3 and 0 < len(parts[0]) <= 30
            days = (K.parse_dur(parts[1], "d") or 0) // DAY; price = float(re.sub(r"[^\d.]", "", parts[2]))
            assert days >= 1 and price > 0
        except Exception:
            return await m.reply(T("❌ Use this format: <code>Name | days | price</code>  for example <code>Monthly | 30 | 99</code>"))
        P()["plans"].append({"id": rid(), "name": parts[0], "days": int(days), "price": price}); await K.save_cfg("premium"); st.pop(uid, None)
        return await m.reply(T("✅ Plan added: <b>{n}</b> — {d} days — ₹{p}", n=html.escape(parts[0]), d=int(days), p=money(price)), reply_markup=IK([BACK("pm:plans", "« Plans")]))
    if step == "pmdet":
        if len(t) > 1500: return await m.reply(T("❌ Please keep it under 1500 characters."))
        P()["details"] = t; await K.save_cfg("premium"); st.pop(uid, None)
        return await m.reply(T("✅ Plan details saved."), reply_markup=IK([BACK("pm:det", "« Plan Details")]))
    if step == "pmupi":
        if "@" not in t or " " in t or len(t) > 60: return await m.reply(T("❌ Send a valid UPI ID, for example <code>name@bank</code>"))
        P()["upi"] = t; await K.save_cfg("premium"); st.pop(uid, None)
        return await m.reply(T("✅ UPI ID saved."), reply_markup=IK([BACK("pm:pay", "« UPI & QR")]))

async def pm_media(m, s):
    if not m.photo: return await m.reply(T("❌ Send the QR as a photo."))
    P()["qr"] = m.photo.file_id; await K.save_cfg("premium"); st.pop(m.from_user.id, None)
    try: await s["msg"].delete()
    except Exception: pass
    await m.reply(T("✅ QR image saved."), reply_markup=IK([BACK("pm:pay", "« UPI & QR")]))

@Client.on_callback_query(filters.regex(r"^pm:"))
async def admin_cb(c, q):
    uid, d, m = q.from_user.id, q.data, q.message; p = d.split(":")
    if uid != C.OWNER_ID: return await q.answer(T("Admin only"), show_alert=True)
    edit = lambda txt, kb: m.edit_text(txt, reply_markup=kb)
    if d == "pm:menu": return await edit(await menu_txt(), menu_kb())
    if d == "pm:rem": P()["remind"] = not P().get("remind", True); await K.save_cfg("premium"); return await edit(await menu_txt(), menu_kb())
    if d == "pm:tg": P()["on"] = not P()["on"]; await K.save_cfg("premium"); return await edit(await menu_txt(), menu_kb())
    if d == "pm:add": await q.answer(); return await prompt(uid, "pmid", T("➕ Send the user's Telegram ID."))
    if d == "pm:rm": await q.answer(); return await prompt(uid, "pmrm", T("➖ Send the Telegram ID of the user to remove."))
    if p[1] == "ac":
        await q.answer()
        st[uid] = {"step": "pmdur", "uid": int(p[2])}
        return await prompt(uid, "pmdur", T("✏️ Send the duration, for example <code>30d</code> or <code>90d</code>."))
    if p[1] == "ad":
        until = await give(int(p[2]), int(p[3]) * DAY)
        return await edit(panel("✅ Premium Added", T("User: <code>{u}</code>\n⏳ Valid till: <b>{t}</b>", u=p[2], t=K.fmt_ist(until))), IK([BACK("pm:menu", "« Premium Menu")]))
    if d == "pm:list":
        now = time.time(); n = await U.count_documents({"pu": {"$gt": now}})
        L = [x async for x in U.find({"pu": {"$gt": now}}, {"name": 1, "pu": 1}).sort("pu", 1).limit(40)]
        lines = "\n".join(f"• <code>{x['_id']}</code> {html.escape(x.get('name') or '-')} — {K.fmt_ist(x['pu'])}" for x in L) or T("No active premium users.")
        more = T("\n… and {n} more", n=n - len(L)) if n > len(L) else ""
        return await edit(panel("👥 Premium Users", T("Total active: <b>{n}</b>", n=n) + "\n\n" + lines + more, T("Sorted by the nearest expiry."), True), IK([BACK("pm:menu")]))
    if d == "pm:plans": return await edit(*plans_screen())
    if d == "pm:padd": await q.answer(); return await prompt(uid, "pmplan", T("💳 Send the plan as <code>Name | days | price</code>\nExample: <code>Monthly | 30 | 99</code>"))
    if p[1] == "pd":
        P()["plans"] = [x for x in P()["plans"] if x["id"] != p[2]]; await K.save_cfg("premium"); await q.answer(T("Plan deleted"))
        return await edit(*plans_screen())
    if d == "pm:det":
        body = bq(html.escape(P()["details"]), True)
        return await edit(f"<b>{sc('📝 Plan Details')}</b>\n\n{body}\n\n" + T("This text is shown to users on the Premium screen: speed, forwarding, streaming and anything else the plan includes."),
                          IK([[B("✏️ Edit Details", "pm:dete"), B("♻️ Reset", "pm:detr")], BACK("pm:menu")]))
    if d == "pm:dete": await q.answer(); return await prompt(uid, "pmdet", T("📝 Send the plan details text (what the user gets with premium)."))
    if d == "pm:detr": P()["details"] = DEFAULT_DETAILS; await K.save_cfg("premium"); await q.answer(T("Reset")); return await edit(await menu_txt(), menu_kb())
    if d == "pm:pay": return await edit(*pay_screen())
    if d == "pm:upi": await q.answer(); return await prompt(uid, "pmupi", T("🏦 Send your UPI ID, for example <code>name@bank</code>."))
    if d == "pm:qr": await q.answer(); return await prompt(uid, "pmqr", T("🖼 Send the QR code image as a photo."))
    if d == "pm:qrx": P()["qr"] = ""; await K.save_cfg("premium"); await q.answer(T("QR removed")); return await edit(*pay_screen())
    if d == "pm:perks": return await edit(*perks_screen())
    if p[1] == "pk" and p[2] in PERKS:
        P()["perks"][p[2]] = not P()["perks"][p[2]]; await K.save_cfg("premium"); return await edit(*perks_screen())

# =====================================================================================================
#  USER: Premium screen, payment and screenshot
# =====================================================================================================
async def user_screen(uid):
    p = P(); u = await U.find_one({"_id": uid}) or {}
    if not p["on"]: return panel("💎 Premium", T("Premium is not available right now.")), IK([BACK("home", "⬅️ Back")])
    act = u.get("pu", 0) > time.time()
    status = T("✅ <b>Active</b> until {u}", u=K.fmt_ist(u["pu"])) if act else T("❌ <b>Not active</b>")
    plans = "\n".join(T("{i}. <b>{n}</b> — {d} days — ₹{p}", i=i, n=html.escape(x["name"]), d=x["days"], p=money(x["price"])) for i, x in enumerate(p["plans"], 1))
    txt = (f"<b>{sc('💎 Premium')}</b>\n\n{bq(T('📌 Status: ') + status)}\n\n"
           f"{bq('<b>' + sc('✨ What you get') + '</b>' + chr(10) + html.escape(p['details']), True)}\n\n"
           + (f"{bq(plans)}\n\n" + T("Choose a plan below 👇") if plans else T("Plans will be announced soon.")))
    rows = [[B(f"💎 {x['name']} • {x['days']}d • ₹{money(x['price'])}", "pu:buy:" + x["id"], raw=True)] for x in p["plans"]]
    return txt, IK(rows + [BACK("home", "⬅️ Back")])

async def swap(q, txt, kb):
    """edit the message, or replace it when it is a photo (QR screen)"""
    try: await q.message.edit_text(txt, reply_markup=kb)
    except Exception:
        try: await q.message.delete()
        except Exception: pass
        await K.bot.send_message(q.message.chat.id, txt, reply_markup=kb)

@Client.on_message(filters.command("premium") & filters.private)
async def premium_cmd(c, m):
    txt, kb = await user_screen(m.from_user.id); await m.reply(txt, reply_markup=kb)

@Client.on_callback_query(filters.regex(r"^pu:"))
async def user_cb(c, q):
    uid, d = q.from_user.id, q.data; p = d.split(":"); pr = P()
    if d in ("pu:menu", "pu:new") and not pr["on"]: return await q.answer(T("Premium is not available right now"), show_alert=True)
    if d == "pu:new":                                   # from the verification message: a NEW reply, the original message stays as it is
        await q.answer(); txt, kb = await user_screen(uid); return await q.message.reply(txt, reply_markup=kb)
    if d == "pu:menu": K.PW.pop(uid, None); await q.answer(); return await swap(q, *await user_screen(uid))
    if d == "pu:x": K.PW.pop(uid, None); await q.answer(T("Cancelled")); return await swap(q, *await user_screen(uid))
    if not pr["on"]: return await q.answer(T("Premium is not available right now"), show_alert=True)
    plan = next((x for x in pr["plans"] if x["id"] == p[2]), None) if len(p) > 2 else None
    if not plan: return await q.answer(T("This plan is no longer available"), show_alert=True)
    if p[1] == "buy":
        if not (pr["upi"] or pr["qr"]): return await q.answer(T("Payments are not set up yet. Please contact the admin."), show_alert=True)
        body = T("💎 <b>Plan:</b> {n}\n⏳ <b>Duration:</b> {d} days\n💰 <b>Amount:</b> ₹{a}", n=html.escape(plan["name"]), d=plan["days"], a=money(plan["price"]))
        if pr["upi"]: body += T("\n🏦 <b>UPI ID:</b> ") + f"<code>{html.escape(pr['upi'])}</code>"
        txt = panel("💳 Payment", body, T("1️⃣ Pay the exact amount.\n2️⃣ Tap <b>Send Screenshot</b> and send your payment proof.\n3️⃣ Your plan is activated after the admin approves it."))
        kb = IK([[B("📸 Send Screenshot", "pu:ss:" + plan["id"])], [B("❌ Cancel", "pu:x")]])
        await q.answer()
        try: await q.message.delete()
        except Exception: pass
        if pr["qr"]:
            try: return await K.bot.send_photo(uid, pr["qr"], caption=txt, reply_markup=kb)
            except Exception: pass
        return await K.bot.send_message(uid, txt, reply_markup=kb)
    if p[1] == "ss":
        if await K.PAY.find_one({"uid": uid, "status": "pending"}): return await q.answer(T("You already have a payment waiting for approval."), show_alert=True)
        K.PW[uid] = {"plan": plan["id"], "t": time.time()}; await q.answer()
        return await K.bot.send_message(uid, panel("📸 Send Your Screenshot", T("Send the payment screenshot as a photo now."), T("❌ Send /cancel to stop.")))

async def _waiting(_, __, m): return bool(m.from_user) and m.from_user.id in K.PW
waiting = filters.create(_waiting)

@Client.on_message(filters.private & (filters.photo | filters.document) & waiting)
async def screenshot(c, m):
    uid, u = m.from_user.id, m.from_user
    if m.document and not (m.document.mime_type or "").startswith("image/"): return await m.reply(T("❌ Please send the screenshot as an image."))
    w = K.PW.pop(uid); plan = next((x for x in P()["plans"] if x["id"] == w["plan"]), None)
    if not plan or time.time() - w["t"] > 3600: return await m.reply(T("⌛ This request expired. Open Premium and try again."))
    pid = rid() + rid()
    await K.PAY.insert_one({"_id": pid, "uid": uid, "name": u.first_name, "username": u.username, "plan": plan, "status": "pending", "at": time.time()})
    who = f"{html.escape(u.first_name or '-')} (<code>{uid}</code>)" + (f" @{u.username}" if u.username else "")
    cap = panel("💳 New Payment", T("👤 <b>User:</b> ") + who + "\n" + T("💎 <b>Plan:</b> {n} — {d} days\n💰 <b>Amount:</b> ₹{a}\n🕒 <b>Time:</b> {t}\n🆔 <b>Request:</b> <code>{r}</code>",
                n=html.escape(plan["name"]), d=plan["days"], a=money(plan["price"]), t=K.fmt_ist(time.time()), r=pid), T("#payment"))
    kb = IK([[B("✅ Approve", f"pa:ok:{pid}"), B("❌ Reject", f"pa:no:{pid}")]])
    for dest in (K.LOG["chat"], C.OWNER_ID):                     # log channel first, the owner's chat as a fallback
        if not dest: continue
        try: await m.copy(dest, caption=cap, reply_markup=kb); break
        except Exception: continue
    await m.reply(panel("✅ Screenshot Received", T("Your payment is waiting for approval. You will be notified here once it is reviewed."), T("Request ID: <code>{r}</code>", r=pid)))

@Client.on_callback_query(filters.regex(r"^pa:"))
async def payment_cb(c, q):
    _, act, pid = q.data.split(":")
    if q.from_user.id != C.OWNER_ID: return await q.answer(T("Admin only"), show_alert=True)
    new = "approved" if act == "ok" else "rejected"
    x = await K.PAY.find_one_and_update({"_id": pid, "status": "pending"}, {"$set": {"status": new, "by": q.from_user.id, "ts": time.time()}})
    if not x: return await q.answer(T("Already handled"), show_alert=True)
    if act == "ok":
        until = await K.grant(x["uid"], x["plan"]["days"] * DAY)
        tail = T("✅ <b>Approved</b> by {a} — valid till {u}", a=html.escape(q.from_user.first_name or "admin"), u=K.fmt_ist(until))
        note = panel("🎉 Payment Approved", T("💎 <b>Plan:</b> {n}\n⏳ <b>Valid till:</b> {u}", n=html.escape(x["plan"]["name"]), u=K.fmt_ist(until)), T("Your premium is active now. Thank you!"))
    else:
        tail = T("❌ <b>Rejected</b> by {a}", a=html.escape(q.from_user.first_name or "admin"))
        note = panel("❌ Payment Rejected", T("We could not verify your payment."), T("If you were charged, please contact the admin with your Request ID: ") + f"<code>{pid}</code>")
    try: await K.bot.send_message(x["uid"], note)
    except Exception: pass
    old = q.message.caption.html if q.message.caption else (q.message.text.html if q.message.text else "")
    try: await q.message.edit_caption(f"{old}\n\n{tail}") if q.message.caption else await q.message.edit_text(f"{old}\n\n{tail}")
    except Exception: pass
    await q.answer(T("Done"))
