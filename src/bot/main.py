# src/bot/main.py (bot mode only)
import os
import asyncio
import logging
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher
from aiogram.types import BotCommand, ErrorEvent
from aiogram.fsm.storage.memory import MemoryStorage

from src.config.settings import settings
from src.services.database import init_db, AsyncSessionLocal
from src.config.config_hot_reload import ConfigHotReloader
from src.models.group import Group
from sqlalchemy import select

import logging
from rich.logging import RichHandler

# Configure Rich Logging
logging.basicConfig(
    level="INFO",
    format="%(message)s",
    datefmt="[%X]",
    handlers=[RichHandler(rich_tracebacks=True)]
)
logger = logging.getLogger("rich")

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

from src.handlers import admin, simulation, payments, events, report

# ...

async def main():


# ...

    # Add logging middleware & Auto-Delete
    @dp.update.outer_middleware
    async def rich_logging_middleware(handler, event, data):
        if event.message:
            user = event.message.from_user
            chat = event.message.chat
            logger.info(f"[bold cyan]Command[/] from [bold yellow]{user.full_name}[/] (ID: {user.id}) in [bold magenta]{chat.title or 'Private'}[/] (ID: {chat.id}): [green]{event.message.text}[/]", extra={"markup": True})
            
            # Auto-Delete Logic
            if event.message.text and event.message.text.startswith("/"):
                async with AsyncSessionLocal() as session:
                    stmt = select(Group).where(Group.id == chat.id)
                    result = await session.execute(stmt)
                    group = result.scalar_one_or_none()
                    
                    if group and group.auto_delete_commands:
                        # Schedule delete (don't await to not block handler)
                        asyncio.create_task(delete_later(event.message))

        return await handler(event, data)

    async def delete_later(msg, delay=2):
        await asyncio.sleep(delay)
        try:
            await msg.delete()
        except:
            pass

    # ...
    
    dp.include_router(admin.router)
    dp.include_router(simulation.router)
    dp.include_router(payments.router)
    dp.include_router(events.router)
    dp.include_router(report.router) # New Report Handler
    dp.startup.register(on_startup)

    # Global Error Handler
    @dp.error()
    async def global_error_handler(event: ErrorEvent):
        logger.error(f"[bold red]Exception:[/]", exc_info=event.exception, extra={"markup": True})
        # Optional: Notify admin or send to Sentry
        return True # Suppress exception

    logger.info("? Telegram Bot started")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())