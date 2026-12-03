import hashlib, hmac, json, logging, re, time
from urllib.parse import parse_qsl
from aiohttp import web
from pymongo import ReturnDocument
try:
    import orjson
    _dumps = lambda o: orjson.dumps(o, default=str).decode()
except ImportError:
    _dumps = lambda o: json.dumps(o, default=str)
import config as C, core as K

pc = {}
def J(d, **k): return web.json_response(d, dumps=_dumps, **k)

def verify(init):
    try:
        p = dict(parse_qsl(init, keep_blank_values=True)); h = p.pop("hash")
        chk = "\n".join(f"{k}={v}" for k, v in sorted(p.items()))
        key = hmac.new(b"WebAppData", C.BOT_TOKEN.encode(), hashlib.sha256).digest()
        if hmac.new(key, chk.encode(), hashlib.sha256).hexdigest() == h: return json.loads(p["user"])
    except Exception: pass

def out(x): x["id"] = str(x.pop("_id")); return x

async def api_list(r):
    q, sort = r.query.get("q", ""), r.query.get("sort", "new")
    hit = K.CACHE.get(sort) if not q else None
    if hit and time.time() - hit[0] < 15: return J(hit[1])
    if q:   # same fuzzy search as the bot
        f = {"_id": {"$in": [x[2] for x in await K.find(q, 50, 60)]}}
    else: f = {"_id": {"$type": "string"}, "name": {"$exists": True}}
    cur = K.S.find(f, {"buttons": 0, "photo": 0}).sort("views" if sort == "trending" else "updated", -1).limit(50)
    data = [out(x) async for x in cur]
    if not q: K.CACHE[sort] = (time.time(), data)
    return J(data)

async def api_story(r):
    s = await K.S.find_one_and_update({"_id": r.match_info["c"]}, {"$inc": {"views": 1}}, projection={"photo": 0})
    if not s: return J({}, status=404)
    s["buttons"] = [{"t": b["t"], "u": b.get("u", ""), "i": i, "file": "f" in b} for i, b in enumerate(s["buttons"])]
    return J(out(s))

async def api_me(r):
    u = verify(r.headers.get("X-Init", ""))
    if not u: return J({}, status=401)
    d = await K.U.find_one_and_update({"_id": u["id"]}, {"$setOnInsert": {"theme": "dark", "joined": time.time()}},
                                      upsert=True, return_document=ReturnDocument.AFTER)
    return J({"id": u["id"], "name": u.get("first_name", ""), "username": u.get("username", ""),
              "photo": u.get("photo_url", ""), "theme": d.get("theme", "dark"), "joined": d.get("joined", time.time()),
              "base": f"https://t.me/{C.BOT_USERNAME}/{C.APP_SHORT}", "bot": f"https://t.me/{C.BOT_USERNAME}"})

async def api_theme(r):
    u = verify(r.headers.get("X-Init", ""))
    if not u: return J({}, status=401)
    th = (await r.json()).get("theme")
    if th in ("dark", "light", "pink"): await K.U.update_one({"_id": u["id"]}, {"$set": {"theme": th}})
    return J({"ok": 1})

async def photo_route(r):
    c = r.match_info["c"]
    if c not in pc:
        s = await K.S.find_one({"_id": c})
        if not s: return web.Response(status=404)
        if len(pc) > 150: pc.pop(next(iter(pc)))      # keep memory small on free tier
        pc[c] = (await K.bot.download_media(s["photo"], in_memory=True)).getvalue()
    return web.Response(body=pc[c], content_type="image/jpeg", headers={"Cache-Control": "public,max-age=86400"})

@web.middleware
async def errs(request, handler):
    try:
        resp = await handler(request)
        if resp.content_type in ("application/json", "text/html", "application/javascript", "text/javascript", "text/css"):
            resp.enable_compression()
        return resp
    except web.HTTPException: raise
    except Exception as e:
        logging.exception("api error " + request.path)
        return J({"error": f"{type(e).__name__}: {e}"}, status=500)

AD_HTML = """<!DOCTYPE html><html><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<script src="//libtl.com/sdk.js" data-zone="__Z__" data-sdk="show___Z__"></script>
<style>body{margin:0;min-height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:18px;background:#0d0a1f;color:#f0edff;font:16px system-ui,sans-serif;text-align:center;padding:24px;box-sizing:border-box}
.eq{display:flex;gap:6px;align-items:flex-end;height:54px}.eq i{width:8px;height:100%;border-radius:4px;background:linear-gradient(#ff3d81,#ffb547);animation:e 1s ease-in-out infinite;transform-origin:bottom}
.eq i:nth-child(2){animation-delay:.15s}.eq i:nth-child(3){animation-delay:.3s}.eq i:nth-child(4){animation-delay:.45s}.eq i:nth-child(5){animation-delay:.6s}@keyframes e{0%,100%{transform:scaleY(.25)}50%{transform:scaleY(1)}}
button{border:0;border-radius:14px;padding:14px 28px;font:600 16px system-ui;color:#fff;background:linear-gradient(90deg,#ff3d81,#ffb547)}p{color:#9c94c9;margin:0}</style></head><body>
<div class=eq><i></i><i></i><i></i><i></i><i></i></div><h2 id=h style="margin:0">Watch a short ad</h2><p id=s>Step 0/__N__ — tap the button to unlock your file</p>
<button id=b onclick="go()">▶ Watch Ad</button>
<script>const tg=Telegram.WebApp;tg.ready();tg.expand();const N=__N__,tok=new URLSearchParams(location.search).get("t"),$=i=>document.getElementById(i);
async function go(){$("b").disabled=true;try{for(let i=1;i<=N;i++){$("s").textContent="Ad "+i+"/"+N+"…";await window["show___Z__"]();}
const r=await fetch("/api/verify",{method:"POST",headers:{"X-Init":tg.initData,"Content-Type":"application/json"},body:JSON.stringify({token:tok,steps:N})});
if(!r.ok)throw 0;$("h").textContent="✅ Verified!";$("s").textContent="Go back to the bot and tap Get File";$("b").style.display="none";setTimeout(()=>tg.close(),1500)}
catch(e){$("s").textContent="Ad did not finish. Please try again.";$("b").disabled=false}}</script></body></html>"""

async def ad_page(r):
    zone = K.CFG["ads"]["zone"]
    t = await K.VER.find_one({"_id": r.query.get("t", "")})
    if not zone or not t: return web.Response(text="Verification link expired. Please try again from the bot.", status=410)
    return web.Response(text=AD_HTML.replace("__Z__", str(zone)).replace("__N__", str(t["steps"])), content_type="text/html")

async def api_verify(r):
    u = verify(r.headers.get("X-Init", ""))
    if not u: return J({"error": "auth"}, status=401)
    d = await r.json(); t = await K.VER.find_one({"_id": d.get("token")})
    if not t or t["uid"] != u["id"] or time.time() - t["t"] > 900: return J({"error": "invalid"}, status=400)
    if not t["ok"]:
        if int(d.get("steps", 0)) < t["steps"]: return J({"error": "steps"}, status=400)
        await K.VER.update_one({"_id": t["_id"]}, {"$set": {"ok": True}})
        await K.ST.update_one({"_id": time.strftime("%Y-%m-%d")}, {"$inc": {"ads": t["steps"]}}, upsert=True)
        a = K.CFG["ads"]
        if a["mode"] == "time": await K.U.update_one({"_id": u["id"]}, {"$set": {"free": time.time() + a["time"] * 60}}, upsert=True)
        await K.tg("sendMessage", chat_id=u["id"], parse_mode="HTML",
                   text="🎉 <b>You are successfully verified!</b>\n\nTap the button below to get your file.",
                   reply_markup={"inline_keyboard": [[{"text": "📥 Get File", "callback_data": "dl:" + t["_id"]}]]})
    return J({"ok": 1})

def make_app():
    app = web.Application(middlewares=[errs])
    app.add_routes([web.get("/", lambda r: web.FileResponse("app/index.html")),
                    web.get("/app", lambda r: web.FileResponse("app/index.html")),
                    web.static("/static", "app"),
                    web.get("/api/stories", api_list), web.get("/api/story/{c}", api_story),
                    web.get("/ad", ad_page), web.post("/api/verify", api_verify), web.get("/api/me", api_me), web.post("/api/theme", api_theme),
                    web.get("/photo/{c}", photo_route)])
    return app
