import hashlib, hmac, json, logging, os, random, re, time
from urllib.parse import parse_qsl
from aiohttp import web
from pymongo import ReturnDocument
try:
    import orjson
    _dumps = lambda o: orjson.dumps(o, default=str).decode()
except ImportError:
    _dumps = lambda o: json.dumps(o, default=str)
import config as C, core as K
import stream as ST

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
    flt = {k: r.query.get(k, "") for k in ("status", "platform", "lang") if r.query.get(k)}      # category filters
    ck = f"{sort}:{skip}:{sorted(flt.items())}"
    hit = K.CACHE.get(ck) if not q else None
    if hit and time.time() - hit[0] < 15: return J(hit[1])
    if q:   # same fuzzy search as the bot
        f = {"_id": {"$in": [x[2] for x in await K.find(q, 50, 60)]}}
    else: f = {"_id": {"$type": "string"}, "name": {"$exists": True}}
    if flt.get("status") in ("ongoing", "completed"): f["status"] = flt["status"]
    for k in ("platform", "lang"):
        if flt.get(k): f[k] = flt[k]
    cur = K.S.find(f, {"buttons": 0, "photo": 0}).sort("views" if sort == "trending" else "updated", -1).skip(skip).limit(PAGE)
    data = [out(x) async for x in cur]
    if not q: K.CACHE[ck] = (time.time(), data)
    return J(data)

async def api_home(r):
    """everything the Home tab needs in one call: slider cards, rails, first page of all stories, category chips"""
    hit = K.CACHE.get("home")
    if hit and time.time() - hit[0] < 20: return J(hit[1])
    base = {"_id": {"$type": "string"}, "name": {"$exists": True}}; proj = {"buttons": 0, "photo": 0, "desc": 0}
    async def get(extra, sort, n):
        return [out(x) async for x in K.S.find({**base, **extra}, proj).sort(sort, -1).limit(n)]
    allx, trending = await get({}, "updated", PAGE), await get({}, "views", 10)
    ongoing, completed = await get({"status": "ongoing"}, "updated", 12), await get({"status": "completed"}, "updated", 12)
    # slider: the 2 newest + 2 random picks from trending / ongoing / completed, so it keeps changing
    feat = [dict(x, tag="latest") for x in allx[:2]]; used = {x["id"] for x in feat}
    pool = [dict(x, tag="trending") for x in trending] + [dict(x, tag="ongoing") for x in ongoing] + [dict(x, tag="completed") for x in completed]
    random.shuffle(pool)
    for x in pool:
        if len(feat) >= 4: break
        if x["id"] not in used: feat.append(x); used.add(x["id"])
    async def top(key):
        rows = await K.S.aggregate([{"$match": {**base, key: {"$nin": ["", None]}}}, {"$group": {"_id": "$" + key, "n": {"$sum": 1}}},
                                    {"$sort": {"n": -1}}, {"$limit": 3}]).to_list(3)
        return [[x["_id"], x["n"]] for x in rows]
    cats = {"platform": await top("platform"), "lang": await top("lang"),
            "ongoing": await K.S.count_documents({**base, "status": "ongoing"}), "completed": await K.S.count_documents({**base, "status": "completed"})}
    data = {"featured": feat, "trending": trending, "ongoing": ongoing, "completed": completed, "all": allx, "cats": cats}
    K.CACHE["home"] = (time.time(), data)
    return J(data)

async def api_story(r):
    s = await K.S.find_one_and_update({"_id": r.match_info["c"]}, {"$inc": {"views": 1}}, projection={"photo": 0})
    if not s: return J({}, status=404)
    s["buttons"] = [{"t": b["t"], "u": b.get("u", ""), "i": i, "file": "f" in b} for i, b in enumerate(s["buttons"])]
    u = verify(r.headers.get("X-Init", ""))
    s["following"] = bool(u) and await K.is_following(u["id"], r.match_info["c"])
    s["followers"] = await K.FOL.count_documents({"code": r.match_info["c"]})
    return J(out(s))

async def api_follow(r):
    u = verify(r.headers.get("X-Init", ""))
    if not u: return J({}, status=401)
    b = await r.json(); code = str(b.get("code", "")); on = bool(b.get("on"))
    if not await K.S.find_one({"_id": code}, {"_id": 1}): return J({}, status=404)
    await K.set_follow(u["id"], code, on)
    return J({"following": on, "followers": await K.FOL.count_documents({"code": code})})

async def api_me(r):
    u = verify(r.headers.get("X-Init", ""))
    if not u: return J({}, status=401)
    d = await K.U.find_one_and_update({"_id": u["id"]}, {"$setOnInsert": {"theme": "dark", "joined": time.time()}},
                                      upsert=True, return_document=ReturnDocument.AFTER)
    prem = K.CFG["premium"]
    return J({"id": u["id"], "name": u.get("first_name", ""), "views": d.get("views", 0), "pu": d.get("pu", 0), "prem": prem["on"], "username": u.get("username", ""),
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

# ---------- premium streaming ----------
PLAYER = os.path.join(ROOT, "app", "player.html")

async def api_play(r):
    d = await ST.check(r.query.get("t", ""))
    if not d: return J({"err": "premium"}, status=403)
    tracks = []
    for n, mid in enumerate(d["items"]):
        i = await ST.media_info(mid)
        if i: tracks.append({"i": n, "kind": i["kind"], "mime": i["mime"], "dur": i["dur"], "name": i["name"]})
    s = await K.S.find_one({"_id": d["code"]}, {"name": 1, "buttons": 1}) or {}
    part = s["buttons"][d["idx"]]["t"] if s.get("buttons") and d["idx"] < len(s["buttons"]) else ""
    return J({"title": s.get("name", ""), "part": part, "cover": f"/photo/{d['code']}", "tracks": tracks})

async def stream_route(r):
    d = await ST.check(r.match_info["t"])
    if not d: return web.Response(status=403, text="premium required")
    try: mid = d["items"][int(r.match_info["i"])]
    except (ValueError, IndexError): return web.Response(status=404)
    info, msg = await ST.media_info(mid), await ST.media_msg(mid)
    if not (info and msg): return web.Response(status=404)
    size = info["size"]
    try: start, end, partial = ST.parse_range(r.headers.get("Range"), size)
    except ValueError: return web.Response(status=416, headers={"Content-Range": f"bytes */{size}"})
    h = {"Content-Type": info["mime"], "Accept-Ranges": "bytes", "Cache-Control": "private, max-age=3600"}
    if size: h["Content-Length"] = str(end - start + 1)
    if partial: h["Content-Range"] = f"bytes {start}-{end}/{size}"
    resp = web.StreamResponse(status=206 if partial else 200, headers=h)
    await resp.prepare(r)
    if r.method == "HEAD": return resp
    skip, left = start % ST.CH, (end - start + 1) if size else None
    try:
        async for chunk in K.bot.stream_media(msg, offset=start // ST.CH):
            if skip: chunk, skip = chunk[skip:], 0
            if left is not None:
                chunk = chunk[:left]; left -= len(chunk)
            await resp.write(chunk)
            if left is not None and left <= 0: break
    except (ConnectionResetError, ConnectionError): pass       # the player closed the connection (seeking): normal
    return resp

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
                    web.get("/api/stories", api_list), web.get("/api/home", api_home), web.get("/api/story/{c}", api_story),
                    web.get("/api/me", api_me), web.post("/api/follow", api_follow), web.post("/api/theme", api_theme),
                    web.get("/photo/{c}", photo_route),
                    web.get("/player", lambda r: web.FileResponse(PLAYER)),
                    web.get("/api/play", api_play), web.get("/stream/{t}/{i}", stream_route)])
    return app
