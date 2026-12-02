import os

API_ID = int(os.getenv("API_ID", "0"))
API_HASH = os.getenv("API_HASH", "")
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
MONGO_URI = os.getenv("MONGO_URI", "")
OWNER_ID = int(os.getenv("OWNER_ID", "0"))
_b = os.getenv("BASE_URL", "").strip().rstrip("/")          # https://yourapp.onrender.com
BASE_URL = ("https://" + _b if _b and not _b.startswith("http") else _b).replace("http://", "https://")
BOT_USERNAME = os.getenv("BOT_USERNAME", "").strip().lstrip("@")   # without @
APP_SHORT = os.getenv("APP_SHORT", "app").strip().strip("/")          # Mini App short name from BotFather
PORT = int(os.getenv("PORT", "8080"))

PLATFORMS = ["Pocket FM", "Kuku FM", "Pratilipi FM", "YouTube"]   # edit freely
LANGS = ["Hindi", "English", "Bengali", "Tamil"]                  # edit freely

VERSION = os.getenv("VERSION", "v1.0")
DEV_NAME = os.getenv("DEV_NAME", "Developer")
DEV_LINK = os.getenv("DEV_LINK", "")   # https://t.me/yourusername
