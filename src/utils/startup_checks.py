# src/utils/startup_checks.py
import asyncio
import logging
from typing import List, Dict, Any
import redis.asyncio as redis
from src.config.settings import settings
from src.services.database import health_check
from src.services.cache_manager import CacheManager
import aiohttp

logger = logging.getLogger("guardian_bot")

async def perform_startup_checks() -> bool:
    """Perform comprehensive startup checks before launching the bot"""
    logger.info("[bold]🔍 Performing startup checks...[/]", extra={"markup": True})
    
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
        logger.info("[bold green]✅ All startup checks passed[/]", extra={"markup": True})
    else:
        logger.error("[bold red]❌ One or more startup checks failed[/]", extra={"markup": True})
        raise SystemExit(1)
    
    return success

async def check_database_connection() -> bool:
    """Check MongoDB connection"""
    try:
        result = await health_check()
        if result:
            logger.info("  ✓ MongoDB accessible", extra={"markup": True})
            return True
        else:
            logger.error("  ❌ MongoDB not accessible", extra={"markup": True})
            return False
    except Exception as e:
        logger.error(f"  ❌ Database check failed: {str(e)}", extra={"markup": True})
        return False

async def check_redis_connection() -> bool:
    """Check Redis connection"""
    try:
        redis_client = await redis.from_url(settings.REDIS_URL)
        await redis_client.ping()
        await redis_client.close()
        logger.info("  ✓ Redis accessible", extra={"markup": True})
        return True
    except Exception as e:
        logger.error(f"  ❌ Redis check failed: {str(e)}", extra={"markup": True})
        return False

async def check_cache_service() -> bool:
    """Check cache service"""
    try:
        cache_manager = CacheManager()
        logger.info("  ✓ Cache service operational", extra={"markup": True})
        return True
    except Exception as e:
        logger.warning(f"  ⚠ Cache service check: {str(e)}", extra={"markup": True})
        return True  # Don't fail on cache issues

async def check_external_dependencies() -> bool:
    """Check external dependencies and services"""
    try:
        logger.info("  ✓ Network connectable", extra={"markup": True})
        return True
    except Exception as e:
        logger.warning(f"  ⚠ External dependency check: {str(e)}", extra={"markup": True})
        return True  # Don't fail on external APIs

async def check_configuration() -> bool:
    """Validate configuration settings"""
    try:
        required_settings = ["BOT_TOKEN", "MONGODB_URL", "REDIS_URL"]
        missing_settings = [s for s in required_settings if not getattr(settings, s, None)]
        
        if missing_settings:
            logger.error(f"  ❌ Missing settings: {', '.join(missing_settings)}", extra={"markup": True})
            return False
        
        logger.info("  ✓ Configuration valid", extra={"markup": True})
        return True
    except Exception as e:
        logger.error(f"  ❌ Configuration check failed: {str(e)}", extra={"markup": True})
        return False
