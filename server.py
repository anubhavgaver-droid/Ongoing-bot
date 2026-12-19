import hashlib, hmac, json, logging, os, re, time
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
ROOT = os.path.dirname(os.path.abspath(__file__))     # app/ is found even when the bot is started from another folder
INDEX = os.path.join(ROOT, "app", "index.html")
PAGE = 50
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
    skip = max(0, min(int(r.query.get("skip", 0) or 0), 5000)) if not q else 0
    ck = f"{sort}:{skip}"
    hit = K.CACHE.get(ck) if not q else None
    if hit and time.time() - hit[0] < 15: return J(hit[1])
    if q:   # same fuzzy search as the bot
        f = {"_id": {"$in": [x[2] for x in await K.find(q, 50, 60)]}}
    else: f = {"_id": {"$type": "string"}, "name": {"$exists": True}}
    cur = K.S.find(f, {"buttons": 0, "photo": 0}).sort("views" if sort == "trending" else "updated", -1).skip(skip).limit(PAGE)
    data = [out(x) async for x in cur]
    if not q: K.CACHE[ck] = (time.time(), data)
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

def make_app():
    app = web.Application(middlewares=[errs])
    app.add_routes([web.get("/", lambda r: web.FileResponse(INDEX)),
                    web.get("/app", lambda r: web.FileResponse(INDEX)),
                    web.get("/health", lambda r: web.Response(text="ok")),
                    web.static("/static", os.path.join(ROOT, "app")),
                    web.get("/api/stories", api_list), web.get("/api/story/{c}", api_story),
                    web.get("/api/me", api_me), web.post("/api/theme", api_theme),
                    web.get("/photo/{c}", photo_route)])
    return app
