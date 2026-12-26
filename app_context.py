from decimal import getcontext
from pathlib import Path

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from config import API_TOKEN, TG_EMOJIS
from database import init_db
from emoji_engine import EmojiRegistry as GlobalEmojiRegistry

init_db()
getcontext().prec = 50

THE_OWNER = 1234567890
SPECIAL_ADMINS = []
DB_PATH = "database.sqlite3"
MAINTENANCE_STATE_FILE = Path("maintenance_state.json")

bot = Bot(token=API_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher(storage=MemoryStorage())
E = GlobalEmojiRegistry(TG_EMOJIS)

TECH_TIMEOUT = False
