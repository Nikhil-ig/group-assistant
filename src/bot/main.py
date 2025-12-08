# src/bot/main.py
import asyncio
import logging
import time
from contextlib import asynccontextmanager
from typing import AsyncGenerator
import aiohttp
from prometheus_client import start_http_server, Counter, Histogram, Gauge
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.redis import RedisStorage
from aiogram.types import BotCommand
from src.config.settings import settings
from src.services.database import init_db, close_db
from src.services.cache_manager import CacheManager
from src.services.metrics import MetricsCollector
from src.services.rate_limiter import RateLimiter
from src.services.config_hot_reload import ConfigHotReloader
# from src.handlers import admin  # Temporarily disabled - needs MongoDB refactoring
from src.handlers import events, report, payments
from src.utils.startup_checks import perform_startup_checks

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

@asynccontextmanager
async def lifespan(app: any) -> AsyncGenerator[None, None]:
    """FastAPI lifespan context manager for proper startup/shutdown"""
    try:
        # Startup sequence
        logger.info("[bold]🚀 Starting Guardian Bot[/]", extra={"markup": True})
        
        # Perform health checks
        await perform_startup_checks()
        
        # Initialize services
        await init_db()
        cache_manager = CacheManager()
        await cache_manager.initialize()
        
        metrics_collector = MetricsCollector()
        rate_limiter = RateLimiter()
        hot_reloader = ConfigHotReloader()
        
        # Start metrics server
        start_http_server(settings.METRICS_PORT)
        BOT_UPTIME.set(time.time() - bot_manager.start_time)
        logger.info(f"[bold green]📈 Metrics server started on port {settings.METRICS_PORT}[/]", extra={"markup": True})
        
        # Register bot commands
        await bot_manager.bot.set_my_commands([
            BotCommand(command="start", description="Start the bot"),
            BotCommand(command="help", description="Show help"),
            BotCommand(command="settings", description="Bot settings"),
            BotCommand(command="info", description="Group information"),
            BotCommand(command="rules", description="Group rules"),
            BotCommand(command="report", description="Report a message/user"),
            BotCommand(command="dashboard", description="Open web dashboard"),
            BotCommand(command="id", description="Show chat/user ID"),
            BotCommand(command="admin", description="Admin panel")
        ])
        
        # Start background tasks
        asyncio.create_task(hot_reloader.start_listener())
        asyncio.create_task(metrics_collector.collect_metrics())
        
        logger.info("[bold green]✅ Guardian Bot started successfully[/]", extra={"markup": True})
        yield
        
    finally:
        # Shutdown sequence
        logger.info("[bold yellow]🛑 Shutting down Guardian Bot...[/]", extra={"markup": True})
        
        # Graceful shutdown with timeout
        shutdown_tasks = [
            cache_manager.close(),
            bot_manager.close(),
            close_db()
        ]
        
        done, pending = await asyncio.wait(shutdown_tasks, timeout=10.0)
        for task in pending:
            task.cancel()
            
        logger.info("[bold yellow]✅ Guardian Bot shutdown complete[/]", extra={"markup": True})

# Initialize components
bot_manager = BotManager()
storage = RedisStorage.from_url(
    settings.REDIS_URL,
    connection_kwargs={"password": settings.REDIS_PASSWORD or None}
)
dp = Dispatcher(storage=storage)

# Include routers
# dp.include_router(admin.router)  # Temporarily disabled
dp.include_router(events.router)
dp.include_router(report.router)
dp.include_router(payments.router)
# dp.include_router(simulation.router)  # simulation is a service, not a handler

# Global middleware for metrics, logging, and rate limiting
@dp.update.outer_middleware
async def metrics_middleware(handler, event, data):
    """Middleware for metrics collection, logging, and rate limiting"""
    start_time = time.time()
    chat_id = event.chat.id if hasattr(event, 'chat') else None
    user_id = event.from_user.id if hasattr(event, 'from_user') else None
    
    try:
        # Rate limiting check
        rate_limiter = RateLimiter()
        if await rate_limiter.is_rate_limited(user_id):
            logger.warning(f"[bold yellow]⚠️ Rate limit exceeded for user {user_id}[/]", extra={"markup": True})
            return
        
        # Execute handler
        result = await handler(event, data)
        
        # Update metrics
        if hasattr(event, 'message') and event.message.text:
            command = event.message.text.split()[0].lower().strip('/')
            REQUEST_COUNT.labels(command=command).inc()
            
        duration = time.time() - start_time
        REQUEST_DURATION.observe(duration)
        
        if chat_id:
            ACTIVE_USERS.inc()
            
        # Log successful request
        if hasattr(event, 'message') and event.message:
            from_user = getattr(event, 'from_user', None) or getattr(event.message, 'from_user', None)
            user_name = from_user.full_name if from_user else "Unknown"
            logger.debug(
                f"[bold cyan]✅ Processed[/] [green]{event.message.text}[/] from [bold yellow]{user_name}[/] "
                f"(ID: {user_id}) in [bold magenta]{event.chat.title or 'Private'}[/] (ID: {chat_id}) - "
                f"[bold green]{duration:.2f}s[/]",
                extra={"markup": True}
            )
        
        return result
        
    except Exception as e:
        duration = time.time() - start_time
        logger.error(
            f"[bold red]❌ Failed to process update[/]: {str(e)} - [bold yellow]{duration:.2f}s[/]",
            exc_info=True,
            extra={"markup": True}
        )
        raise

async def main():
    """Main entry point for the bot"""
    try:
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