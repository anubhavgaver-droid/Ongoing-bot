try:                                   # faster event loop (must be installed before anything else)
    import uvloop; uvloop.install()
except ImportError:
    pass
import asyncio, logging
from aiohttp import web
from pyrogram import Client, idle
import config as C, core
from server import make_app

logging.basicConfig(level=logging.INFO)
logging.getLogger().addHandler(core.LogH())
bot = Client("storybot", C.API_ID, C.API_HASH, bot_token=C.BOT_TOKEN, in_memory=True,
             plugins=dict(root="plugins"))
core.bot = bot

async def main():
    await bot.start()
    await core.init()
    run = web.AppRunner(make_app()); await run.setup()
    await web.TCPSite(run, "0.0.0.0", C.PORT).start()
    await core.log("#restart\n✅ Bot started")
    await idle()

if __name__ == "__main__":
    asyncio.get_event_loop().run_until_complete(main())
