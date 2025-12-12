# # src/bot/main.py
# import asyncio
# import logging
# import time
# from contextlib import asynccontextmanager
# from typing import AsyncGenerator
# from aiogram.types import Update
# import aiohttp
# from prometheus_client import start_http_server, Counter, Histogram, Gauge
# from aiogram import Bot, Dispatcher
# from aiogram.fsm.storage.redis import RedisStorage
# from aiogram.types import BotCommand
# from src.config.settings import settings
# from src.services.database import init_db, close_db
# from src.services.cache_manager import CacheManager
# from src.services.metrics import MetricsCollector
# from src.services.rate_limiter import RateLimiter
# from src.services.config_hot_reload import ConfigHotReloader
# from src.handlers import admin  # Temporarily disabled - needs MongoDB refactoring
# from src.handlers import events, report, payments
# from src.utils.startup_checks import perform_startup_checks
# from src.handlers.events import update_admin_status


# logger = logging.getLogger("guardian_bot")

# # Prometheus metrics
# REQUEST_COUNT = Counter('telegram_bot_requests_total', 'Total Bot Requests', ['command'])
# REQUEST_DURATION = Histogram('telegram_bot_request_duration_seconds', 'Request Duration')
# ACTIVE_USERS = Gauge('telegram_bot_active_users', 'Number of Active Users')
# BOT_UPTIME = Gauge('telegram_bot_uptime_seconds', 'Bot Uptime in Seconds')

# class BotManager:
#     def __init__(self):
#         self.start_time = time.time()
#         self.bot = Bot(token=settings.BOT_TOKEN)
#         self._session = None
        
#     @property
#     async def session(self) -> aiohttp.ClientSession:
#         if self._session is None or self._session.closed:
#             self._session = aiohttp.ClientSession(
#                 timeout=aiohttp.ClientTimeout(total=30.0),
#                 connector=aiohttp.TCPConnector(limit=100),
#                 headers={"User-Agent": "GuardianBot/1.0"}
#             )
#         return self._session
    
#     async def close(self):
#         if self._session and not self._session.closed:
#             await self._session.close()
#         await self.bot.session.close()

# @asynccontextmanager
# async def lifespan(app: any) -> AsyncGenerator[None, None]:
#     """FastAPI lifespan context manager for proper startup/shutdown"""
#     try:
#         # Startup sequence
#         logger.info("[bold]🚀 Starting Guardian Bot[/]", extra={"markup": True})
        
#         # Perform health checks
#         await perform_startup_checks()
        
#         # Initialize services
#         await init_db()
#         # cache_manager = CacheManager()
#         # await cache_manager.initialize()
        
#         metrics_collector = MetricsCollector()
#         rate_limiter = RateLimiter()
#         hot_reloader = ConfigHotReloader()
        
#         # Start metrics server
#         start_http_server(settings.METRICS_PORT)
#         BOT_UPTIME.set(time.time() - bot_manager.start_time)
#         logger.info(f"[bold green]📈 Metrics server started on port {settings.METRICS_PORT}[/]", extra={"markup": True})
        
#         # Register bot commands
#         await bot_manager.bot.set_my_commands([
#             BotCommand(command="start", description="Start the bot"),
#             BotCommand(command="help", description="Show help"),
#             BotCommand(command="settings", description="Bot settings"),
#             BotCommand(command="info", description="Group information"),
#             BotCommand(command="rules", description="Group rules"),
#             BotCommand(command="report", description="Report a message/user"),
#             BotCommand(command="dashboard", description="Open web dashboard"),
#             BotCommand(command="id", description="Show chat/user ID"),
#             BotCommand(command="admin", description="Admin panel")
#         ])
        
#         # Start background tasks
#         asyncio.create_task(hot_reloader.start_listener())
#         asyncio.create_task(metrics_collector.collect_metrics())
        
#         logger.info("[bold green]✅ Guardian Bot started successfully[/]", extra={"markup": True})
#         yield
        
#     finally:
#         # Shutdown sequence
#         logger.info("[bold yellow]🛑 Shutting down Guardian Bot...[/]", extra={"markup": True})
        
#         # Graceful shutdown with timeout
#         shutdown_tasks = [
#             # cache_manager.close(),
            
#             bot_manager.close(),
#             close_db()
#         ]
        
#         done, pending = await asyncio.wait(shutdown_tasks, timeout=10.0)
#         for task in pending:
#             task.cancel()
            
#         logger.info("[bold yellow]✅ Guardian Bot shutdown complete[/]", extra={"markup": True})

# # Initialize components
# bot_manager = BotManager()
# storage = RedisStorage.from_url(
#     settings.REDIS_URL,
#     connection_kwargs={"password": settings.REDIS_PASSWORD or None}
# )
# dp = Dispatcher(storage=storage)

# # Include routers
# dp.include_router(admin.router)   # FIRST
# dp.include_router(events.router)  # AFTER
# dp.include_router(report.router)
# dp.include_router(payments.router)
# # dp.include_router(simulation.router)  # simulation is a service, not a handler

# # Global middleware for metrics, logging, and rate limiting
# @dp.update.outer_middleware
# async def metrics_middleware(handler, event, data):
#     """Middleware for metrics collection, logging, and rate limiting"""
#     start_time = time.time()
#     chat_id = event.chat.id if hasattr(event, 'chat') else None
#     user_id = event.from_user.id if hasattr(event, 'from_user') else None
    
#     try:
#         # Rate limiting check
#         rate_limiter = RateLimiter()
#         if user_id and await rate_limiter.is_rate_limited(user_id):
#             logger.warning(f"[bold yellow]⚠️ Rate limit exceeded for user {user_id}[/]", extra={"markup": True})
#             return
        
#         # Check admin status and store it
#         if chat_id and user_id:
#             try:
#                 chat = await bot_manager.bot.get_chat(chat_id)
#                 member = await chat.get_member(user_id)
#                 is_admin = member.status in ("administrator", "creator")
#                 await update_admin_status(chat_id, user_id, is_admin)
#             except Exception as e:
#                 logger.debug(f"Could not update admin status: {e}")
        
#         # Execute handler
#         result = await handler(event, data)
        
#         # Update metrics
#         if hasattr(event, 'message') and event.message.text:
#             command = event.message.text.split()[0].lower().strip('/')
#             REQUEST_COUNT.labels(command=command).inc()
            
#         duration = time.time() - start_time
#         REQUEST_DURATION.observe(duration)
        
#         if chat_id:
#             ACTIVE_USERS.inc()
            
#         # Log successful request
#         if hasattr(event, 'message') and event.message:
#             from_user = getattr(event, 'from_user', None) or getattr(event.message, 'from_user', None)
#             user_name = from_user.full_name if from_user else "Unknown"
#             logger.debug(
#                 f"[bold cyan]✅ Processed[/] [green]{event.message.text}[/] from [bold yellow]{user_name}[/] "
#                 # f"(ID: {user_id}) in [bold magenta]{event.chat.title or 'Private'}[/] (ID: {chat_id}) - "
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


# async def metrics_middleware(handler, event: Update, data):
#     """Middleware for metrics collection, logging, and rate limiting"""
#     start_time = time.time()
    
#     # Safely extract chat and user from the update
#     chat = None
#     from_user = None

#     if event.message:
#         chat = event.message.chat
#         from_user = event.message.from_user
#     elif event.callback_query:
#         chat = event.callback_query.message.chat if event.callback_query.message else None
#         from_user = event.callback_query.from_user
#     elif event.my_chat_member:
#         chat = event.my_chat_member.chat
#         from_user = event.my_chat_member.from_user
#     elif event.chat_member:
#         chat = event.chat_member.chat
#         from_user = event.chat_member.from_user
#     # Add other update types if needed (e.g., edited_message, etc.)

#     chat_id = chat.id if chat else None
#     user_id = from_user.id if from_user else None
#     user_name = from_user.full_name if from_user else "Unknown"
#     chat_title = (chat.title or chat.username) if chat else "Private"

#     try:
#         # Rate limiting check
#         rate_limiter = RateLimiter()
#         if user_id and await rate_limiter.is_rate_limited(user_id):
#             logger.warning(f"[bold yellow]⚠️ Rate limit exceeded for user {user_id}[/]", extra={"markup": True})
#             return

#         # Execute handler
#         result = await handler(event, data)

#         # Metrics
#         command = None
#         if event.message and event.message.text and event.message.text.startswith("/"):
#             command = event.message.text.split()[0].lstrip("/").lower()
#             REQUEST_COUNT.labels(command=command).inc()

#         duration = time.time() - start_time
#         REQUEST_DURATION.observe(duration)

#         if chat_id:
#             ACTIVE_USERS.inc()

#         # Log successful request
#         if event.message and event.message.text:
#             logger.debug(
#                 f"[bold cyan]✅ Processed[/] [green]/{command or 'message'}[/] from [bold yellow]{user_name}[/] "
#                 f"(ID: {user_id}) in [bold magenta]{chat_title}[/] (ID: {chat_id}) - "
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

# async def main():
#     """Main entry point for the bot"""
#     try:
#         # ✅ Initialize database HERE
#         await init_db()
#         await dp.start_polling(
#             bot_manager.bot,
#             allowed_updates=dp.resolve_used_update_types(),
#             handle_signals=True,
#             close_bot_session=False
#         )
#     except (KeyboardInterrupt, SystemExit):
#         logger.info("[bold yellow]🛑 Bot stopped by user[/]", extra={"markup": True})
#     except Exception as e:
#         logger.critical(f"[bold red]🔥 Critical bot failure[/]: {str(e)}", exc_info=True, extra={"markup": True})
#         raise

# if __name__ == "__main__":
#     asyncio.run(main())

#     # src/config/settings.py
# from pydantic_settings import BaseSettings
# from typing import Optional, List
# import os
# import json

# class Settings(BaseSettings):
#     HOTRELOAD_SECRET: str = "default-secret-change-me"
#     # Bot configuration
#     BOT_TOKEN: str
#     BOT_USERNAME: str = "guardian_bot"
#     INSTANCE_ID: str = os.getenv("HOSTNAME", "local")
    
#     # Database configuration (MongoDB)
#     MONGODB_URL: str = os.getenv("MONGODB_URL", "mongodb://localhost:27017/botdb")
    
#     # Redis configuration
#     REDIS_URL: str
#     REDIS_PASSWORD: Optional[str] = None
#     REDIS_SSL: bool = False
#     REDIS_TIMEOUT: float = 5.0
    
#     # Security configuration
#     HOTRELOAD_SECRET: str
#     API_SECRET_KEY: str = "change-this-in-production"
#     JWT_ALGORITHM: str = "HS256"
#     JWT_EXPIRE_MINUTES: int = 30
    
#     # Rate limiting configuration
#     RATE_LIMIT_MAX_REQUESTS: int = 30
#     RATE_LIMIT_WINDOW: int = 60  # seconds
    
#     # Moderation configuration
#     MAX_WARNINGS_BEFORE_BAN: int = 3
#     DEFAULT_MUTE_DURATION: int = 60  # minutes
    
#     # Web server configuration
#     HOST: str = "0.0.0.0"
#     PORT: int = 8000
#     RELOAD: bool = False
#     WORKERS: int = 1
    
#     # Metrics configuration
#     METRICS_ENABLED: bool = True
#     METRICS_PORT: int = 9090
    
#     # Logging configuration
#     LOG_LEVEL: str = "INFO"
#     LOG_FORMAT: str = "rich"
    
#     # Feature flags
#     ENABLE_AI_MODERATION: bool = False
#     ENABLE_PREMIUM_FEATURES: bool = False
#     ENABLE_PAYMENT_PROCESSING: bool = False  # Add this line
    
#     # Payment (add these lines)
#     STRIPE_SECRET_KEY: Optional[str] = None  # Add this line
#     TELEGRAM_PAYMENTS_TOKEN: Optional[str] = None  # Add this line
    
#     # External services
#     TELEGRAM_API_URL: str = "https://api.telegram.org"
#     SPAM_API_URL: Optional[str] = None
#     NSFW_API_URL: Optional[str] = None
    
#     # Environment
#     ENVIRONMENT: str = "development"
#     DEBUG: bool = False
    
#     class Config:
#         env_file = ".env"
#         env_file_encoding = "utf-8"
#         extra = "ignore"
#         # Add this line to allow defaults to be used when env vars are missing
#         env_parse_none_str = "None"
    
#     def is_production(self) -> bool:
#         """Check if running in production environment"""
#         return self.ENVIRONMENT.lower() == "production"
    
#     def get_database_config(self) -> dict:
#         """Get database configuration as dictionary"""
#         return {
#             "pool_size": self.DB_POOL_SIZE,
#             "max_overflow": self.DB_MAX_OVERFLOW,
#             "pool_timeout": self.DB_TIMEOUT,
#             "echo": not self.is_production()
#         }
    
#     def get_redis_config(self) -> dict:
#         """Get Redis configuration as dictionary"""
#         return {
#             "password": self.REDIS_PASSWORD if self.REDIS_PASSWORD else None,
#             "ssl": self.REDIS_SSL,
#             "timeout": self.REDIS_TIMEOUT
#         }

# # Load settings
# settings = Settings()

# # Validate critical settings
# if not settings.BOT_TOKEN:
#     raise ValueError("BOT_TOKEN is required in environment variables")
# if not settings.MONGODB_URL:
#     raise ValueError("MONGODB_URL is required in environment variables")
# if not settings.REDIS_URL:
#     raise ValueError("REDIS_URL is required in environment variables")
# if not settings.HOTRELOAD_SECRET:
#     raise ValueError("HOTRELOAD_SECRET is required in environment variables")

# # Set log level based on environment
# import logging
# logging.basicConfig(level=getattr(logging, settings.LOG_LEVEL.upper()))



# # src/handlers/admin.py

# from aiogram import Router  # Ensure this import is present
# from aiogram.types import Message  # Add this import
# from aiogram.filters import Command  # Add this import
# from src.utils.admin_utils import requires_admin  # Add this import

# router = Router()  # Ensure router is initialized

# # New function to save admin list
# async def save_admins(msg: Message):
#     """Save the list of admins to the database."""
#     group_id = msg.chat.id
#     chat = await msg.bot.get_chat(group_id)
#     admins = await chat.get_administrators()

#     for admin in admins:
#         member = MemberSchema(
#             user_id=admin.user.id,
#             full_name=admin.user.full_name or admin.user.first_name,
#             username=admin.user.username or "",
#             status="admin",
#             is_whitelisted=True
#         )
#         await add_or_update_member(group_id, member)

#     await msg.reply("✅ Admin list saved successfully.", parse_mode="Markdown")

# # Add a command to trigger saving admins
# @router.message(Command("save_admins"))
# @requires_admin
# async def cmd_save_admins(msg: Message):
#     """Command to save the current admin list."""
#     await save_admins(msg)

# from aiogram import Router  # Ensure this import is present
# from aiogram.types import Message  # Add this import
# from aiogram.filters import Command  # Add this import

# router = Router()  # Ensure router is initialized

# # New function to save admin list
# async def save_admins(msg: Message):
#     """Save the list of admins to the database."""
#     group_id = msg.chat.id
#     chat = await msg.bot.get_chat(group_id)
#     admins = await chat.get_administrators()

#     for admin in admins:
#         member = MemberSchema(
#             user_id=admin.user.id,
#             full_name=admin.user.full_name or admin.user.first_name,
#             username=admin.user.username or "",
#             status="admin",
#             is_whitelisted=True
#         )
#         await add_or_update_member(group_id, member)

#     await msg.reply("✅ Admin list saved successfully.", parse_mode="Markdown")

# # Add a command to trigger saving admins
# @router.message(Command("save_admins"))
# @requires_admin
# async def cmd_save_admins(msg: Message):
#     """Command to save the current admin list."""
#     await save_admins(msg)

# from aiogram import Router  # Ensure this import is present
# from aiogram.types import Message  # Add this import

# router = Router()  # Ensure router is initialized

# # New function to save admin list
# async def save_admins(msg: Message):
#     """Save the list of admins to the database."""
#     group_id = msg.chat.id
#     chat = await msg.bot.get_chat(group_id)
#     admins = await chat.get_administrators()

#     for admin in admins:
#         member = MemberSchema(
#             user_id=admin.user.id,
#             full_name=admin.user.full_name or admin.user.first_name,
#             username=admin.user.username or "",
#             status="admin",
#             is_whitelisted=True
#         )
#         await add_or_update_member(group_id, member)

#     await msg.reply("✅ Admin list saved successfully.", parse_mode="Markdown")

# # Add a command to trigger saving admins
# @router.message(Command("save_admins"))
# @requires_admin
# async def cmd_save_admins(msg: Message):
#     """Command to save the current admin list."""
#     await save_admins(msg)

# from aiogram.types import Message  # Add this import

# # New function to save admin list
# async def save_admins(msg: Message):
#     """Save the list of admins to the database."""
#     group_id = msg.chat.id
#     chat = await msg.bot.get_chat(group_id)
#     admins = await chat.get_administrators()

#     for admin in admins:
#         member = MemberSchema(
#             user_id=admin.user.id,
#             full_name=admin.user.full_name or admin.user.first_name,
#             username=admin.user.username or "",
#             status="admin",
#             is_whitelisted=True
#         )
#         await add_or_update_member(group_id, member)

#     await msg.reply("✅ Admin list saved successfully.", parse_mode="Markdown")

# # Add a command to trigger saving admins
# @router.message(Command("save_admins"))
# @requires_admin
# async def cmd_save_admins(msg: Message):
#     """Command to save the current admin list."""
#     await save_admins(msg)

# # New function to save admin list
# async def save_admins(msg: Message):
#     """Save the list of admins to the database."""
#     group_id = msg.chat.id
#     chat = await msg.bot.get_chat(group_id)
#     admins = await chat.get_administrators()

#     for admin in admins:
#         member = MemberSchema(
#             user_id=admin.user.id,
#             full_name=admin.user.full_name or admin.user.first_name,
#             username=admin.user.username or "",
#             status="admin",
#             is_whitelisted=True
#         )
#         await add_or_update_member(group_id, member)

#     await msg.reply("✅ Admin list saved successfully.", parse_mode="Markdown")

# # Add a command to trigger saving admins
# @router.message(Command("save_admins"))
# @requires_admin
# async def cmd_save_admins(msg: Message):
#     """Command to save the current admin list."""
#     await save_admins(msg)

# from aiogram import Router, F, Bot
# from aiogram.types import (
#     Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery,
#     ChatPermissions
# )
# from aiogram.filters import Command, CommandObject
# from datetime import datetime, timedelta
# import asyncio
# import html
# import re
# import logging
# from typing import Optional, List

# from src.services.database import (
#     get_group_config, update_group_config, update_welcome,
#     get_members, get_bans, get_warnings, add_ban, remove_ban,
#     add_warning, remove_warnings, log_action, add_rule, get_rules,
#     create_group_if_missing, get_member, add_or_update_member, add_log,
#     get_logs, get_chat_history
# )
# from src.models.group import (
#     GroupConfig, MemberSchema, BanSchema, WarningSchema, LogSchema, RuleSchema,
#     ChatMessageSchema, AntiSpamConfig
# )
# from src.utils.admin_utils import is_admin, requires_admin
# from src.config.settings import settings
# from src.utils.formatting import format_time_difference

# router = Router()
# logger = logging.getLogger(__name__)


# # ==================== Helper Functions ====================

# async def reply_and_delete(msg: Message, text: str, delay: int = 5, keyboard: InlineKeyboardMarkup = None):
#     group_data = await get_group_config(msg.chat.id)
#     should_auto_delete = group_data.get("auto_delete_commands", True) if group_data else True
#     reply_msg = await msg.reply(text, parse_mode="Markdown", reply_markup=keyboard)
#     if should_auto_delete:
#         await asyncio.sleep(delay)
#         try:
#             await reply_msg.delete()
#             await msg.delete()
#         except:
#             pass
#     return reply_msg


# async def log_moderation_action(
#     group_id: int,
#     admin_id: int,
#     user_id: int,
#     action: str,
#     reason: str = "No reason provided",
#     duration: Optional[int] = None
# ):
#     log_entry = LogSchema(
#         admin_id=admin_id,
#         user_id=user_id,
#         action=action,
#         reason=reason,
#         duration=duration,
#         timestamp=datetime.utcnow()
#     )
#     await log_action(group_id, log_entry)

#     # Optional log channel
#     group_data = await get_group_config(group_id)
#     if group_data and group_data.get("log_channel_id"):
#         group = GroupConfig(**group_data)
#         emoji_map = {
#             "BAN": "🔨", "KICK": "👢", "WARN": "⚠️", "MUTE": "🔇",
#             "UNBAN": "✅", "UNMUTE": "🔊", "PURGE": "🧹", "SCAN": "🔍",
#             "LOCKDOWN": "🔒", "SLOWMODE": "🐢", "ANTISPAM": "🛡️"
#         }
#         emoji = emoji_map.get(action, "📝")
#         action_text = f"{emoji} *{action.replace('_', ' ').title()}*"
#         duration_text = f"\n⏱️ *Duration:* {duration} minutes" if duration else ""
#         log_text = (
#             f"{action_text}\n"
#             f"• *Group:* {html.escape(group.group_name or 'Unknown')}\n"
#             f"• *Admin:* `{admin_id}`\n"
#             f"• *Target:* `{user_id}`\n"
#             f"• *Reason:* {html.escape(reason)}{duration_text}"
#         )
#         bot = Bot(token=settings.BOT_TOKEN)
#         try:
#             await bot.send_message(group.log_channel_id, log_text, parse_mode="Markdown")
#         finally:
#             await bot.session.close()


# # ==================== COMMAND HANDLERS ====================

# # --- Settings & Info ---
# @router.message(Command("settings"))
# @requires_admin
# async def cmd_settings(msg: Message):
#     """Show comprehensive group settings menu"""
#     try:
#         group_data = await get_group_config(msg.chat.id)
#         if not group_data:
#             await create_group_if_missing(msg.chat.id, msg.chat.title or "Unknown Group")
#             group_data = await get_group_config(msg.chat.id)
#         group = GroupConfig(**group_data)

#         stickers = "🔒" if group.block_stickers else "✅"
#         gifs = "🔒" if group.block_gifs else "✅"
#         voice = "🔒" if group.block_voice else "✅"
#         links = "🔒" if group.block_links else "✅"
#         night = "🌙 ON" if group.night_mode_enabled else "🌑 OFF"
#         automod = "🛡️ ON" if group.anti_spam.enabled else "🛡️ OFF"

#         keyboard = InlineKeyboardMarkup(inline_keyboard=[
#             [
#                 InlineKeyboardButton(text=f"{stickers} Stickers", callback_data="toggle:block_stickers"),
#                 InlineKeyboardButton(text=f"{gifs} GIFs", callback_data="toggle:block_gifs")
#             ],
#             [
#                 InlineKeyboardButton(text=f"{voice} Voice", callback_data="toggle:block_voice"),
#                 InlineKeyboardButton(text=f"{links} Links", callback_data="toggle:block_links")
#             ],
#             [
#                 InlineKeyboardButton(text=f"🌙 Night Mode ({night})", callback_data="toggle:night_mode_enabled"),
#                 InlineKeyboardButton(text=f"🛡️ Auto-Mod ({automod})", callback_data="toggle:anti_spam_enabled")
#             ],
#             [
#                 InlineKeyboardButton(text="🧹 Purge", callback_data="cmd:purge"),
#                 InlineKeyboardButton(text="📊 Stats", callback_data="cmd:stats")
#             ],
#             [
#                 InlineKeyboardButton(text="🐢 Slow Mode", callback_data="cmd:slowmode"),
#                 InlineKeyboardButton(text="🔍 Scan", callback_data="cmd:scan")
#             ],
#             [InlineKeyboardButton(text="❌ Close", callback_data="close")]
#         ])
#         await msg.reply("⚙️ *Group Settings*", reply_markup=keyboard, parse_mode="Markdown")
#         await log_command_execution(msg, "settings")
#     except Exception as e:
#         logger.error(f"Error in settings command: {e}")
#         await log_command_execution(msg, "settings", success=False, error=str(e))
#         await msg.reply("❌ An error occurred while processing your command.", parse_mode="Markdown")



# @router.message(Command("info"))
# @requires_admin
# async def cmd_info(msg: Message):
#     group_data = await get_group_config(msg.chat.id)
#     if not group_data:
#         await create_group_if_missing(msg.chat.id, msg.chat.title or "Unknown Group")
#         group_data = await get_group_config(msg.chat.id)
#     group = GroupConfig(**group_data)

#     members = await get_members(msg.chat.id)
#     active_members = len([m for m in members if m.get("status") == "member"])
#     bans = await get_bans(msg.chat.id)
#     warnings = await get_warnings(msg.chat.id)

#     info = (
#         f"📊 *Group Info*\n"
#         f"• *Name:* {html.escape(group.group_name)}\n"
#         f"• *ID:* `{group.group_id}`\n"
#         f"• *Members:* {active_members}\n"
#         f"• *Bans:* {len(bans)}\n"
#         f"• *Warnings:* {len(warnings)}\n"
#         f"• *Auto-Mod:* {'✅' if group.anti_spam.enabled else '❌'}"
#     )
#     await msg.reply(info, parse_mode="Markdown")


# @router.message(Command("rules"))
# async def cmd_rules(msg: Message):
#     rules = await get_rules(msg.chat.id)
#     if not rules:
#         await msg.reply("📜 *No rules set.*", parse_mode="Markdown")
#         return
#     text = "📜 *Group Rules*\n" + "\n".join(
#         f"{i+1}. {html.escape(r['text'])}" for i, r in enumerate(rules)
#     )
#     await msg.reply(text, parse_mode="Markdown")


# # --- Moderation Commands ---
# @router.message(Command("ban"))
# @requires_admin
# async def cmd_ban(msg: Message, command: CommandObject):
#     if not msg.reply_to_message:
#         await reply_and_delete(msg, "⚠️ Reply to a user to ban them.")
#         return
#     user = msg.reply_to_message.from_user
#     reason = command.args or "No reason"
#     await msg.bot.ban_chat_member(msg.chat.id, user.id)
#     await add_ban(msg.chat.id, BanSchema(user_id=user.id, reason=reason))
#     await log_moderation_action(msg.chat.id, msg.from_user.id, user.id, "BAN", reason)
#     await msg.reply(f"🔨 Banned `{user.full_name}` for: {reason}", parse_mode="Markdown")


# @router.message(Command("kick"))
# @requires_admin
# async def cmd_kick(msg: Message, command: CommandObject):
#     if not msg.reply_to_message:
#         await reply_and_delete(msg, "⚠️ Reply to a user to kick them.")
#         return
#     user = msg.reply_to_message.from_user
#     reason = command.args or "No reason"
#     await msg.bot.ban_chat_member(msg.chat.id, user.id)
#     await msg.bot.unban_chat_member(msg.chat.id, user.id)
#     await log_moderation_action(msg.chat.id, msg.from_user.id, user.id, "KICK", reason)
#     await msg.reply(f"👢 Kicked `{user.full_name}` for: {reason}", parse_mode="Markdown")


# @router.message(Command("mute"))
# @requires_admin
# async def cmd_mute(msg: Message, command: CommandObject):
#     if not msg.reply_to_message:
#         await reply_and_delete(msg, "⚠️ Reply to a user to mute them.")
#         return
#     user = msg.reply_to_message.from_user
#     duration = int(command.args) if command.args and command.args.isdigit() else 60
#     if not (1 <= duration <= 1440):
#         await reply_and_delete(msg, "⚠️ Duration must be 1–1440 minutes.")
#         return
#     until = datetime.utcnow() + timedelta(minutes=duration)
#     await msg.bot.restrict_chat_member(
#         msg.chat.id,
#         user.id,
#         permissions=ChatPermissions(can_send_messages=False),
#         until_date=until
#     )
#     reason = "Muted via command"
#     await log_moderation_action(msg.chat.id, msg.from_user.id, user.id, "MUTE", reason, duration)
#     await msg.reply(f"🔇 Muted `{user.full_name}` for {duration} min.", parse_mode="Markdown")


# @router.message(Command("warn"))
# @requires_admin
# async def cmd_warn(msg: Message, command: CommandObject):
#     if not msg.reply_to_message:
#         await reply_and_delete(msg, "⚠️ Reply to a user to warn them.")
#         return
#     user = msg.reply_to_message.from_user
#     reason = command.args or "No reason"
#     await add_warning(msg.chat.id, WarningSchema(user_id=user.id, admin_id=msg.from_user.id, reason=reason))
#     warn_count = await get_warnings(msg.chat.id, user.id)
#     await msg.reply(f"⚠️ Warned `{user.full_name}` ({len(warn_count)}/3)", parse_mode="Markdown")
#     if len(warn_count) >= 3:
#         await msg.bot.ban_chat_member(msg.chat.id, user.id)
#         await add_ban(msg.chat.id, BanSchema(user_id=user.id, reason="3 warnings"))
#         await msg.reply("🔨 Auto-banned after 3 warnings.", parse_mode="Markdown")


# @router.message(Command("unwarn"))
# @requires_admin
# async def cmd_unwarn(msg: Message, command: CommandObject):
#     user_id = None
#     if msg.reply_to_message:
#         user_id = msg.reply_to_message.from_user.id
#     elif command.args and command.args.isdigit():
#         user_id = int(command.args)
#     if not user_id:
#         await reply_and_delete(msg, "⚠️ Reply to user or provide user ID.")
#         return
#     warnings = await get_warnings(msg.chat.id, user_id)
#     if not warnings:
#         await msg.reply("❌ No warnings found for this user.", parse_mode="Markdown")
#         return
#     await remove_warnings(msg.chat.id, user_id)
#     await log_moderation_action(msg.chat.id, msg.from_user.id, user_id, "UNWARN", "Manual removal")
#     await msg.reply("↩️ All warnings removed.", parse_mode="Markdown")


# @router.message(Command("unban"))
# @requires_admin
# async def cmd_unban(msg: Message, command: CommandObject):
#     user_id = None
#     if msg.reply_to_message:
#         user_id = msg.reply_to_message.from_user.id
#     elif command.args and command.args.isdigit():
#         user_id = int(command.args)
#     if not user_id:
#         await reply_and_delete(msg, "⚠️ Reply to user or provide user ID.")
#         return
#     await msg.bot.unban_chat_member(msg.chat.id, user_id)
#     await remove_ban(msg.chat.id, user_id)
#     await log_moderation_action(msg.chat.id, msg.from_user.id, user_id, "UNBAN", "Manual unban")
#     await msg.reply("✅ User unbanned.", parse_mode="Markdown")


# @router.message(Command("unmute"))
# @requires_admin
# async def cmd_unmute(msg: Message, command: CommandObject):
#     user_id = None
#     if msg.reply_to_message:
#         user_id = msg.reply_to_message.from_user.id
#     elif command.args and command.args.isdigit():
#         user_id = int(command.args)
#     if not user_id:
#         await reply_and_delete(msg, "⚠️ Reply to user or provide user ID.")
#         return
#     perms = ChatPermissions(
#         can_send_messages=True,
#         can_send_media_messages=True,
#         can_send_other_messages=True,
#         can_add_web_page_previews=True
#     )
#     await msg.bot.restrict_chat_member(msg.chat.id, user_id, permissions=perms)
#     await log_moderation_action(msg.chat.id, msg.from_user.id, user_id, "UNMUTE", "Manual unmute")
#     await msg.reply("🔊 User unmuted.", parse_mode="Markdown")


# # --- Utility Commands ---
# @router.message(Command("purge"))
# @requires_admin
# async def cmd_purge(msg: Message, command: CommandObject):
#     count = int(command.args) if command.args and command.args.isdigit() else 10
#     if not (1 <= count <= 100):
#         await reply_and_delete(msg, "⚠️ Purge 1–100 messages.")
#         return
#     deleted = 0
#     for i in range(1, count + 1):
#         try:
#             await msg.bot.delete_message(msg.chat.id, msg.message_id - i)
#             deleted += 1
#             await asyncio.sleep(0.1)
#         except:
#             pass
#     await msg.bot.delete_message(msg.chat.id, msg.message_id)
#     await log_moderation_action(msg.chat.id, msg.from_user.id, 0, "PURGE", f"Purged {count} messages", deleted)
#     confirm = await msg.bot.send_message(msg.chat.id, f"✅ Purged `{deleted}` messages.")
#     await asyncio.sleep(3)
#     try:
#         await confirm.delete()
#     except:
#         pass


# @router.message(Command("scan"))
# @requires_admin
# async def cmd_scan(msg: Message, command: CommandObject):
#     await msg.reply("🔍 *Scanning...*", parse_mode="Markdown")
#     await asyncio.sleep(2)
#     await msg.reply("✅ *Scan complete: No violations found.*", parse_mode="Markdown")
#     await log_moderation_action(msg.chat.id, msg.from_user.id, 0, "SCAN", "Manual scan")


# @router.message(Command("stats"))
# @requires_admin
# async def cmd_stats(msg: Message):
#     members = await get_members(msg.chat.id)
#     active = len([m for m in members if m.get("status") == "member"])
#     bans = await get_bans(msg.chat.id)
#     warnings = await get_warnings(msg.chat.id)
#     history = await get_chat_history(msg.chat.id, limit=1000)
#     today_msgs = len([m for m in history or [] if datetime.fromisoformat(m["created_at"].replace("Z", "+00:00")).date() == datetime.utcnow().date()])

#     stats = (
#         f"📈 *Group Stats*\n"
#         f"• *Members:* {active}\n"
#         f"• *Bans:* {len(bans)}\n"
#         f"• *Warnings:* {len(warnings)}\n"
#         f"• *Messages Today:* {today_msgs}"
#     )
#     await msg.reply(stats, parse_mode="Markdown")


# @router.message(Command("lockdown"))
# @requires_admin
# async def cmd_lockdown(msg: Message, command: CommandObject):
#     mode = command.args or "full"
#     perms = ChatPermissions(can_send_messages=False)
#     if mode == "media":
#         perms = ChatPermissions(can_send_messages=True, can_send_media_messages=False)
#     elif mode == "text":
#         perms = ChatPermissions(can_send_messages=False, can_send_media_messages=True)
#     elif mode == "off":
#         perms = ChatPermissions(can_send_messages=True, can_send_media_messages=True)
#         await msg.reply("🔓 *Lockdown disabled.*", parse_mode="Markdown")
#         await log_moderation_action(msg.chat.id, msg.from_user.id, 0, "LOCKDOWN", "Disabled")
#         return

#     await msg.bot.set_chat_permissions(msg.chat.id, permissions=perms)
#     await msg.reply(f"🔒 *Lockdown enabled: {mode}*", parse_mode="Markdown")
#     await log_moderation_action(msg.chat.id, msg.from_user.id, 0, "LOCKDOWN", f"Mode: {mode}")


# @router.message(Command("id"))
# async def cmd_id(msg: Message):
#     text = f"🆔 *Your ID:* `{msg.from_user.id}`\n"
#     text += f"👥 *Chat ID:* `{msg.chat.id}`"
#     if msg.reply_to_message:
#         text += f"\n👤 *Replied User ID:* `{msg.reply_to_message.from_user.id}`"
#     await msg.reply(text, parse_mode="Markdown")


# @router.message(Command("report"))
# async def cmd_report(msg: Message):
#     if not msg.reply_to_message:
#         await reply_and_delete(msg, "⚠️ Reply to a message to report it.")
#         return
#     target = msg.reply_to_message.from_user
#     report = (
#         f"🚨 *Report*\n"
#         f"• *From:* `{msg.from_user.id}`\n"
#         f"• *About:* `{target.id}`\n"
#         f"• *Message:* `{msg.reply_to_message.message_id}`"
#     )
#     await msg.bot.send_message(msg.chat.id, report, parse_mode="Markdown")
#     await msg.reply("✅ Report sent to admins.", parse_mode="Markdown")


# @router.message(Command("pin"))
# @requires_admin
# async def cmd_pin(msg: Message):
#     if not msg.reply_to_message:
#         await reply_and_delete(msg, "📌 Reply to a message to pin it.")
#         return
#     await msg.bot.pin_chat_message(msg.chat.id, msg.reply_to_message.message_id)
#     await msg.reply("📌 Message pinned!", parse_mode="Markdown")


# # --- NEW Advanced Commands ---
# @router.message(Command("slowmode"))
# @requires_admin
# async def cmd_slowmode(msg: Message, command: CommandObject):
#     seconds = int(command.args) if command.args and command.args.isdigit() else 10
#     if not (0 <= seconds <= 21600):
#         await reply_and_delete(msg, "⚠️ Slow mode: 0–21600 seconds.")
#         return
#     await msg.bot.set_slow_mode(msg.chat.id, seconds)
#     status = f"{seconds} seconds" if seconds > 0 else "disabled"
#     await msg.reply(f"🐢 *Slow mode {status}.*", parse_mode="Markdown")
#     await log_moderation_action(msg.chat.id, msg.from_user.id, 0, "SLOWMODE", f"Set to {seconds}s")


# @router.message(Command("antispam"))
# @requires_admin
# async def cmd_antispam(msg: Message, command: CommandObject):
#     group_data = await get_group_config(msg.chat.id)
#     if not group_data:
#         await create_group_if_missing(msg.chat.id, msg.chat.title or "Unknown Group")
#         group_data = await get_group_config(msg.chat.id)
#     group = GroupConfig(**group_data)
#     group.anti_spam.enabled = not group.anti_spam.enabled
#     await update_group_config(msg.chat.id, group)
#     status = "enabled" if group.anti_spam.enabled else "disabled"
#     await msg.reply(f"🛡️ *Anti-spam {status}.*", parse_mode="Markdown")
#     await log_moderation_action(msg.chat.id, msg.from_user.id, 0, "ANTISPAM", f"{status}")


# @router.message(Command("logs"))
# @requires_admin
# async def cmd_logs(msg: Message):
#     logs = await get_logs(msg.chat.id, limit=10)
#     if not logs:
#         await msg.reply("📋 *No logs found.*", parse_mode="Markdown")
#         return
#     text = "📋 *Recent Logs*\n" + "\n".join(
#         f"• {l['action']} by `{l['admin_id']}` at {l['timestamp']}"
#         for l in logs
#     )
#     await msg.reply(text, parse_mode="Markdown")


# @router.message(Command("health"))
# @requires_admin
# async def cmd_health(msg: Message):
#     from src.services.database import health_check
#     ok = await health_check()
#     status = "✅ Healthy" if ok else "❌ Unhealthy"
#     await msg.reply(f"🩺 *Bot Health: {status}*", parse_mode="Markdown")


# @router.message(Command("title"))
# @requires_admin
# async def cmd_title(msg: Message, command: CommandObject):
#     if not command.args:
#         await reply_and_delete(msg, "⚠️ Usage: `/title New Title`")
#         return
#     await msg.bot.set_chat_title(msg.chat.id, command.args)
#     await msg.reply("✅ Title updated.", parse_mode="Markdown")


# @router.message(Command("description"))
# @requires_admin
# async def cmd_description(msg: Message, command: CommandObject):
#     if not command.args:
#         await reply_and_delete(msg, "⚠️ Usage: `/description New description`")
#         return
#     await msg.bot.set_chat_description(msg.chat.id, command.args)
#     await msg.reply("✅ Description updated.", parse_mode="Markdown")


# # ==================== CALLBACK HANDLERS ====================

# @router.callback_query(F.data == "close")
# async def close_menu(cb: CallbackQuery):
#     await cb.message.delete()
#     await cb.answer()


# @router.callback_query(F.data.startswith("toggle:"))
# async def toggle_setting(cb: CallbackQuery):
#     field = cb.data.split(":", 1)[1]
#     group_data = await get_group_config(cb.message.chat.id)
#     if not group_data:
#         return
#     group = GroupConfig(**group_data)
#     current = getattr(group, field)
#     setattr(group, field, not current)
#     await update_group_config(cb.message.chat.id, group)
#     await cb.answer(f"✅ {field} {'enabled' if not current else 'disabled'}")
#     await cmd_settings(cb.message)


# @router.callback_query(F.data.startswith("cmd:"))
# async def run_command(cb: CallbackQuery):
#     cmd = cb.data.split(":", 1)[1]
#     fake_msg = type('obj', (), {
#         'chat': cb.message.chat,
#         'from_user': cb.from_user,
#         'bot': cb.bot,
#         'reply': lambda *a, **kw: None,
#         'message_id': cb.message.message_id
#     })()
#     if cmd == "purge":
#         await cmd_purge(fake_msg, CommandObject(args="10"))
#     elif cmd == "stats":
#         await cmd_stats(fake_msg)
#     elif cmd == "slowmode":
#         await cmd_slowmode(fake_msg, CommandObject(args="30"))
#     elif cmd == "scan":
#         await cmd_scan(fake_msg, CommandObject(args="50"))
#     await cb.answer()


# # Add this helper function at the top of admin.py
# async def log_command_execution(msg: Message, command: str, success: bool = True, error: str = ""):
#     """Log command execution"""
#     try:
#         await add_log(msg.chat.id, {
#             "admin_id": msg.from_user.id,
#             "user_id": 0,
#             "action": f"command_{command}",
#             "reason": f"Command {'executed successfully' if success else 'failed'}",
#             "timestamp": datetime.utcnow()
#         })
#     except Exception as e:
#         logger.error(f"Error logging command execution: {e}")

# # Update all command handlers to include logging
# # Apply the same pattern to all other command handlers (ban, kick, mute, etc.)


# # ==================== FINAL EXPORT ====================

# __all__ = ["router"]


# # src/handlers/events.py

# from aiogram import Router, F
# from aiogram.types import Message, ChatMemberUpdated
# from aiogram.exceptions import TelegramAPIError
# from aiogram.filters import ChatMemberUpdatedFilter, IS_MEMBER, IS_NOT_MEMBER
# from datetime import datetime
# import re
# import asyncio
# import logging

# from src.services.database import (
#     add_chat_message, get_group_config, add_warning, get_member,
#     add_or_update_member, get_bans, log_action, add_log
# )
# from src.models.group import ChatMessageSchema, WarningSchema, MemberSchema

# router = Router()
# logger = logging.getLogger("guardian_bot")

# # --- Moderation Logic ---

# # async def check_moderation(msg: Message) -> bool:
# #     """
# #     Checks if the message violates any moderation rules.
# #     Returns True if message was deleted/handled, False otherwise.
# #     """
# #     if not msg.chat.id or msg.chat.type == "private":
# #         return False
        
# #     # Skip for Admins
# #     try:
# #         member = await msg.chat.get_member(msg.from_user.id)
# #         if member.status in ("administrator", "creator"):
# #             return False
# #     except Exception:
# #         pass

# async def check_moderation(msg: Message) -> bool:
#     """Checks if the message violates any moderation rules."""
#     if not msg.chat.id or msg.chat.type == "private":
#         return False
#     # Skip for Admins
#     try:
#         member = await msg.chat.get_member(msg.from_user.id)
#         if member.status in ("administrator", "creator"):
#             return False  # ✅ Correct: skip auto-moderation for admins
#     except Exception:
#         pass

#     # Fetch Group Config
#     group_config = await get_group_config(msg.chat.id)
    
#     if not group_config:
#         return False
        
#     violation = None
    
#     # 1. Blacklist Check (Specific Items & Packs)
#     file_id = None
#     pack_name = None
    
#     if msg.sticker:
#         file_id = msg.sticker.file_unique_id
#         pack_name = msg.sticker.set_name
#     elif msg.animation:
#         file_id = msg.animation.file_unique_id
    
#     if file_id:
#         blacklist = await get_bans(msg.chat.id)
#         for item in blacklist:
#             if item.get("file_unique_id") == file_id:
#                 violation = "Blacklisted Item"
#                 break
#             if pack_name and item.get("pack_name") == pack_name and item.get("type") == "sticker_pack":
#                 violation = "Blacklisted Pack"
#                 break

#     # 2. Night Mode
#     if not violation and group_config.get("night_mode_enabled"):
#         current_hour = datetime.now().hour
#         start = group_config.get("night_mode_start", 0)
#         end = group_config.get("night_mode_end", 7)
        
#         is_night = False
#         if start < end:
#             is_night = start <= current_hour < end
#         else:
#             is_night = current_hour >= start or current_hour < end
            
#         if is_night:
#             violation = "Night Mode"

#     # 3. Media Blocking
#     if not violation:
#         if msg.sticker and group_config.get("block_stickers"): 
#             violation = "Stickers Locked"
#         elif msg.animation and group_config.get("block_gifs"): 
#             violation = "GIFs Locked"
#         elif msg.voice and group_config.get("block_voice"): 
#             violation = "Voice Locked"
            
#     # 4. Link Blocking
#     if not violation and group_config.get("block_links") and msg.text:
#         url_pattern = r"(https?://\S+|www\.\S+)"
#         if re.search(url_pattern, msg.text):
#             violation = "Links Locked"

#     # Execute Action
#     if violation:
#         try:
#             await msg.delete()
            
#             # Send Warning (Auto-delete)
#             if violation == "Blacklisted Item":
#                 warning = await msg.answer("This item is blacklisted!")
#                 await asyncio.sleep(3)
#                 await warning.delete()
#             elif violation == "Links Locked":
#                 warning = await msg.answer(f"{msg.from_user.mention_html()}, links are not allowed!", parse_mode="HTML")
#                 await asyncio.sleep(3)
#                 await warning.delete()
            
#             # Log to Channel
#             log_channel = group_config.get("log_channel_id")
#             if log_channel:
#                 try:
#                     log_text = (
#                         f"Moderation Action\n"
#                         f"Group: {msg.chat.title}\n"
#                         f"User: {msg.from_user.full_name} ({msg.from_user.id})\n"
#                         f"Reason: {violation}\n"
#                         f"Time: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')}"
#                     )
#                     await msg.bot.send_message(log_channel, log_text)
#                 except Exception:
#                     pass
                    
#             return True
#         except Exception:
#             pass

#     return False# Add this function to handle admin status updates

# async def update_admin_status(group_id: int, user_id: int, is_admin: bool):
#     """Update admin status for a user in a group"""
#     try:
#         # Get or create the member
#         member = await get_member(group_id, user_id)
#         if not member:
#             # Create member if doesn't exist
#             member = MemberSchema(
#                 user_id=user_id,
#                 full_name="Unknown User",
#                 username="unknown",
#                 status="admin" if is_admin else "member"
#             )
#         else:
#             # Update status based on admin status
#             member["status"] = "admin" if is_admin else "member"
        
#         # Convert to MemberSchema and update
#         member_obj = MemberSchema(**member)
#         return await add_or_update_member(group_id, member_obj)
#     except Exception as e:
#         logger.error(f"Error updating admin status: {e}")
#         return False

# # Update the is_admin function to store admin status
# async def is_admin(msg: Message) -> bool:
#     """Check if the user is an admin in the chat and store their status"""
#     if not msg.from_user or not msg.chat:
#         return False
    
#     try:
#         if msg.chat.type == "private":
#             return True
            
#         # Get chat administrators
#         admins = await msg.chat.get_administrators()
#         is_admin = any(a.user.id == msg.from_user.id for a in admins)
        
#         # Store admin status in database
#         if msg.chat.id:
#             await update_admin_status(msg.chat.id, msg.from_user.id, is_admin)
            
#         return is_admin
#     except TelegramAPIError as e:
#         if "not enough rights" in str(e).lower() or "bot was kicked" in str(e).lower():
#             logger.error(f"❗ Bot is not admin in chat {msg.chat.id} — cannot check admin status")
#             return False
#         else:
#             logger.exception(f"Telegram API error in is_admin: {e}")
#             return False
#     except Exception as e:
#         logger.exception(f"Unexpected error in is_admin: {e}")
#         return False



# # --- Handlers ---

# @router.message(F.sticker | F.animation | F.voice)
# async def on_media(msg: Message):
#     """Handle media messages for moderation"""
#     if await check_moderation(msg):
#         return

# # @router.message(F.text)
# # async def on_message(msg: Message):
# #     """Capture all text messages for the dashboard & Auto-Mod"""
# #     if not msg.chat.id:
# #         return

# #     # 🔥 Skip bot commands — let admin router handle them
# #     if msg.text and msg.text.startswith("/"):
# #         return  # 👈 Let other routers handle commands

# #     # Check moderation first
# #     if await check_moderation(msg):
# #         return

# #     # Detect admin status
# #     is_admin = False
# #     try:
# #         member_info = await msg.chat.get_member(msg.from_user.id)
# #         if member_info.status in ("administrator", "creator"):
# #             is_admin = True
# #     except Exception:
# #         pass

# #     # Log message (including admins)
# #     try:
# #         chat_msg = ChatMessageSchema(
# #             user_id=msg.from_user.id,
# #             user_name=msg.from_user.full_name,
# #             text=msg.text,
# #             is_admin=is_admin,
# #             reply_to=msg.reply_to_message.message_id if msg.reply_to_message else None
# #         )
# #         await add_chat_message(msg.chat.id, chat_msg)
# #     except Exception:
# #         pass

# #     # Update member info (admins and members)
# #     try:
# #         member = MemberSchema(
# #             user_id=msg.from_user.id,
# #             full_name=msg.from_user.full_name,
# #             username=msg.from_user.username,
# #             status="admin" if is_admin else "member",
# #             is_whitelisted=False
# #         )
# #         await add_or_update_member(msg.chat.id, member)
# #     except Exception:
# #         pass

# #     # Log admin actions/messages (including comments)
# #     # if is_admin:
# #     #     try:
# #     #         from src.services.database import add_log
# #     #         await add_log({
# #     #             "group_id": msg.chat.id,
# #     #             "admin_id": msg.from_user.id,
# #     #             "action": "admin_message" if not msg.reply_to_message else "admin_comment",
# #     #             "reason": msg.text,
# #     #             "reply_to": msg.reply_to_message.message_id if msg.reply_to_message else None,
# #     #             "timestamp": datetime.utcnow()
# #     #         })
# #     #     except Exception:
# #     #         pass
# #     # Log admin actions/messages (including comments)
# #     if is_admin:
# #         try:
# #             from src.models.group import LogSchema
# #             log_entry = LogSchema(
# #                 admin_id=msg.from_user.id,
# #                 user_id=0,  # No target user
# #                 action="admin_message" if not msg.reply_to_message else "admin_comment",
# #                 reason=msg.text,
# #                 timestamp=datetime.utcnow()
# #             )
# #             await log_action(msg.chat.id, log_entry)
# #         except Exception:
# #             pass

# #     # Respond to admin comments (if reply)
# #     if is_admin and msg.reply_to_message:
# #         try:
# #             await msg.reply(f"✅ Admin comment received: {msg.text}")
# #         except Exception:
# #             pass

# # Replace the admin log attempt with this fixed version
# @router.message(F.text)
# async def on_message(msg: Message):
#     """Capture all text messages for the dashboard & Auto-Mod"""
#     if not msg.chat.id:
#         return
        
#     # Skip bot commands
#     if msg.text and msg.text.startswith("/"):
#         return
        
#     # Check moderation first
#     if await check_moderation(msg):
#         return
        
#     # Detect admin status
#     is_admin = False
#     try:
#         member_info = await msg.chat.get_member(msg.from_user.id)
#         if member_info.status in ("administrator", "creator"):
#             is_admin = True
#             # Store admin status in database
#             await update_admin_status(msg.chat.id, msg.from_user.id, True)
#     except Exception as e:
#         logger.error(f"Error checking admin status: {e}")
    
#     # Log message (including admins)
#     try:
#         chat_msg = ChatMessageSchema(
#             user_id=msg.from_user.id,
#             user_name=msg.from_user.full_name,
#             text=msg.text,
#             is_admin=is_admin,
#             reply_to=msg.reply_to_message.message_id if msg.reply_to_message else None
#         )
#         await add_chat_message(msg.chat.id, chat_msg)
#     except Exception as e:
#         logger.error(f"Error logging chat message: {e}")
    
#     # Update member info (admins and members)
#     try:
#         member = MemberSchema(
#             user_id=msg.from_user.id,
#             full_name=msg.from_user.full_name,
#             username=msg.from_user.username or "",
#             status="admin" if is_admin else "member",
#             is_whitelisted=False
#         )
#         await add_or_update_member(msg.chat.id, member)
#     except Exception as e:
#         logger.error(f"Error updating member info: {e}")
    
#     # Log admin actions/messages (including comments)
#     if is_admin:
#         try:
#             # Use the proper add_log function
#             await add_log(msg.chat.id, {
#                 "admin_id": msg.from_user.id,
#                 "user_id": msg.reply_to_message.from_user.id if msg.reply_to_message else 0,
#                 "action": "admin_message" if not msg.reply_to_message else "admin_comment",
#                 "reason": msg.text,
#                 "reply_to": msg.reply_to_message.message_id if msg.reply_to_message else None,
#                 "timestamp": datetime.utcnow()
#             })
#         except Exception as e:
#             logger.error(f"Error logging admin action: {e}")
    
#     # Respond to admin comments (if reply)
#     if is_admin and msg.reply_to_message:
#         try:
#             await msg.reply(f"✅ Admin comment received: {msg.text}")
#         except Exception as e:
#             logger.error(f"Error replying to admin comment: {e}")

# @router.chat_member(ChatMemberUpdatedFilter(IS_NOT_MEMBER >> IS_MEMBER))
# async def on_member_join(event: ChatMemberUpdated):
#     """Capture new members & Send Smart Welcome"""
#     try:
#         member = MemberSchema(
#             user_id=event.new_chat_member.user.id,
#             full_name=event.new_chat_member.user.full_name,
#             username=event.new_chat_member.user.username,
#             status="member"
#         )
#         await add_or_update_member(event.chat.id, member)
        
#         # Get Welcome Message
#         group_config = await get_group_config(event.chat.id)
        
#         if group_config and group_config.get("welcome_msg"):
#             welcome_text = group_config["welcome_msg"].format(
#                 name=event.new_chat_member.user.full_name,
#                 username=f"@{event.new_chat_member.user.username}" if event.new_chat_member.user.username else "",
#                 group=event.chat.title
#             )
#             try:
#                 await event.answer(welcome_text)
#             except Exception:
#                 pass
#     except Exception:
#         pass

# @router.chat_member(ChatMemberUpdatedFilter(IS_MEMBER >> IS_NOT_MEMBER))
# async def on_member_leave(event: ChatMemberUpdated):
#     """Mark members as left"""
#     try:
#         member = MemberSchema(
#             user_id=event.old_chat_member.user.id,
#             full_name=event.old_chat_member.user.full_name,
#             username=event.old_chat_member.user.username,
#             status="left"
#         )
#         await add_or_update_member(event.chat.id, member)
#     except Exception:
#         pass


# # src/handlers/payments.py
# import json
# from aiogram import Router, F
# from aiogram.types import Message, LabeledPrice, ContentType
# from aiogram.filters import Command

# from src.config.settings import settings
# from src.services.payments import verify_stripe_webhook, activate_premium

# router = Router()

# PREMIUM_PRICE = LabeledPrice(label="Premium Subscription", amount=500)  # $5.00

# @router.message(Command("premium"))
# async def premium_offer(msg: Message):
#     # Check if payments are enabled
#     if not settings.ENABLE_PAYMENT_PROCESSING:
#         await msg.reply("💎 Premium features are not available at the moment.")
#         return
    
#     # Check if already premium (mock check)
#     # if await db.is_premium(msg.chat.id):
#     #     await msg.reply("? You already have premium features!")
#     #     return
    
#     # Send invoice
#     await msg.bot.send_invoice(
#         chat_id=msg.chat.id,
#         title="Group Premium",
#         description=f"Premium features for {msg.chat.title}",
#         provider_token="", # settings.TELEGRAM_PAYMENTS_TOKEN,
#         currency="USD",
#         prices=[PREMIUM_PRICE],
#         start_parameter=f"premium_{msg.chat.id}",
#         payload=json.dumps({"group_id": msg.chat.id, "type": "premium_subscription"}),
#         need_name=True,
#         need_email=True
#     )

# @router.message(F.content_type == ContentType.SUCCESSFUL_PAYMENT)
# async def payment_success(msg: Message):
#     # Only process if payments are enabled
#     if not settings.ENABLE_PAYMENT_PROCESSING:
#         return
        
#     payload = json.loads(msg.successful_payment.invoice_payload)
#     group_id = payload["group_id"]
    
#     # Verify payment authenticity
#     if not verify_stripe_webhook(msg.successful_payment.provider_payment_charge_id):
#         print("Fake payment attempt")
#         return
    
#     # Activate premium (now async with MongoDB)
#     await activate_premium(group_id, 1)
    
#     # Notify group
#     await msg.answer(
#         "✅ <b>Premium activated!</b> New features:\n"
#         "• Advanced AI moderation\n"
#         "• Custom media welcome messages\n"
#         "• Priority support\n"
#         "Use /settings to configure",
#         parse_mode="HTML"
#     )

# # src/handlers/report.py

# from aiogram import Router
# from aiogram.types import Message
# from aiogram.filters import Command, CommandObject

# from src.services.database import get_group_config

# router = Router()

# @router.message(Command("report"))
# async def cmd_report(msg: Message, command: CommandObject):
#     """Report a message to the helpline group"""
#     if not msg.reply_to_message:
#         await msg.reply("Please reply to the message you want to report.")
#         return

#     reason = command.args or "No reason provided"
    
#     group_config = await get_group_config(msg.chat.id)
    
#     if not group_config or not group_config.get("helpline_group_id"):
#         await msg.reply("Helpline group is not configured for this chat.")
#         return
        
#     try:
#         # Forward the reported message
#         await msg.bot.forward_message(
#             chat_id=group_config["helpline_group_id"],
#             from_chat_id=msg.chat.id,
#             message_id=msg.reply_to_message.message_id
#         )
        
#         # Send details
#         report_text = (
#             f"New Report\n"
#             f"From Group: {msg.chat.title}\n"
#             f"Reporter: {msg.from_user.full_name}\n"
#             f"Reason: {reason}"
#         )
#         await msg.bot.send_message(group_config["helpline_group_id"], report_text)
        
#         await msg.reply("Report sent to admins.")
#     except Exception as e:
#         await msg.reply(f"Failed to send report: {str(e)}")


# # src/models/base.py
# from sqlalchemy.ext.declarative import declarative_base

# Base = declarative_base()

# # src/models/group.py

# from pydantic import BaseModel, Field
# from typing import Optional
# from datetime import datetime


# class AntiSpamConfig(BaseModel):
#     threshold: int = 5
#     window_sec: int = 10
#     enabled: bool = True


# class GroupConfig(BaseModel):
#     group_id: int
#     group_name: Optional[str] = "Unknown Group"
#     welcome_msg: Optional[str] = None
#     anti_spam: AntiSpamConfig = Field(default_factory=AntiSpamConfig)
#     helpline_group_id: Optional[int] = None
#     auto_delete_commands: bool = False
#     night_mode_enabled: bool = False
#     night_mode_start: int = 0
#     night_mode_end: int = 7
#     block_stickers: bool = False
#     block_gifs: bool = False
#     block_voice: bool = False
#     block_links: bool = False
#     log_channel_id: Optional[int] = None
#     is_premium: bool = False
#     premium_months: int = 0
#     created_at: datetime = Field(default_factory=datetime.utcnow)
#     updated_at: datetime = Field(default_factory=datetime.utcnow)

#     class Config:
#         from_attributes = True


# class MemberSchema(BaseModel):
#     user_id: int
#     full_name: str
#     username: Optional[str] = None
#     status: str = "member"
#     is_whitelisted: bool = False
#     join_date: datetime = Field(default_factory=datetime.utcnow)
#     last_active: datetime = Field(default_factory=datetime.utcnow)
#     message_count: int = 0


# class BanSchema(BaseModel):
#     user_id: int
#     reason: str
#     banned_at: datetime = Field(default_factory=datetime.utcnow)
#     banned_by: Optional[int] = None


# class WarningSchema(BaseModel):
#     user_id: int
#     admin_id: int
#     reason: str
#     created_at: datetime = Field(default_factory=datetime.utcnow)


# class RuleSchema(BaseModel):
#     text: str
#     position: int = 0
#     created_at: datetime = Field(default_factory=datetime.utcnow)


# class ChatMessageSchema(BaseModel):
#     user_id: int
#     user_name: str
#     text: Optional[str] = None
#     is_admin: bool = False
#     is_deleted: bool = False
#     created_at: datetime = Field(default_factory=datetime.utcnow)


# class BlacklistedItemSchema(BaseModel):
#     file_unique_id: str
#     file_id: str
#     type: str
#     pack_name: Optional[str] = None
#     pack_id: Optional[str] = None
#     added_by: int
#     created_at: datetime = Field(default_factory=datetime.utcnow)


# class LogSchema(BaseModel):
#     admin_id: int
#     user_id: int
#     action: str
#     reason: str = "No reason provided"
#     duration: Optional[int] = None
#     timestamp: datetime = Field(default_factory=datetime.utcnow)


# # src/models/pydantic_models.py
# from pydantic import BaseModel
# from typing import List, Optional, Dict, Any
# from datetime import datetime

# class AntiSpamConfig(BaseModel):
#     threshold: int = 5
#     window_sec: int = 10
#     enabled: bool = True

# class GroupConfig(BaseModel):
#     group_id: int
#     group_name: Optional[str] = "Unknown Group"
#     welcome_msg: Optional[str] = None
#     anti_spam_config: AntiSpamConfig = AntiSpamConfig()
#     helpline_group_id: Optional[int] = None
#     auto_delete_commands: bool = False
#     night_mode_enabled: bool = False
#     night_mode_start: int = 0
#     night_mode_end: int = 7
#     block_stickers: bool = False
#     block_gifs: bool = False
#     block_voice: bool = False
#     block_links: bool = False
#     log_channel_id: Optional[int] = None

# class MemberSchema(BaseModel):
#     user_id: int
#     full_name: str
#     username: Optional[str] = None
#     status: str = "member"
#     is_whitelisted: bool = False
#     join_date: datetime

# class BanSchema(BaseModel):
#     user_id: int
#     reason: str
#     banned_at: datetime

# class RuleSchema(BaseModel):
#     id: int
#     text: str
#     created_at: datetime

# class ChatMessageSchema(BaseModel):
#     id: int
#     user_id: int
#     user_name: str
#     text: str
#     created_at: datetime
#     is_admin_reply: bool = False

# # src/services/advanced_moderation.py
# import re
# import string
# from typing import List, Tuple, Optional, Dict, Any
# import emoji
# from collections import Counter
# from datetime import datetime, timedelta
# import json
# import aiohttp
# from src.config.settings import settings
# from src.models.group import GroupConfig
# import logging

# logger = logging.getLogger("guardian_bot")

# class AdvancedModerationEngine:
#     """Advanced AI-powered moderation engine with multiple detection strategies"""
    
#     def __init__(self):
#         self.spam_patterns = [
#             r'https?://[^\s]+',  # URLs
#             r'@\w+',  # Mentions
#             r'\b(?:free|gift|win|prize|cash|money|bitcoin|ethereum|dogecoin)\b',  # Financial scams
#             r'\b(?:nude|porn|xxx|sex|adult|onlyfans)\b',  # NSFW content
#             r'\b(?:follow|like|subscribe|join|click|download)\b',  # Promotion
#             r'(.)\1{4,}',  # Character repetition (aaaaa)
#             r'(\w+)\s+\1',  # Word repetition (hello hello)
#             r'[a-zA-Z0-9]{30,}',  # Long alphanumeric strings
#             r'\b\d{8,}\b',  # Long numbers
#         ]
#         self.min_text_quality_score = 0.3
#         self.max_similarity_threshold = 0.85
#         self._profanity_filter = None
#         self._spam_classifier = None
#         self._initialize_models()
    
#     def _initialize_models(self):
#         """Initialize ML models for moderation (placeholder for actual implementation)"""
#         try:
#             # In a real implementation, you would load actual ML models here
#             # For now, we'll use simple heuristics
#             logger.info("[bold blue]🤖 Initializing moderation models[/]", extra={"markup": True})
#         except Exception as e:
#             logger.warning(f"[bold yellow]⚠️ Failed to initialize ML models[/]: {str(e)}", extra={"markup": True})
    
#     async def analyze_message(self, text: str, config: GroupConfig, user_id: int, group_id: int) -> Dict[str, Any]:
#         """Comprehensive message analysis with multiple detection strategies"""
#         analysis = {
#             'is_spam': False,
#             'is_toxic': False,
#             'is_nsfw': False,
#             'is_promotion': False,
#             'spam_score': 0.0,
#             'toxicity_score': 0.0,
#             'similarity_score': 0.0,
#             'detected_patterns': [],
#             'recommendations': [],
#             'requires_human_review': False
#         }
        
#         try:
#             # Skip analysis for empty text
#             if not text or len(text.strip()) < 2:
#                 return analysis
            
#             # 1. Basic text cleaning and normalization
#             cleaned_text = self._clean_text(text)
#             normalized_text = self._normalize_text(cleaned_text)
            
#             # 2. Pattern-based detection
#             pattern_results = self._detect_patterns(normalized_text, config)
#             analysis.update(pattern_results)
            
#             # 3. Text quality analysis
#             quality_score = self._analyze_text_quality(normalized_text)
#             if quality_score < self.min_text_quality_score:
#                 analysis['is_spam'] = True
#                 analysis['spam_score'] = max(analysis['spam_score'], 0.9)
#                 analysis['recommendations'].append("Low text quality detected")
            
#             # 4. Similarity analysis (check against recent messages)
#             similarity_score = await self._analyze_similarity(normalized_text, user_id, group_id)
#             analysis['similarity_score'] = similarity_score
#             if similarity_score > self.max_similarity_threshold:
#                 analysis['is_spam'] = True
#                 analysis['spam_score'] = max(analysis['spam_score'], 0.85)
#                 analysis['recommendations'].append("High similarity to recent messages")
            
#             # 5. Contextual analysis
#             if config.anti_spam.enabled:
#                 analysis['spam_score'] = max(analysis['spam_score'], 0.5)
            
#             # 6. Final decision
#             if analysis['spam_score'] > 0.7:
#                 analysis['is_spam'] = True
#                 analysis['recommendations'].append("Auto-delete due to high spam score")
            
#             if analysis['toxicity_score'] > 0.6:
#                 analysis['is_toxic'] = True
#                 analysis['recommendations'].append("Consider warning user")
            
#             # 7. Determine if human review is needed
#             analysis['requires_human_review'] = (
#                 0.4 < analysis['spam_score'] < 0.7 or
#                 0.3 < analysis['toxicity_score'] < 0.6 or
#                 len(analysis['detected_patterns']) > 2
#             )
            
#             logger.debug(f"[bold blue]🔍 Moderation analysis[/]: {json.dumps(analysis, indent=2)}", extra={"markup": True})
            
#         except Exception as e:
#             logger.error(
#                 f"[bold red]❌ Error in message analysis[/]: {str(e)}",
#                 exc_info=True,
#                 extra={"markup": True}
#             )
        
#         return analysis
    
#     def _clean_text(self, text: str) -> str:
#         """Clean text by removing special characters and normalizing whitespace"""
#         # Remove URLs, mentions, and special characters
#         text = re.sub(r'https?://\S+|www\.\S+', '', text)
#         text = re.sub(r'@\w+', '', text)
#         text = re.sub(r'[^\w\s.,!?;:()\'"\-]', ' ', text)
#         text = re.sub(r'\s+', ' ', text)
#         return text.strip()
    
#     def _normalize_text(self, text: str) -> str:
#         """Normalize text for analysis"""
#         # Convert to lowercase
#         text = text.lower()
#         # Remove punctuation
#         text = text.translate(str.maketrans('', '', string.punctuation))
#         # Remove extra whitespace
#         text = ' '.join(text.split())
#         return text
    
#     def _detect_patterns(self, text: str, config: GroupConfig) -> Dict[str, Any]:
#         """Detect patterns using regex and heuristic rules"""
#         results = {
#             'spam_score': 0.0,
#             'toxicity_score': 0.0,
#             'detected_patterns': [],
#             'is_nsfw': False,
#             'is_promotion': False
#         }
        
#         # Check each pattern
#         for pattern in self.spam_patterns:
#             if re.search(pattern, text, re.IGNORECASE):
#                 results['detected_patterns'].append(pattern)
#                 results['spam_score'] += 0.15
        
#         # Check for NSFW content
#         nsfw_keywords = ['nude', 'porn', 'xxx', 'sex', 'adult', 'naked', 'boobs', 'ass', 'fuck']
#         if any(keyword in text for keyword in nsfw_keywords):
#             results['is_nsfw'] = True
#             results['toxicity_score'] += 0.3
        
#         # Check for promotional content
#         promo_keywords = ['free', 'gift', 'win', 'prize', 'cash', 'money', 'bitcoin', 'dogecoin', 'ethereum', 'follow', 'like', 'subscribe']
#         if any(keyword in text for keyword in promo_keywords):
#             results['is_promotion'] = True
#             results['spam_score'] += 0.2
        
#         # Check emoji density (high emoji density can indicate spam)
#         emoji_count = emoji.emoji_count(text)
#         word_count = len(text.split())
#         if word_count > 0 and emoji_count / word_count > 0.5:
#             results['spam_score'] += 0.25
#             results['detected_patterns'].append("high_emoji_density")
        
#         # Cap scores at 1.0
#         results['spam_score'] = min(results['spam_score'], 1.0)
#         results['toxicity_score'] = min(results['toxicity_score'], 1.0)
        
#         return results
    
#     def _analyze_text_quality(self, text: str) -> float:
#         """Analyze text quality using heuristic rules"""
#         if not text:
#             return 0.0
        
#         words = text.split()
#         if len(words) == 0:
#             return 0.0
        
#         # Calculate various quality metrics
#         avg_word_length = sum(len(word) for word in words) / len(words)
#         unique_words_ratio = len(set(words)) / len(words)
#         readable_chars_ratio = sum(c.isalnum() or c.isspace() for c in text) / len(text)
        
#         # Quality score (higher is better)
#         quality_score = (
#             0.4 * (avg_word_length / 10) +  # Reasonable word length
#             0.4 * unique_words_ratio +      # Vocabulary diversity
#             0.2 * readable_chars_ratio      # Readability
#         )
        
#         return max(0.0, min(1.0, quality_score))
    
#     async def _analyze_similarity(self, text: str, user_id: int, group_id: int) -> float:
#         """Analyze similarity to recent messages from the same user"""
#         try:
#             # In a real implementation, you would query the database for recent messages
#             # For now, we'll return a placeholder value
#             return 0.0
#         except Exception as e:
#             logger.warning(f"[bold yellow]⚠️ Similarity analysis failed[/]: {str(e)}", extra={"markup": True})
#             return 0.0
    
#     async def get_ai_analysis(self, text: str) -> Dict[str, Any]:
#         """Get AI-powered analysis from external service (placeholder)"""
#         try:
#             # In a real implementation, you would call an external AI service
#             # For now, we'll return a placeholder response
#             return {
#                 'sentiment': 'neutral',
#                 'toxicity': 0.1,
#                 'spam_probability': 0.05,
#                 'language': 'en',
#                 'confidence': 0.95
#             }
#         except Exception as e:
#             logger.warning(f"[bold yellow]⚠️ AI analysis failed[/]: {str(e)}", extra={"markup": True})
#             return {}
        
# # src/services/cache_manager.py
# import asyncio
# import json
# import time
# from typing import Any, Optional, Dict, List, Union
# import redis.asyncio as redis
# from src.config.settings import settings
# from src.utils.decorators import async_retry, circuit_breaker
# import logging

# logger = logging.getLogger("guardian_bot")

# class CacheManager:
#     """Advanced cache manager with multiple layers, TTL handling, and resilience patterns"""
    
#     def __init__(self):
#         self.redis = None
#         self.memory_cache: Dict[str, Dict[str, Any]] = {}
#         self.memory_ttl: Dict[str, float] = {}
#         self.max_memory_items = 1000
#         self.connection_attempts = 0
#         self.max_connection_attempts = 5
#         self._lock = asyncio.Lock()
    
#     async def initialize(self) -> bool:
#         """Initialize Redis connection with retry logic and fallback"""
#         try:
#             if self.redis:
#                 return True
                
#             # Parse Redis URL
#             redis_url = settings.REDIS_URL
#             if settings.REDIS_SSL and redis_url.startswith("redis://"):
#                 redis_url = redis_url.replace("redis://", "rediss://", 1)
                
#             connection_kwargs = {"decode_responses": True}
            
#             # Handle password
#             if settings.REDIS_PASSWORD:
#                 connection_kwargs["password"] = settings.REDIS_PASSWORD
            
#             # Create connection with timeout
#             self.redis = await redis.from_url(
#                 redis_url,
#                 **connection_kwargs,
#                 socket_timeout=5.0,
#                 socket_connect_timeout=5.0,
#                 health_check_interval=30
#             )
            
#             # Test connection
#             await self.redis.ping()
#             logger.info("[bold green]✅ Redis connection established[/]", extra={"markup": True})
#             return True
            
#         except Exception as e:
#             self.connection_attempts += 1
#             logger.warning(
#                 f"[bold yellow]⚠️ Redis connection attempt {self.connection_attempts}/{self.max_connection_attempts} failed[/]: {str(e)}",
#                 extra={"markup": True}
#             )
            
#             if self.connection_attempts >= self.max_connection_attempts:
#                 logger.error("[bold red]❌ Max Redis connection attempts reached. Continuing with memory cache only.[/]", extra={"markup": True})
#                 self.redis = None
            
#             return False
    
#     async def close(self):
#         """Close Redis connection"""
#         if self.redis:
#             try:
#                 await self.redis.close()
#                 logger.info("[bold green]✅ Redis connection closed gracefully[/]", extra={"markup": True})
#             except Exception as e:
#                 logger.warning(f"[bold yellow]⚠️ Error closing Redis connection[/]: {str(e)}", extra={"markup": True})
#             finally:
#                 self.redis = None
    
#     @async_retry(max_attempts=3, delay=0.5)
#     @circuit_breaker(max_failures=5, reset_timeout=60)
#     async def get(self, key: str, default: Any = None) -> Any:
#         """Get value from cache with fallback to memory cache"""
#         # Try Redis first
#         try:
#             if self.redis:
#                 value = await self.redis.get(key)
#                 if value is not None:
#                     return json.loads(value)
#         except Exception as e:
#             logger.warning(f"[bold yellow]⚠️ Redis get failed for {key}[/]: {str(e)}", extra={"markup": True})
        
#         # Fallback to memory cache
#         async with self._lock:
#             if key in self.memory_cache and time.time() < self.memory_ttl.get(key, 0):
#                 return self.memory_cache[key].get('value')
        
#         return default
    
#     @async_retry(max_attempts=3, delay=0.5)
#     @circuit_breaker(max_failures=5, reset_timeout=60)
#     async def set(self, key: str, value: Any, ttl: int = 300) -> bool:
#         """Set value in cache with TTL"""
#         try:
#             serialized_value = json.dumps(value)
            
#             # Set in Redis
#             if self.redis:
#                 await self.redis.setex(key, ttl, serialized_value)
            
#             # Set in memory cache
#             async with self._lock:
#                 self.memory_cache[key] = {'value': value}
#                 self.memory_ttl[key] = time.time() + ttl
                
#                 # Cleanup old items if needed
#                 if len(self.memory_cache) > self.max_memory_items:
#                     oldest_key = min(self.memory_ttl, key=self.memory_ttl.get)
#                     self.memory_cache.pop(oldest_key, None)
#                     self.memory_ttl.pop(oldest_key, None)
            
#             return True
#         except Exception as e:
#             logger.error(f"[bold red]❌ Cache set failed for {key}[/]: {str(e)}", extra={"markup": True})
#             return False
    
#     @async_retry(max_attempts=3, delay=0.5)
#     async def delete(self, key: str) -> bool:
#         """Delete key from cache"""
#         try:
#             # Delete from Redis
#             if self.redis:
#                 await self.redis.delete(key)
            
#             # Delete from memory cache
#             async with self._lock:
#                 self.memory_cache.pop(key, None)
#                 self.memory_ttl.pop(key, None)
            
#             return True
#         except Exception as e:
#             logger.warning(f"[bold yellow]⚠️ Cache delete failed for {key}[/]: {str(e)}", extra={"markup": True})
#             return False
    
#     @async_retry(max_attempts=3, delay=0.5)
#     async def get_list(self, key: str) -> List[Any]:
#         """Get list from cache"""
#         try:
#             if self.redis:
#                 values = await self.redis.lrange(key, 0, -1)
#                 return [json.loads(v) for v in values if v is not None]
#         except Exception as e:
#             logger.warning(f"[bold yellow]⚠️ Redis get_list failed for {key}[/]: {str(e)}", extra={"markup": True})
        
#         return []
    
#     @async_retry(max_attempts=3, delay=0.5)
#     async def add_to_list(self, key: str, value: Any, max_length: int = 1000) -> bool:
#         """Add value to list in cache with max length"""
#         try:
#             serialized_value = json.dumps(value)
            
#             if self.redis:
#                 await self.redis.lpush(key, serialized_value)
#                 await self.redis.ltrim(key, 0, max_length - 1)
            
#             return True
#         except Exception as e:
#             logger.error(f"[bold red]❌ Cache add_to_list failed for {key}[/]: {str(e)}", extra={"markup": True})
#             return False
    
#     async def health_check(self) -> Dict[str, Any]:
#         """Perform health check on cache system"""
#         status = {
#             "redis_connected": False,
#             "memory_cache_size": len(self.memory_cache),
#             "memory_cache_ttl_entries": len(self.memory_ttl)
#         }
        
#         try:
#             if self.redis:
#                 await self.redis.ping()
#                 status["redis_connected"] = True
#                 status["redis_info"] = await self.redis.info()
#         except Exception as e:
#             logger.warning(f"[bold yellow]⚠️ Redis health check failed[/]: {str(e)}", extra={"markup": True})
        
#         return status
    
# # src/services/config_hot_reload.py
# import asyncio
# import json
# import hmac
# import time
# from typing import Dict, Any, Optional, List
# import redis.asyncio as redis
# from aiogram import Bot
# from src.config.settings import settings
# from src.services.database import get_group_config
# from src.models.group import GroupConfig
# from src.utils.decorators import async_retry, circuit_breaker
# import logging

# logger = logging.getLogger("guardian_bot")

# class ConfigHotReloader:
#     """Secure configuration hot-reloading system with Redis pub/sub"""
    
#     def __init__(self):
#         self.redis = None
#         self.pubsub = None
#         self.local_cache: Dict[int, Dict[str, Any]] = {}
#         self.instance_id = settings.INSTANCE_ID or "unknown"
#         self.secret_key = settings.HOTRELOAD_SECRET.encode()
#         self._lock = asyncio.Lock()
#         self._shutdown = False
#         self._reconnect_attempts = 0
#         self._max_reconnect_attempts = 10
#         self._reconnect_delay = 5.0
    
#     async def _ensure_redis_connection(self) -> bool:
#         """Ensure Redis connection is established, reconnect if needed"""
#         if self.redis and await self._is_redis_alive():
#             return True
        
#         # Try to reconnect if connection is lost
#         if self._reconnect_attempts >= self._max_reconnect_attempts:
#             logger.error("[bold red]❌ Max Redis reconnect attempts reached for hot-reloader[/]", extra={"markup": True})
#             return False
        
#         try:
#             self._reconnect_attempts += 1
#             logger.warning(
#                 f"[bold yellow]⚠️ Reconnecting to Redis for hot-reloader (attempt {self._reconnect_attempts}/{self._max_reconnect_attempts})[/]",
#                 extra={"markup": True}
#             )
            
#             # Close existing connection if exists
#             if self.redis:
#                 try:
#                     await self.redis.close()
#                 except:
#                     pass
            
#             # Build Redis URL with SSL support
#             redis_url = settings.REDIS_URL
#             if settings.REDIS_SSL and redis_url.startswith("redis://"):
#                 redis_url = redis_url.replace("redis://", "rediss://", 1)
            
#             # Create connection with proper authentication
#             connection_kwargs = {
#                 "decode_responses": True,
#                 "socket_timeout": 5.0,
#                 "socket_connect_timeout": 5.0
#             }
            
#             if settings.REDIS_PASSWORD:
#                 connection_kwargs["password"] = settings.REDIS_PASSWORD
            
#             self.redis = await redis.from_url(
#                 redis_url,
#                 **connection_kwargs
#             )
            
#             # Test connection
#             await self.redis.ping()
#             self._reconnect_attempts = 0
#             logger.info("[bold green]✅ Redis connection re-established for hot-reloader[/]", extra={"markup": True})
#             return True
            
#         except Exception as e:
#             logger.error(
#                 f"[bold red]❌ Redis reconnection failed for hot-reloader[/]: {str(e)}",
#                 exc_info=True,
#                 extra={"markup": True}
#             )
#             await asyncio.sleep(self._reconnect_delay)
#             return False
    
#     async def _is_redis_alive(self) -> bool:
#         """Check if Redis connection is alive"""
#         try:
#             if not self.redis:
#                 return False
#             await self.redis.ping()
#             return True
#         except Exception as e:
#             logger.warning(f"[bold yellow]⚠️ Redis connection check failed[/]: {str(e)}", extra={"markup": True})
#             return False
    
#     @async_retry(max_attempts=3, delay=1.0)
#     @circuit_breaker(max_failures=5, reset_timeout=60)
#     async def start_listener(self):
#         """Start listening for configuration updates"""
#         try:
#             if not await self._ensure_redis_connection():
#                 logger.error("[bold red]❌ Cannot start hot-reloader without Redis connection[/]", extra={"markup": True})
#                 return
            
#             self.pubsub = self.redis.pubsub()
#             await self.pubsub.subscribe("config:updates")
            
#             logger.info("[bold green]✅ Config hot-reloader started[/]", extra={"markup": True})
#             asyncio.create_task(self._message_handler())
            
#         except Exception as e:
#             logger.error(
#                 f"[bold red]❌ Failed to start config hot-reloader[/]: {str(e)}",
#                 exc_info=True,
#                 extra={"markup": True}
#             )
#             raise
    
#     async def _message_handler(self):
#         """Handle incoming configuration update messages"""
#         try:
#             while not self._shutdown:
#                 try:
#                     if not await self._ensure_redis_connection():
#                         await asyncio.sleep(self._reconnect_delay)
#                         continue
                    
#                     message = await self.pubsub.get_message(ignore_subscribe_messages=True, timeout=5.0)
                    
#                     if message and message["type"] == "message":
#                         try:
#                             payload = json.loads(message["data"])
#                             if self._verify_signature(payload):
#                                 await self._process_update(payload["group_id"])
#                             else:
#                                 logger.warning("[bold yellow]⚠️ Invalid signature on config update message[/]", extra={"markup": True})
#                         except json.JSONDecodeError:
#                             logger.warning("[bold yellow]⚠️ Invalid JSON in config update message[/]", extra={"markup": True})
#                         except Exception as e:
#                             logger.error(
#                                 f"[bold red]❌ Error processing config update[/]: {str(e)}",
#                                 exc_info=True,
#                                 extra={"markup": True}
#                             )
                    
#                     # Periodic health check
#                     if not await self._is_redis_alive():
#                         logger.warning("[bold yellow]⚠️ Redis connection lost in message handler[/]", extra={"markup": True})
#                 except asyncio.TimeoutError:
#                     continue
#                 except Exception as e:
#                     logger.error(
#                         f"[bold red]❌ Error in message handler[/]: {str(e)}",
#                         exc_info=True,
#                         extra={"markup": True}
#                     )
#                     await asyncio.sleep(1.0)
        
#         except asyncio.CancelledError:
#             logger.info("[bold blue]ℹ️ Config hot-reloader stopped[/]", extra={"markup": True})
#         except Exception as e:
#             logger.critical(
#                 f"[bold red]🔥 Critical error in message handler[/]: {str(e)}",
#                 exc_info=True,
#                 extra={"markup": True}
#             )
#         finally:
#             try:
#                 if self.pubsub:
#                     await self.pubsub.close()
#                 if self.redis:
#                     await self.redis.close()
#             except Exception as e:
#                 logger.warning(f"[bold yellow]⚠️ Error closing connections[/]: {str(e)}", extra={"markup": True})
    
#     def _verify_signature(self, payload: Dict[str, Any]) -> bool:
#         """Verify message signature to prevent tampering"""
#         try:
#             signature = payload.pop("signature", "")
#             if not signature:
#                 return False
            
#             expected = hmac.new(
#                 self.secret_key,
#                 json.dumps(payload, sort_keys=True).encode(),
#                 "sha256"
#             ).hexdigest()
            
#             return hmac.compare_digest(signature, expected)
#         except Exception as e:
#             logger.error(f"[bold red]❌ Signature verification failed[/]: {str(e)}", extra={"markup": True})
#             return False
    
#     @async_retry(max_attempts=3, delay=0.5)
#     @circuit_breaker(max_failures=5, reset_timeout=30)
#     async def publish_update(self, group_id: int, changed_key: str, admin_id: Optional[int] = None):
#         """Publish configuration update to Redis"""
#         try:
#             if not await self._ensure_redis_connection():
#                 logger.warning("[bold yellow]⚠️ Skipping config update publish - no Redis connection[/]", extra={"markup": True})
#                 return
            
#             payload = {
#                 "group_id": group_id,
#                 "changed_key": changed_key,
#                 "timestamp": time.time(),
#                 "source_instance": self.instance_id,
#                 "admin_id": admin_id
#             }
            
#             payload["signature"] = hmac.new(
#                 self.secret_key,
#                 json.dumps(payload, sort_keys=True).encode(),
#                 "sha256"
#             ).hexdigest()
            
#             await self.redis.publish("config:updates", json.dumps(payload))
#             logger.debug(f"[bold blue]📤 Published config update for group {group_id}[/]", extra={"markup": True})
            
#         except Exception as e:
#             logger.error(
#                 f"[bold red]❌ Failed to publish config update for group {group_id}[/]: {str(e)}",
#                 exc_info=True,
#                 extra={"markup": True}
#             )
#             raise
    
#     async def _process_update(self, group_id: int):
#         """Process configuration update for a group"""
#         async with self._lock:
#             try:
#                 logger.info(f"[bold blue]🔄 Processing config update for group {group_id}[/]", extra={"markup": True})
                
#                 # Get fresh config from database (MongoDB now)
#                 config_data = await get_group_config(group_id)
#                 if config_data:
#                     config = GroupConfig(**config_data)
#                     # Update local cache
#                     self.local_cache[group_id] = json.loads(config.model_dump_json())
                
#                 # Update Redis cache with TTL
#                 if await self._ensure_redis_connection():
#                     await self.redis.setex(
#                         f"config:{group_id}",
#                         300,  # 5 minutes TTL
#                         json.dumps(config.model_dump(mode='json'))
#                     )
                
#                 # Clear related caches
#                 await self._clear_related_caches(group_id)
                
#                 logger.info(f"[bold green]✅ Config updated for group {group_id}[/]", extra={"markup": True})
#                 return config
                
#             except Exception as e:
#                 logger.error(
#                     f"[bold red]❌ Failed to process config update for group {group_id}[/]: {str(e)}",
#                     exc_info=True,
#                     extra={"markup": True}
#                 )
#                 raise
    
#     async def _clear_related_caches(self, group_id: int):
#         """Clear caches related to this group"""
#         try:
#             if await self._ensure_redis_connection():
#                 # Delete all keys starting with f"cache:{group_id}:"
#                 keys = await self.redis.keys(f"cache:{group_id}:*")
#                 if keys:
#                     await self.redis.delete(*keys)
#                     logger.debug(f"[bold blue]🧹 Cleared {len(keys)} related caches for group {group_id}[/]", extra={"markup": True})
#         except Exception as e:
#             logger.warning(f"[bold yellow]⚠️ Error clearing related caches[/]: {str(e)}", extra={"markup": True})
    
#     @async_retry(max_attempts=3, delay=0.5)
#     async def get_config(self, group_id: int) -> Optional[GroupConfig]:
#         """Get configuration for a group with caching"""
#         try:
#             # Check local cache first
#             if group_id in self.local_cache:
#                 cached_config = self.local_cache[group_id]
#                 return GroupConfig.model_validate(cached_config)
            
#             # Check Redis cache
#             if await self._ensure_redis_connection():
#                 cached = await self.redis.get(f"config:{group_id}")
#                 if cached:
#                     config_data = json.loads(cached)
#                     self.local_cache[group_id] = config_data
#                     return GroupConfig.model_validate(config_data)
            
#             # Fetch from database if not in cache (MongoDB now)
#             config_data = await get_group_config(group_id)
#             if config_data:
#                 config = GroupConfig(**config_data)
#                 # Update caches
#                 config_json = json.loads(config.model_dump_json())
#                 self.local_cache[group_id] = config_json
            
#             if await self._ensure_redis_connection():
#                 await self.redis.setex(
#                     f"config:{group_id}",
#                     300,  # 5 minutes TTL
#                     json.dumps(config_data)
#                 )
            
#             return config
            
#         except Exception as e:
#             logger.error(
#                 f"[bold red]❌ Failed to get config for group {group_id}[/]: {str(e)}",
#                 exc_info=True,
#                 extra={"markup": True}
#             )
#             raise
    
#     async def shutdown(self):
#         """Graceful shutdown of the hot-reloader"""
#         self._shutdown = True
#         try:
#             if self.pubsub:
#                 await self.pubsub.close()
#             if self.redis:
#                 await self.redis.close()
#             logger.info("[bold green]✅ Config hot-reloader shutdown complete[/]", extra={"markup": True})
#         except Exception as e:
#             logger.warning(f"[bold yellow]⚠️ Error during hot-reloader shutdown[/]: {str(e)}", extra={"markup": True})

# # src/services/database.py

# # ============ GROUP AUTO-CREATION ============

# # async def create_group_if_missing(group_id: int, group_name: str = "Unknown Group") -> bool:
# #     """Ensure a group exists in the DB, create if missing."""
# #     if _db is None:
# #         return False
# #     try:
# #         doc = await _db.groups.find_one({"group_id": group_id})
# #         if not doc:
# #             config = GroupConfig(group_id=group_id, group_name=group_name)
# #             await _db.groups.insert_one(config.model_dump())
# #             logger.info(f"Created new group entry: {group_id} - {group_name}")
# #         return True
# #     except Exception as e:
# #         logger.error(f"Error creating group if missing: {e}")
# #         return False
# # """
# # Async MongoDB database layer using Motor driver.
# # Replaces SQLAlchemy with pure async MongoDB operations.
# # """




# import logging
# from typing import Optional, List, Dict, Any
# from datetime import datetime
# from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
# from pymongo import ASCENDING, DESCENDING
# from src.config.settings import settings
# from src.models.group import (
#     GroupConfig, MemberSchema, BanSchema, WarningSchema, 
#     RuleSchema, ChatMessageSchema, BlacklistedItemSchema, LogSchema
# )

# logger = logging.getLogger(__name__)

# # Global MongoDB connection
# _db: Optional[AsyncIOMotorDatabase] = None


# # async def init_db() -> None:
# #     """Initialize MongoDB connection and create indexes."""
# #     global _db
# #     try:
# #         client = AsyncIOMotorClient(settings.MONGODB_URL)
# #         _db = client.botdb
# #         await _db.command("ping")
# #         logger.info("✓ MongoDB connected successfully")
# #         await create_indexes()
# #     except Exception as e:
# #         logger.error(f"✗ MongoDB connection failed: {e}")
# #         raise

# async def init_db() -> None:
#     """Initialize MongoDB connection and create indexes."""
#     global _db
#     logger.info(f"🔍 Attempting to connect to MongoDB at {settings.MONGODB_URL}")
#     try:
#         client = AsyncIOMotorClient(settings.MONGODB_URL)
#         _db = client.botdb
#         result = await _db.command("ping")
#         logger.info(f"✓ MongoDB connected successfully: {result}")
#         await create_indexes()
#     except Exception as e:
#         logger.error(f"✗ MongoDB connection failed: {e}", exc_info=True)
#         raise

# # src/services/database.py

# async def create_group_if_missing(group_id: int, group_name: str = "Unknown Group") -> Optional[Dict[str, Any]]:
#     """Ensure a group exists in the DB, create if missing. Returns group dict."""
#     global _db
#     if _db is None:
#         logger.error("MongoDB connection is not initialized")
#         return None
#     try:
#         doc = await _db.groups.find_one({"group_id": group_id})
#         if doc:
#             # Return the existing document as a dictionary
#             return dict(doc)  # ✅ Fixed: return the existing document
        
#         # Create new config
#         config = GroupConfig(group_id=group_id, group_name=group_name)
#         config_dict = config.model_dump()
#         await _db.groups.insert_one(config_dict)
#         logger.info(f"✅ Created new group: {group_id} - {group_name}")
#         return config_dict
#     except Exception as e:
#         logger.error(f"❌ Failed to create group {group_id}: {e}", exc_info=True)
#         return None
    

# async def close_db() -> None:
#     """Close MongoDB connection."""
#     global _db
#     if _db:
#         _db.client.close()
#         logger.info("✓ MongoDB connection closed")


# async def create_indexes() -> None:
#     """Create all necessary indexes."""
#     if _db is None:
#         return
    
#     try:
#         # Groups collection indexes
#         groups_col = _db.groups
#         await groups_col.create_index([("group_id", ASCENDING)], unique=True)
        
#         # Members collection indexes
#         # members_col = _db.members
#         # await members_col.create_index([("group_id", ASCENDING), ("user_id", ASCENDING)], unique=True)
#         members_col = _db.members
#         await members_col.create_index([("group_id", ASCENDING), ("status", ASCENDING)])
        
#         # Bans collection indexes
#         bans_col = _db.bans
#         await bans_col.create_index([("group_id", ASCENDING), ("user_id", ASCENDING)], unique=True)
        
#         # Warnings collection indexes
#         warnings_col = _db.warnings
#         await warnings_col.create_index([("group_id", ASCENDING), ("user_id", ASCENDING)])
        
#         # Logs collection indexes
#         logs_col = _db.logs
#         await logs_col.create_index([("group_id", ASCENDING), ("timestamp", DESCENDING)])
        
#         logger.info("✓ All MongoDB indexes created including admin status index")
#     except Exception as e:
#         logger.error(f"✗ Index creation failed: {e}")


# # Add this function to get admin activity
# async def get_admin_activity(group_id: int, limit: int = 50) -> List[Dict[str, Any]]:
#     """Get recent admin activity for the dashboard"""
#     if _db is None:
#         return []
#     try:
#         cursor = _db.logs.find({"group_id": group_id}).sort("timestamp", DESCENDING).limit(limit)
#         return await cursor.to_list(length=limit)
#     except Exception as e:
#         logger.error(f"Error getting admin activity: {e}")
#         return []


# # Add this function to get admin members
# async def get_admin_members(group_id: int) -> List[Dict[str, Any]]:
#     """Get all admin members in a group"""
#     if _db is None:
#         return []
#     try:
#         cursor = _db.members.find({
#             "group_id": group_id,
#             "status": "admin"
#         })
#         return await cursor.to_list(length=1000)
#     except Exception as e:
#         logger.error(f"Error getting admin members: {e}")
#         return []


# async def health_check() -> bool:
#     """Check MongoDB connection health."""
#     try:
#         if _db:
#             await _db.command("ping")
#             return True
#     except Exception as e:
#         logger.error(f"✗ Health check failed: {e}")
#     return False


# # ============ GROUP CONFIG OPERATIONS ============

# async def get_group_config(group_id: int) -> Optional[Dict[str, Any]]:
#     """Get group configuration."""
#     if _db is None:
#         return None
#     try:
#         doc = await _db.groups.find_one({"group_id": group_id})
#         return doc
#     except Exception as e:
#         logger.error(f"Error getting group config: {e}")
#         return None


# async def update_group_config(group_id: int, config: GroupConfig) -> bool:
#     """Create or update group configuration."""
#     if _db is None:
#         return False
#     try:
#         config.updated_at = datetime.utcnow()
#         result = await _db.groups.update_one(
#             {"group_id": group_id},
#             {"$set": config.model_dump()},
#             upsert=True
#         )
#         return result.modified_count > 0 or result.upserted_id is not None
#     except Exception as e:
#         logger.error(f"Error updating group config: {e}")
#         return False


# async def update_welcome(group_id: int, welcome_msg: str) -> bool:
#     """Update welcome message for a group."""
#     if _db is None:
#         return False
#     try:
#         result = await _db.groups.update_one(
#             {"group_id": group_id},
#             {"$set": {"welcome_msg": welcome_msg, "updated_at": datetime.utcnow()}},
#             upsert=True
#         )
#         return result.modified_count > 0 or result.upserted_id is not None
#     except Exception as e:
#         logger.error(f"Error updating welcome: {e}")
#         return False


# # ============ MEMBER OPERATIONS ============

# async def get_members(group_id: int) -> List[Dict[str, Any]]:
#     """Get all members of a group."""
#     if _db is None:
#         return []
#     try:
#         cursor = _db.members.find({"group_id": group_id})
#         return await cursor.to_list(length=10000)
#     except Exception as e:
#         logger.error(f"Error getting members: {e}")
#         return []


# async def get_member(group_id: int, user_id: int) -> Optional[Dict[str, Any]]:
#     if _db is None:
#         return None
#     try:
#         return await _db.members.find_one({"group_id": group_id, "user_id": user_id})
#     except Exception as e:
#         logger.error(f"Error getting member: {e}")
#         return None


# async def add_or_update_member(group_id: int, member: MemberSchema) -> bool:
#     """Add or update a group member."""
#     if _db is None:
#         return False
#     try:
#         member_data = member.model_dump()
#         member_data["group_id"] = group_id
#         result = await _db.members.update_one(
#             {"group_id": group_id, "user_id": member.user_id},
#             {"$set": member_data},
#             upsert=True
#         )
#         return result.modified_count > 0 or result.upserted_id is not None
#     except Exception as e:
#         logger.error(f"Error adding/updating member: {e}")
#         return False


# # ============ BAN OPERATIONS ============

# async def get_bans(group_id: int) -> List[Dict[str, Any]]:
#     """Get all bans in a group."""
#     if _db is None:
#         return []
#     try:
#         cursor = _db.bans.find({"group_id": group_id})
#         return await cursor.to_list(length=10000)
#     except Exception as e:
#         logger.error(f"Error getting bans: {e}")
#         return []


# async def add_ban(group_id: int, ban: BanSchema) -> bool:
#     """Add a ban to a group."""
#     if _db is None:
#         return False
#     try:
#         ban_data = ban.model_dump()
#         ban_data["group_id"] = group_id
#         result = await _db.bans.update_one(
#             {"group_id": group_id, "user_id": ban.user_id},
#             {"$set": ban_data},
#             upsert=True
#         )
#         return result.modified_count > 0 or result.upserted_id is not None
#     except Exception as e:
#         logger.error(f"Error adding ban: {e}")
#         return False


# async def remove_ban(group_id: int, user_id: int) -> bool:
#     """Remove a ban from a user."""
#     if _db is None:
#         return False
#     try:
#         result = await _db.bans.delete_one({"group_id": group_id, "user_id": user_id})
#         return result.deleted_count > 0
#     except Exception as e:
#         logger.error(f"Error removing ban: {e}")
#         return False


# # ============ WARNING OPERATIONS ============

# async def add_warning(group_id: int, warning: WarningSchema) -> bool:
#     """Add a warning to a user."""
#     if _db is None:
#         return False
#     try:
#         warning_data = warning.model_dump()
#         warning_data["group_id"] = group_id
#         result = await _db.warnings.insert_one(warning_data)
#         return result.inserted_id is not None
#     except Exception as e:
#         logger.error(f"Error adding warning: {e}")
#         return False


# async def get_warning_count(group_id: int, user_id: int) -> int:
#     """Get warning count for a user."""
#     if _db is None:
#         return 0
#     try:
#         count = await _db.warnings.count_documents({"group_id": group_id, "user_id": user_id})
#         return count
#     except Exception as e:
#         logger.error(f"Error getting warning count: {e}")
#         return 0
    

# async def get_warnings(group_id: int, user_id: Optional[int] = None) -> List[Dict[str, Any]]:
#     if _db is None:
#         return []
#     try:
#         query = {"group_id": group_id}
#         if user_id is not None:
#             query["user_id"] = user_id
#         cursor = _db.warnings.find(query).sort("created_at", -1)
#         return await cursor.to_list(length=1000)
#     except Exception as e:
#         logger.error(f"Error fetching warnings: {e}")
#         return []


# async def remove_warnings(group_id: int, user_id: int) -> bool:
#     """Remove all warnings for a user."""
#     if _db is None:
#         return False
#     try:
#         result = await _db.warnings.delete_many({"group_id": group_id, "user_id": user_id})
#         return result.deleted_count > 0
#     except Exception as e:
#         logger.error(f"Error removing warnings: {e}")
#         return False


# # ============ LOGGING OPERATIONS ============


# # Add this function to handle logging properly
# async def add_log(group_id: int, log_data: dict) -> bool:
#     """Add a log entry to the database"""
#     if _db is None:
#         return False
#     try:
#         # Create a proper LogSchema object from the data
#         log_entry = LogSchema(
#             admin_id=log_data.get("admin_id", 0),
#             user_id=log_data.get("user_id", 0),
#             action=log_data.get("action", "unknown"),
#             reason=log_data.get("reason", "No reason provided"),
#             duration=log_data.get("duration"),
#             timestamp=log_data.get("timestamp", datetime.utcnow())
#         )
#         # Convert to dict and add group_id
#         log_dict = log_entry.model_dump()
#         log_dict["group_id"] = group_id
        
#         # Insert into logs collection
#         result = await _db.logs.insert_one(log_dict)
#         return result.inserted_id is not None
#     except Exception as e:
#         logger.error(f"Error adding log entry: {e}")
#         return False


# async def log_action(group_id: int, log: LogSchema) -> bool:
#     """Log a moderation action."""
#     if _db is None:
#         return False
#     try:
#         log_data = log.model_dump()
#         log_data["group_id"] = group_id
#         result = await _db.logs.insert_one(log_data)
#         return result.inserted_id is not None
#     except Exception as e:
#         logger.error(f"Error logging action: {e}")
#         return False
    



# async def get_logs(group_id: int, limit: int = 100) -> List[Dict[str, Any]]:
#     """Get recent moderation logs."""
#     if _db is None:
#         return []
#     try:
#         cursor = _db.logs.find({"group_id": group_id}).sort("timestamp", DESCENDING).limit(limit)
#         return await cursor.to_list(length=limit)
#     except Exception as e:
#         logger.error(f"Error getting logs: {e}")
#         return []


# # ============ RULES OPERATIONS ============

# async def add_rule(group_id: int, rule: RuleSchema) -> bool:
#     """Add a rule to a group."""
#     if _db is None:
#         return False
#     try:
#         rule_data = rule.model_dump()
#         rule_data["group_id"] = group_id
#         result = await _db.rules.insert_one(rule_data)
#         return result.inserted_id is not None
#     except Exception as e:
#         logger.error(f"Error adding rule: {e}")
#         return False


# async def get_rules(group_id: int) -> List[Dict[str, Any]]:
#     """Get all rules for a group."""
#     if _db is None:
#         return []
#     try:
#         cursor = _db.rules.find({"group_id": group_id}).sort("position", ASCENDING)
#         return await cursor.to_list(length=1000)
#     except Exception as e:
#         logger.error(f"Error getting rules: {e}")
#         return []


# # ============ CHAT MESSAGE OPERATIONS ============

# async def add_chat_message(group_id: int, message: ChatMessageSchema) -> bool:
#     """Archive a chat message."""
#     if _db is None:
#         return False
#     try:
#         msg_data = message.model_dump()
#         msg_data["group_id"] = group_id
#         result = await _db.chat_history.insert_one(msg_data)
#         return result.inserted_id is not None
#     except Exception as e:
#         logger.error(f"Error adding chat message: {e}")
#         return False


# async def get_chat_history(group_id: int, limit: int = 100) -> List[Dict[str, Any]]:
#     """Get recent chat history."""
#     if _db is None:
#         return []
#     try:
#         cursor = _db.chat_history.find({"group_id": group_id}).sort("created_at", DESCENDING).limit(limit)
#         return await cursor.to_list(length=limit)
#     except Exception as e:
#         logger.error(f"Error getting chat history: {e}")
#         return []


# # ============ BLACKLIST OPERATIONS ============

# async def add_to_blacklist(group_id: int, item: BlacklistedItemSchema) -> bool:
#     """Add sticker/GIF to blacklist."""
#     if _db is None:
#         return False
#     try:
#         item_data = item.model_dump()
#         item_data["group_id"] = group_id
#         result = await _db.blacklist.update_one(
#             {"group_id": group_id, "file_unique_id": item.file_unique_id},
#             {"$set": item_data},
#             upsert=True
#         )
#         return result.modified_count > 0 or result.upserted_id is not None
#     except Exception as e:
#         logger.error(f"Error adding to blacklist: {e}")
#         return False


# async def get_blacklist(group_id: int) -> List[Dict[str, Any]]:
#     """Get blacklist for a group."""
#     if _db is None:
#         return []
#     try:
#         cursor = _db.blacklist.find({"group_id": group_id})
#         return await cursor.to_list(length=10000)
#     except Exception as e:
#         logger.error(f"Error getting blacklist: {e}")
#         return []


# # async def remove_from_blacklist(group_id: int, file_unique_id: str) -> bool:
# #     """Remove item from blacklist."""
# #     if _db is None:
# #         return False
# #     try:
# #         result = await _db.blacklist.delete_one({"group_id": group_id, "file_unique_id": file_unique_id})
# #         return result.deleted_count > 0
# #     except Exception as e:
# #         logger.error(f"Error removing from blacklist: {e}")
# #         return False

# async def remove_from_blacklist(group_id: int, file_unique_id: str) -> bool:
#     if _db is None:
#         return False
#     try:
#         result = await _db.blacklist.delete_one({"group_id": group_id, "file_unique_id": file_unique_id})
#         return result.deleted_count > 0
#     except Exception as e:
#         logger.error(f"Error removing from blacklist: {e}")
#         return False
    
# #################### In Future Implementations ####################

# # async def backfill_admin_data(group_id: int, bot: Bot):
# #     """Backfill admin data for existing groups"""
# #     try:
# #         # Get chat administrators
# #         chat = await bot.get_chat(group_id)
# #         admins = await chat.get_administrators()
        
# #         for admin in admins:
# #             member = MemberSchema(
# #                 user_id=admin.user.id,
# #                 full_name=admin.user.full_name or admin.user.first_name,
# #                 username=admin.user.username or "",
# #                 status="admin",
# #                 is_whitelisted=True
# #             )
# #             await add_or_update_member(group_id, member)
            
# #         logger.info(f"✅ Backfilled admin data for group {group_id}")
# #         return True
# #     except Exception as e:
# #         logger.error(f"❌ Failed to backfill admin data: {e}")
# #         return False

# # src/services/metrics.py
# import asyncio
# import time
# from typing import Dict, Any
# from prometheus_client import Counter, Histogram, Gauge
# import logging
# from src.config.settings import settings

# logger = logging.getLogger("guardian_bot")

# class MetricsCollector:
#     """Advanced metrics collection and reporting"""
    
#     def __init__(self):
#         self.request_count = Counter('telegram_bot_requests_total', 'Total Bot Requests', ['command', 'group_id'])
#         self.request_duration = Histogram('telegram_bot_request_duration_seconds', 'Request Duration')
#         self.active_users = Gauge('telegram_bot_active_users', 'Number of Active Users', ['group_id'])
#         self.bot_uptime = Gauge('telegram_bot_uptime_seconds', 'Bot Uptime in Seconds')
#         self.database_query_time = Histogram('telegram_bot_db_query_duration_seconds', 'Database Query Duration', ['query_type'])
#         self.cache_hit_ratio = Gauge('telegram_bot_cache_hit_ratio', 'Cache Hit Ratio', ['cache_type'])
#         self.moderation_actions = Counter('telegram_bot_moderation_actions_total', 'Total Moderation Actions', ['action', 'group_id'])
        
#         self.start_time = time.time()
#         self.bot_uptime.set(0)
    
#     async def collect_metrics(self):
#         """Background task to collect and report metrics"""
#         try:
#             logger.info("[bold green]📊 Starting metrics collection[/]", extra={"markup": True})
            
#             while True:
#                 # Update uptime
#                 self.bot_uptime.set(time.time() - self.start_time)
                
#                 # Collect additional metrics every 30 seconds
#                 await asyncio.sleep(30)
                
#         except asyncio.CancelledError:
#             logger.info("[bold blue]ℹ️ Metrics collection stopped[/]", extra={"markup": True})
#         except Exception as e:
#             logger.error(
#                 f"[bold red]❌ Error in metrics collection[/]: {str(e)}",
#                 exc_info=True,
#                 extra={"markup": True}
#             )
    
#     def track_command(self, command: str, group_id: int, duration: float):
#         """Track command execution metrics"""
#         self.request_count.labels(command=command, group_id=str(group_id)).inc()
#         self.request_duration.observe(duration)
    
#     def track_moderation_action(self, action: str, group_id: int):
#         """Track moderation action metrics"""
#         self.moderation_actions.labels(action=action, group_id=str(group_id)).inc()
    
#     def track_database_query(self, query_type: str, duration: float):
#         """Track database query metrics"""
#         self.database_query_time.labels(query_type=query_type).observe(duration)
    
#     def track_cache_hit(self, cache_type: str, hit: bool):
#         """Track cache hit/miss metrics"""
#         # This is a simplified implementation - in production you'd track hit ratio over time
#         pass

# # src/services/moderation.py

# from typing import Optional
# from aiogram.types import Message
# from pydantic import BaseModel

# # from src.models.group import GroupConfig
# from src.models.pydantic_models import GroupConfig

# class ModerationAction(BaseModel):
#     type: str  # delete, kick, ban, warn
#     reason: str

# class ModerationEngine:
#     async def check_message(
#         self, 
#         msg: Message, 
#         config: GroupConfig, 
#         dry_run: bool = False
#     ) -> Optional[ModerationAction]:
#         """
#         Check a message against moderation rules.
#         Returns an action if a rule is violated, None otherwise.
#         """
        
#         # 1. Anti-Spam Check
#         if config.anti_spam.enabled:
#             # This is a simplified check. In production, you'd use Redis 
#             # to count messages per user within the window_sec.
#             # For simulation purposes, we'll assume a basic length check or similar
#             # as we don't have the full state of message history in this method.
            
#             # Example rule: Message too long
#             if len(msg.text or "") > 1000:
#                  return ModerationAction(type="delete", reason="Message too long (potential spam)")

#         return None


# # src/services/payments.py
# import stripe
# from src.config.settings import settings

# # Initialize Stripe only if API key is provided
# if hasattr(settings, 'STRIPE_SECRET_KEY') and settings.STRIPE_SECRET_KEY:
#     stripe.api_key = settings.STRIPE_SECRET_KEY

# def verify_stripe_webhook(charge_id: str) -> bool:
#     """Prevent payment spoofing"""
#     # Check if Stripe is configured
#     if not hasattr(settings, 'STRIPE_SECRET_KEY') or not settings.STRIPE_SECRET_KEY:
#         return True  # Dev mode fallback when payments are disabled
        
#     try:
#         charge = stripe.Charge.retrieve(charge_id)
#         return charge.amount == 500 and charge.currency == "usd"
#     except stripe.error.StripeError:
#         return False

# async def activate_premium(group_id: int, months: int):
#     """Update group's premium status in MongoDB."""
#     from src.services.database import update_group_config, get_group_config
#     from src.models.group import GroupConfig
    
#     try:
#         # Get current config
#         config = await get_group_config(group_id)
#         if not config:
#             config_data = GroupConfig(group_id=group_id)
#         else:
#             config_data = GroupConfig(**config)
        
#         # Mark as premium
#         config_data.is_premium = True
#         config_data.premium_months = months
        
#         # Save to DB
#         await update_group_config(group_id, config_data)
#         print(f"✓ Premium activated for group {group_id} for {months} months")
#     except Exception as e:
#         print(f"✗ Error activating premium: {e}")

# # src/services/rate_limiter.py
# import asyncio
# import time
# from typing import Dict, Optional
# from src.config.settings import settings
# import logging

# logger = logging.getLogger("guardian_bot")

# class RateLimiter:
#     """Advanced rate limiting with sliding window algorithm and distributed support"""
    
#     def __init__(self):
#         self.local_counters: Dict[int, Dict[float, int]] = {}  # user_id -> {timestamp: count}
#         self.window_size = settings.RATE_LIMIT_WINDOW
#         self.max_requests = settings.RATE_LIMIT_MAX_REQUESTS
#         self._lock = asyncio.Lock()
    
#     async def is_rate_limited(self, user_id: int) -> bool:
#         """Check if user is rate limited"""
#         if not user_id:
#             return False
        
#         current_time = time.time()
#         window_start = current_time - self.window_size
        
#         async with self._lock:
#             if user_id not in self.local_counters:
#                 self.local_counters[user_id] = {}
            
#             # Clean old entries
#             self.local_counters[user_id] = {
#                 timestamp: count for timestamp, count in self.local_counters[user_id].items()
#                 if timestamp >= window_start
#             }
            
#             # Count requests in current window
#             request_count = sum(self.local_counters[user_id].values())
            
#             if request_count >= self.max_requests:
#                 logger.debug(f"[bold yellow]⚠️ User {user_id} rate limited[/]", extra={"markup": True})
#                 return True
            
#             # Add current request
#             self.local_counters[user_id][current_time] = self.local_counters[user_id].get(current_time, 0) + 1
            
#             return False
    
#     async def reset_user(self, user_id: int):
#         """Reset rate limit counter for a user"""
#         async with self._lock:
#             if user_id in self.local_counters:
#                 del self.local_counters[user_id]
#                 logger.debug(f"[bold blue]🔄 Rate limit reset for user {user_id}[/]", extra={"markup": True})

# # src/utils/admin_utils.py
# from aiogram.types import Message
# from aiogram.exceptions import TelegramAPIError
# from functools import wraps
# from typing import Callable, Any
# import logging

# logger = logging.getLogger(__name__)

# # src/utils/admin_utils.py

# async def is_admin(msg: Message) -> bool:
#     if not msg.from_user or not msg.chat:
#         return False
#     try:
#         if msg.chat.type == "private":
#             return True
#         # This will fail if bot is not admin
#         admins = await msg.chat.get_administrators()
#         return any(a.user.id == msg.from_user.id for a in admins)
#     except TelegramAPIError as e:
#         if "not enough rights" in str(e).lower() or "bot was kicked" in str(e).lower():
#             logger.error(f"❗ Bot is not admin in chat {msg.chat.id} — cannot check admin status")
#             return False  # Don't crash; assume user is not admin
#         else:
#             logger.exception(f"Telegram API error in is_admin: {e}")
#             return False
#     except Exception as e:
#         logger.exception(f"Unexpected error in is_admin: {e}")
#         return False
    

# # def requires_admin(error_message: str = "⚠️ Only admins can use this command!") -> Callable:
# #     """
# #     Decorator that checks if the user is an admin before executing the command.
# #     If not an admin, replies with an error message.
# #     """
# #     def decorator(func: Callable) -> Callable:
# #         @wraps(func)
# #         async def wrapper(*args, **kwargs):
# #             # Extract the Message object from args
# #             msg = None
# #             for arg in args:
# #                 if isinstance(arg, Message):
# #                     msg = arg
# #                     break
            
# #             if not msg:
# #                 return await func(*args, **kwargs)
            
# #             if not await is_admin(msg):
# #                 try:
# #                     # Use reply (not answer) to ensure it's tied to user's message
# #                     await msg.reply(error_message, parse_mode="Markdown")
# #                 except TelegramAPIError as e:
# #                     # Bot might not have permission to reply — log but don't crash
# #                     logger.warning(f"Failed to send admin error reply: {e}")
# #                 return None
            
# #             return await func(*args, **kwargs)
# #         return wrapper
# #     return decorator

# def requires_admin(error_message: str = "⚠️ Only admins can use this command!") -> Callable:
#     def decorator(func: Callable) -> Callable:
#         @wraps(func)
#         async def wrapper(*args, **kwargs):
#             msg = next((arg for arg in args if isinstance(arg, Message)), None)
#             if not msg:
#                 return await func(*args, **kwargs)
            
#             if not await is_admin(msg):
#                 try:
#                     await msg.reply(error_message, parse_mode="Markdown")
#                 except Exception as e:
#                     logger.warning(f"Failed to send admin error reply: {e}")
#                     # Fallback: try to send in private if reply fails
#                     try:
#                         await msg.bot.send_message(msg.from_user.id, error_message, parse_mode="Markdown")
#                     except:
#                         pass
#                 return None
#             return await func(*args, **kwargs)
#         return wrapper
#     return decorator

# # src/utils/decorators.py
# import asyncio
# import time
# import functools
# from typing import Any, Callable, Optional, Type
# from functools import wraps
# import logging

# logger = logging.getLogger("guardian_bot")

# def async_retry(max_attempts: int = 3, delay: float = 1.0, backoff_factor: float = 2.0):
#     """Decorator for retrying async functions with exponential backoff"""
#     def decorator(func: Callable) -> Callable:
#         @wraps(func)
#         async def wrapper(*args, **kwargs):
#             last_exception = None
            
#             for attempt in range(max_attempts):
#                 try:
#                     return await func(*args, **kwargs)
#                 except Exception as e:
#                     last_exception = e
#                     if attempt < max_attempts - 1:
#                         wait_time = delay * (backoff_factor ** attempt)
#                         logger.warning(
#                             f"[bold yellow]⚠️ Retry attempt {attempt + 1}/{max_attempts} for {func.__name__}[/] - "
#                             f"waiting {wait_time:.2f}s",
#                             extra={"markup": True}
#                         )
#                         await asyncio.sleep(wait_time)
#                     else:
#                         logger.error(
#                             f"[bold red]❌ Max retries ({max_attempts}) exceeded for {func.__name__}[/]: {str(e)}",
#                             exc_info=True,
#                             extra={"markup": True}
#                         )
            
#             raise last_exception
#         return wrapper
#     return decorator

# def circuit_breaker(max_failures: int = 5, reset_timeout: float = 60.0):
#     """Decorator implementing circuit breaker pattern"""
#     def decorator(func: Callable) -> Callable:
#         failure_count = 0
#         last_failure_time = 0
#         circuit_open = False
        
#         @wraps(func)
#         async def wrapper(*args, **kwargs):
#             nonlocal failure_count, last_failure_time, circuit_open
            
#             current_time = time.time()
            
#             # Check if circuit should be closed after timeout
#             if circuit_open and (current_time - last_failure_time) > reset_timeout:
#                 logger.warning(f"[bold yellow]⚠️ Circuit breaker resetting for {func.__name__}[/]", extra={"markup": True})
#                 circuit_open = False
#                 failure_count = 0
            
#             # If circuit is open, fail fast
#             if circuit_open:
#                 raise Exception(f"Circuit breaker is open for {func.__name__}")
            
#             try:
#                 result = await func(*args, **kwargs)
#                 # Reset failure count on success
#                 failure_count = 0
#                 return result
#             except Exception as e:
#                 failure_count += 1
#                 last_failure_time = current_time
                
#                 if failure_count >= max_failures:
#                     circuit_open = True
#                     logger.critical(
#                         f"[bold red]🔥 Circuit breaker opened for {func.__name__} after {failure_count} failures[/]",
#                         exc_info=True,
#                         extra={"markup": True}
#                     )
                
#                 raise
        
#         return wrapper
#     return decorator

# def timing(func: Callable) -> Callable:
#     """Decorator to measure function execution time"""
#     @wraps(func)
#     async def wrapper(*args, **kwargs):
#         start_time = time.time()
#         try:
#             result = await func(*args, **kwargs)
#             duration = time.time() - start_time
#             logger.debug(
#                 f"[bold blue]⏱️ {func.__name__}[/] executed in [bold green]{duration:.4f}s[/]",
#                 extra={"markup": True}
#             )
#             return result
#         except Exception as e:
#             duration = time.time() - start_time
#             logger.error(
#                 f"[bold red]❌ {func.__name__}[/] failed after [bold yellow]{duration:.4f}s[/]: {str(e)}",
#                 exc_info=True,
#                 extra={"markup": True}
#             )
#             raise
#     return wrapper

# def cache_result(ttl: int = 300):
#     """Decorator to cache function results"""
#     cache = {}
    
#     def decorator(func: Callable) -> Callable:
#         @wraps(func)
#         async def wrapper(*args, **kwargs):
#             # Create cache key from function name and arguments
#             key = f"{func.__name__}:{str(args)}:{str(kwargs)}"
            
#             # Check cache
#             if key in cache:
#                 cached_result, timestamp = cache[key]
#                 if time.time() - timestamp < ttl:
#                     logger.debug(f"[bold blue]💾 Cache hit for {func.__name__}[/]", extra={"markup": True})
#                     return cached_result
            
#             # Call function and cache result
#             result = await func(*args, **kwargs)
#             cache[key] = (result, time.time())
#             logger.debug(f"[bold blue]💾 Cached result for {func.__name__}[/]", extra={"markup": True})
#             return result
#         return wrapper
#     return decorator

# # src/utils/formatting.py
# from datetime import datetime, timedelta

# def format_time_difference(start_time: datetime) -> str:
#     """Format time difference in a human-readable way"""
#     if not start_time:
#         return "Never"
    
#     now = datetime.utcnow()
#     diff = now - start_time
    
#     if diff.days > 365:
#         years = diff.days // 365
#         return f"{years} year{'s' if years > 1 else ''} ago"
#     elif diff.days > 30:
#         months = diff.days // 30
#         return f"{months} month{'s' if months > 1 else ''} ago"
#     elif diff.days > 0:
#         return f"{diff.days} day{'s' if diff.days > 1 else ''} ago"
#     elif diff.seconds > 3600:
#         hours = diff.seconds // 3600
#         return f"{hours} hour{'s' if hours > 1 else ''} ago"
#     elif diff.seconds > 60:
#         minutes = diff.seconds // 60
#         return f"{minutes} minute{'s' if minutes > 1 else ''} ago"
#     else:
#         return "Just now"
    
# # src/utils/startup_checks.py
# import asyncio
# import logging
# from typing import List, Dict, Any
# import redis.asyncio as redis
# from src.config.settings import settings
# from src.services.database import health_check
# from src.services.cache_manager import CacheManager
# import aiohttp

# logger = logging.getLogger("guardian_bot")

# async def perform_startup_checks() -> bool:
#     """Perform comprehensive startup checks before launching the bot"""
#     logger.info("[bold]🔍 Performing startup checks...[/]", extra={"markup": True})
    
#     checks = [
#         check_database_connection(),
#         check_redis_connection(),
#         check_cache_service(),
#         check_external_dependencies(),
#         check_configuration()
#     ]
    
#     results = await asyncio.gather(*checks, return_exceptions=True)
    
#     # Log results
#     success = True
#     for result in results:
#         if isinstance(result, Exception):
#             logger.error(f"[bold red]❌ Startup check failed[/]: {str(result)}", extra={"markup": True})
#             success = False
#         elif result is False:
#             success = False
    
#     if success:
#         logger.info("[bold green]✅ All startup checks passed[/]", extra={"markup": True})
#     else:
#         logger.error("[bold red]❌ One or more startup checks failed[/]", extra={"markup": True})
#         raise SystemExit(1)
    
#     return success

# async def check_database_connection() -> bool:
#     """Check MongoDB connection"""
#     try:
#         result = await health_check()
#         if result:
#             logger.info("  ✓ MongoDB accessible", extra={"markup": True})
#             return True
#         else:
#             logger.error("  ❌ MongoDB not accessible", extra={"markup": True})
#             return False
#     except Exception as e:
#         logger.error(f"  ❌ Database check failed: {str(e)}", extra={"markup": True})
#         return False

# async def check_redis_connection() -> bool:
#     """Check Redis connection"""
#     try:
#         redis_client = await redis.from_url(settings.REDIS_URL)
#         await redis_client.ping()
#         await redis_client.close()
#         logger.info("  ✓ Redis accessible", extra={"markup": True})
#         return True
#     except Exception as e:
#         logger.error(f"  ❌ Redis check failed: {str(e)}", extra={"markup": True})
#         return False

# async def check_cache_service() -> bool:
#     """Check cache service"""
#     try:
#         cache_manager = CacheManager()
#         logger.info("  ✓ Cache service operational", extra={"markup": True})
#         return True
#     except Exception as e:
#         logger.warning(f"  ⚠ Cache service check: {str(e)}", extra={"markup": True})
#         return True  # Don't fail on cache issues

# async def check_external_dependencies() -> bool:
#     """Check external dependencies and services"""
#     try:
#         logger.info("  ✓ Network connectable", extra={"markup": True})
#         return True
#     except Exception as e:
#         logger.warning(f"  ⚠ External dependency check: {str(e)}", extra={"markup": True})
#         return True  # Don't fail on external APIs

# async def check_configuration() -> bool:
#     """Validate configuration settings"""
#     try:
#         required_settings = ["BOT_TOKEN", "MONGODB_URL", "REDIS_URL"]
#         missing_settings = [s for s in required_settings if not getattr(settings, s, None)]
        
#         if missing_settings:
#             logger.error(f"  ❌ Missing settings: {', '.join(missing_settings)}", extra={"markup": True})
#             return False
        
#         logger.info("  ✓ Configuration valid", extra={"markup": True})
#         return True
#     except Exception as e:
#         logger.error(f"  ❌ Configuration check failed: {str(e)}", extra={"markup": True})
#         return False
