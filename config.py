import os

API_ID = int(os.getenv("API_ID", "0"))
API_HASH = os.getenv("API_HASH", "")
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
MONGO_URI = os.getenv("MONGO_URI", "")
OWNER_ID = int(os.getenv("OWNER_ID", "0"))
BASE_URL = os.getenv("BASE_URL", "").rstrip("/")   # https://yourapp.onrender.com
BOT_USERNAME = os.getenv("BOT_USERNAME", "")       # without @
APP_SHORT = os.getenv("APP_SHORT", "app")          # Mini App short name from BotFather
PORT = int(os.getenv("PORT", "8080"))

PLATFORMS = ["Pocket FM", "Kuku FM", "Pratilipi FM", "YouTube"]   # edit freely
LANGS = ["Hindi", "English", "Bengali", "Tamil"]                  # edit freely
