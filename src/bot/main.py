# src/bot/main.py (bot mode only)
import os
import asyncio
import logging
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from src.config.settings import settings
from src.services.database import init_db, AsyncSessionLocal
from src.config.config_hot_reload import ConfigHotReloader

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

if not settings.BOT_TOKEN:
    logger.error("? BOT_TOKEN not found!")
    exit(1)

bot = Bot(token=settings.BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# Global Hot Reloader instance
hot_reloader = None

async def on_startup(bot: Bot):
    global hot_reloader
    await init_db()
    
    # Create a session for the hot reloader
    session = AsyncSessionLocal()
    hot_reloader = ConfigHotReloader(bot, session)
    await hot_reloader.start_listener()
    logger.info("? Config Hot-Reloader started")

from src.handlers import simulation, payments

# ...

async def main():
    dp.include_router(simulation.router)
    dp.include_router(payments.router)
    dp.startup.register(on_startup)
    logger.info("? Telegram Bot started")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())