import asyncio
try:                                   # faster event loop (must be set up before pyrogram/motor are imported)
    import uvloop; uvloop.install()
except ImportError:
    pass
loop = asyncio.new_event_loop(); asyncio.set_event_loop(loop)   # uvloop does not create one by itself
import logging
from aiohttp import web
from pyrogram import Client, idle
from pyrogram.enums import ParseMode
import config as C, core
from server import make_app

logging.basicConfig(level=logging.INFO)
logging.getLogger().addHandler(core.LogH())
bot = Client("storybot", C.API_ID, C.API_HASH, bot_token=C.BOT_TOKEN, in_memory=True, parse_mode=ParseMode.HTML,
             plugins=dict(root="plugins"))
core.bot = bot

async def main():
    await bot.start()
    await core.init()
    core.bg(core.sweeper())
    core.bg(core.premium_reminders())
    run = web.AppRunner(make_app()); await run.setup()
    await web.TCPSite(run, "0.0.0.0", C.PORT).start()
    await core.log("#restart\n✅ Bot started")
    await idle()

if __name__ == "__main__":
    loop.run_until_complete(main())
