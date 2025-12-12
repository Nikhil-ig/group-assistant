# src/bot/main.py
import asyncio
import logging
import time
from contextlib import asynccontextmanager
from typing import AsyncGenerator
from aiogram.types import Update
import aiohttp
from prometheus_client import start_http_server, Counter, Histogram, Gauge
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.redis import RedisStorage
from aiogram.types import BotCommand
from datetime import datetime, timezone

from src.config.settings import settings
from src.services.database import init_db, close_db
from src.services.metrics import MetricsCollector
from src.services.rate_limiter import RateLimiter
from src.services.config_hot_reload import ConfigHotReloader
from src.handlers import admin, events, report, payments
from src.utils.startup_checks import perform_startup_checks
from src.handlers.events import backfill_admin_data

logger = logging.getLogger("guardian_bot")

# Prometheus metrics
REQUEST_COUNT = Counter('telegram_bot_requests_total', 'Total Bot Requests', ['command'])
REQUEST_DURATION = Histogram('telegram_bot_request_duration_seconds', 'Request Duration')
ACTIVE_USERS = Gauge('telegram_bot_active_users', 'Number of Active Users')
BOT_UPTIME = Gauge('telegram_bot_uptime_seconds', 'Bot Uptime in Seconds')

class BotManager:
    def __init__(self):
        self.start_time = time.time()
        self.bot = Bot(token=settings.BOT_TOKEN)
        self._session = None
    
    @property
    async def session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=30.0),
                connector=aiohttp.TCPConnector(limit=100),
                headers={"User-Agent": "GuardianBot/1.0"}
            )
        return self._session
    
    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()
        await self.bot.session.close()

# Initialize components
bot_manager = BotManager()
storage = RedisStorage.from_url(
    settings.REDIS_URL,
    connection_kwargs={"password": settings.REDIS_PASSWORD or None}
)
dp = Dispatcher(storage=storage)

# Include routers in CORRECT order
dp.include_router(admin.router)   # ADMIN ROUTER FIRST - handles commands
dp.include_router(events.router)  # Events router after - handles messages
dp.include_router(report.router)
dp.include_router(payments.router)

# FIX: Remove the admin status check from middleware to prevent conflicts
# @dp.update.outer_middleware
# async def metrics_middleware(handler, event: Update, data):
#     """Middleware for metrics collection, logging, and rate limiting"""
#     start_time = time.time()
#     # Extract chat and user info
#     chat = None
#     from_user = None
    
#     if event.message:
#         chat = event.message.chat
#         from_user = event.message.from_user
#     elif event.callback_query:
#         chat = event.callback_query.message.chat if event.callback_query.message else None
#         from_user = event.callback_query.from_user
    
#     chat_id = chat.id if chat else None
#     user_id = from_user.id if from_user else None
    
#     try:
#         # Execute the handler FIRST, then do metrics
#         result = await handler(event, data)
        
#         # Then collect metrics
#         command = None
#         if event.message and event.message.text and event.message.text.startswith("/"):
#             command = event.message.text.split()[0].lstrip("/").lower()
#             REQUEST_COUNT.labels(command=command).inc()
            
#         duration = time.time() - start_time
#         REQUEST_DURATION.observe(duration)
        
#         if chat_id:
#             ACTIVE_USERS.inc()
            
#         # Only log successful requests
#         if command:
#             logger.debug(
#                 f"[bold cyan]✅ Processed[/] [green]/{command}[/] from [bold yellow]{from_user.full_name if from_user else 'Unknown'}[/] "
#                 f"in [bold magenta]{chat.title if chat else 'Private'}[/] - "
#                 f"[bold green]{duration:.2f}s[/]",
#                 extra={"markup": True}
#             )
            
#         return result
#     except Exception as e:
#         duration = time.time() - start_time
#         logger.error(
#             f"[bold red]❌ Failed to process update[/]: {str(e)} - [bold yellow]{duration:.2f}s[/]",
#             exc_info=True,
#             extra={"markup": True}
#         )
#         raise

@dp.update.outer_middleware
async def metrics_middleware(handler, event: Update, data):
    """Simplified middleware that only collects metrics"""
    start_time = time.time()
    
    try:
        # Execute handler
        result = await handler(event, data)
        
        # Collect metrics after successful execution
        if hasattr(event, 'message') and event.message and event.message.text and event.message.text.startswith("/"):
            command = event.message.text.split()[0].lstrip("/").lower()
            REQUEST_COUNT.labels(command=command).inc()
            
        duration = time.time() - start_time
        REQUEST_DURATION.observe(duration)
        
        return result
    except Exception as e:
        duration = time.time() - start_time
        logger.error(f"❌ Middleware error: {str(e)} - {duration:.2f}s", exc_info=True)
        raise


async def main():
    """Main entry point for the bot with proper startup sequence"""
    try:
        # Initialize database
        await init_db()
        logger.info("[bold green]✅ Database initialized[/]", extra={"markup": True})
        
        # Get all groups and backfill admin data
        from src.services.database import _db
        if _db is not None:
            try:
                # Get all groups from database
                groups_cursor = _db.groups.find({}, {"group_id": 1})
                groups = await groups_cursor.to_list(length=1000)
                logger.info(f"[bold blue]Starting admin backfill for {len(groups)} groups[/]", extra={"markup": True})
                
                successful_groups = 0
                for group_doc in groups:
                    group_id = group_doc["group_id"]
                    try:
                        # Check if bot is still a member of the group
                        chat = await bot_manager.bot.get_chat(group_id)
                        logger.debug(f"[bold blue]Processing group {group_id}: {chat.title}[/]", extra={"markup": True})
                        
                        # Backfill admin data
                        count = await backfill_admin_data(group_id, bot_manager.bot)
                        if count > 0:
                            successful_groups += 1
                            
                        # Small delay to avoid rate limiting
                        await asyncio.sleep(0.5)
                    except TelegramAPIError as e:
                        if "bot was kicked" in str(e).lower() or "not found" in str(e).lower():
                            logger.warning(f"[bold yellow]Skipping group {group_id} - bot was removed[/]", extra={"markup": True})
                        else:
                            logger.error(f"[bold red]Error processing group {group_id}[/]: {e}", exc_info=True, extra={"markup": True})
                    except Exception as e:
                        logger.error(f"[bold red]Error backfilling admins for group {group_id}[/]: {e}", exc_info=True, extra={"markup": True})
                
                logger.info(
                    f"[bold green]✅ Admin backfill completed[/]: "
                    f"[bold blue]{successful_groups}/{len(groups)}[/] groups processed successfully",
                    extra={"markup": True}
                )
            except Exception as e:
                logger.error(f"[bold red]Error during startup admin backfill[/]: {e}", exc_info=True, extra={"markup": True})
        
        # Start polling
        logger.info("[bold green]🚀 Starting bot polling[/]", extra={"markup": True})
        await dp.start_polling(
            bot_manager.bot,
            allowed_updates=dp.resolve_used_update_types(),
            handle_signals=True,
            close_bot_session=False
        )
    except (KeyboardInterrupt, SystemExit):
        logger.info("[bold yellow]🛑 Bot stopped by user[/]", extra={"markup": True})
    except Exception as e:
        logger.critical(f"[bold red]🔥 Critical bot failure[/]: {str(e)}", exc_info=True, extra={"markup": True})
        raise

if __name__ == "__main__":
    asyncio.run(main())