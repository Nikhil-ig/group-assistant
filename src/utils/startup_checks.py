# src/utils/startup_checks.py
import asyncio
import logging
from typing import List, Dict, Any
import redis.asyncio as redis
from sqlalchemy import text
from src.config.settings import settings
from src.services.database import engine
from src.services.cache_manager import CacheManager
import aiohttp

logger = logging.getLogger("guardian_bot")

async def perform_startup_checks() -> bool:
    """Perform comprehensive startup checks before launching the bot"""
    logger.info("[bold]🔍 Performing startup health checks...[/]", extra={"markup": True})
    
    checks = [
        check_database_connection(),
        check_redis_connection(),
        check_cache_service(),
        check_external_dependencies(),
        check_configuration()
    ]
    
    results = await asyncio.gather(*checks, return_exceptions=True)
    
    # Log results
    success = True
    for result in results:
        if isinstance(result, Exception):
            logger.error(f"[bold red]❌ Startup check failed[/]: {str(result)}", extra={"markup": True})
            success = False
        elif result is False:
            success = False
    
    if success:
        logger.info("[bold green]✅ All startup checks passed successfully[/]", extra={"markup": True})
    else:
        logger.error("[bold red]❌ One or more startup checks failed[/]", extra={"markup": True})
        raise SystemExit(1)
    
    return success

async def check_database_connection() -> bool:
    """Check database connection and basic connectivity"""
    try:
        async with engine.connect() as conn:
            result = await conn.execute(text("SELECT 1"))
            if result.scalar() != 1:
                raise Exception("Database returned unexpected value")
        
        logger.debug("[bold green]✅ Database connection successful[/]", extra={"markup": True})
        return True
    except Exception as e:
        logger.error(f"[bold red]❌ Database connection failed[/]: {str(e)}", exc_info=True, extra={"markup": True})
        raise Exception(f"Database connection failed: {str(e)}")

async def check_redis_connection() -> bool:
    """Check Redis connection"""
    try:
        # Build Redis URL with SSL support
        redis_url = settings.REDIS_URL
        if settings.REDIS_SSL and redis_url.startswith("redis://"):
            redis_url = redis_url.replace("redis://", "rediss://", 1)
        
        # Create connection with proper authentication
        connection_kwargs = {
            "decode_responses": True,
            "socket_timeout": 5.0,
            "socket_connect_timeout": 5.0
        }
        
        if settings.REDIS_PASSWORD:
            connection_kwargs["password"] = settings.REDIS_PASSWORD
        
        redis_client = await redis.from_url(
            redis_url,
            **connection_kwargs
        )
        
        # Test connection
        await redis_client.ping()
        await redis_client.close()
        
        logger.debug("[bold green]✅ Redis connection successful[/]", extra={"markup": True})
        return True
    except Exception as e:
        logger.error(f"[bold red]❌ Redis connection failed[/]: {str(e)}", exc_info=True, extra={"markup": True})
        raise Exception(f"Redis connection failed: {str(e)}")

async def check_cache_service() -> bool:
    """Check cache service health"""
    try:
        cache_manager = CacheManager()
        await cache_manager.initialize()
        health = await cache_manager.health_check()
        
        if health.get("redis_connected") or health.get("memory_cache_size", 0) > 0:
            logger.debug("[bold green]✅ Cache service operational[/]", extra={"markup": True})
            return True
        else:
            raise Exception("Cache service not operational")
    except Exception as e:
        logger.error(f"[bold red]❌ Cache service check failed[/]: {str(e)}", exc_info=True, extra={"markup": True})
        raise Exception(f"Cache service check failed: {str(e)}")

async def check_external_dependencies() -> bool:
    """Check external dependencies and services"""
    try:
        async with aiohttp.ClientSession() as session:
            # Check Telegram API connectivity
            async with session.get(f"https://api.telegram.org/bot{settings.BOT_TOKEN}/getMe", timeout=10) as response:
                if response.status != 200:
                    raise Exception(f"Telegram API returned status {response.status}")
                
                data = await response.json()
                if not data.get("ok", False):
                    raise Exception(f"Telegram API returned error: {data.get('description', 'Unknown error')}")
        
        logger.debug("[bold green]✅ External dependencies operational[/]", extra={"markup": True})
        return True
    except Exception as e:
        logger.error(f"[bold red]❌ External dependencies check failed[/]: {str(e)}", exc_info=True, extra={"markup": True})
        raise Exception(f"External dependencies check failed: {str(e)}")

async def check_configuration() -> bool:
    """Validate configuration settings"""
    try:
        required_settings = [
            "BOT_TOKEN",
            "DB_URL",
            "REDIS_URL",
            "HOTRELOAD_SECRET"
        ]
        
        missing_settings = [setting for setting in required_settings if not getattr(settings, setting, None)]
        
        if missing_settings:
            raise Exception(f"Missing required settings: {', '.join(missing_settings)}")
        
        # Validate bot token format
        if not settings.BOT_TOKEN or len(settings.BOT_TOKEN) < 10:
            raise Exception("Invalid BOT_TOKEN format")
        
        # Validate database URL
        if not settings.DB_URL.startswith(("postgresql", "postgres")):
            raise Exception("Invalid DB_URL format - must be PostgreSQL")
        
        logger.debug("[bold green]✅ Configuration valid[/]", extra={"markup": True})
        return True
    except Exception as e:
        logger.error(f"[bold red]❌ Configuration check failed[/]: {str(e)}", exc_info=True, extra={"markup": True})
        raise Exception(f"Configuration check failed: {str(e)}")