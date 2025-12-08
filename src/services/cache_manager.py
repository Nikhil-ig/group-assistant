# src/services/cache_manager.py
import asyncio
import json
import time
from typing import Any, Optional, Dict, List, Union
import redis.asyncio as redis
from src.config.settings import settings
from src.utils.decorators import async_retry, circuit_breaker
import logging

logger = logging.getLogger("guardian_bot")

class CacheManager:
    """Advanced cache manager with multiple layers, TTL handling, and resilience patterns"""
    
    def __init__(self):
        self.redis = None
        self.memory_cache: Dict[str, Dict[str, Any]] = {}
        self.memory_ttl: Dict[str, float] = {}
        self.max_memory_items = 1000
        self.connection_attempts = 0
        self.max_connection_attempts = 5
        self._lock = asyncio.Lock()
    
    async def initialize(self) -> bool:
        """Initialize Redis connection with retry logic and fallback"""
        try:
            if self.redis:
                return True
                
            # Parse Redis URL
            redis_url = settings.REDIS_URL
            if settings.REDIS_SSL and redis_url.startswith("redis://"):
                redis_url = redis_url.replace("redis://", "rediss://", 1)
                
            connection_kwargs = {"decode_responses": True}
            
            # Handle password
            if settings.REDIS_PASSWORD:
                connection_kwargs["password"] = settings.REDIS_PASSWORD
            
            # Create connection with timeout
            self.redis = await redis.from_url(
                redis_url,
                **connection_kwargs,
                socket_timeout=5.0,
                socket_connect_timeout=5.0,
                health_check_interval=30
            )
            
            # Test connection
            await self.redis.ping()
            logger.info("[bold green]✅ Redis connection established[/]", extra={"markup": True})
            return True
            
        except Exception as e:
            self.connection_attempts += 1
            logger.warning(
                f"[bold yellow]⚠️ Redis connection attempt {self.connection_attempts}/{self.max_connection_attempts} failed[/]: {str(e)}",
                extra={"markup": True}
            )
            
            if self.connection_attempts >= self.max_connection_attempts:
                logger.error("[bold red]❌ Max Redis connection attempts reached. Continuing with memory cache only.[/]", extra={"markup": True})
                self.redis = None
            
            return False
    
    async def close(self):
        """Close Redis connection"""
        if self.redis:
            try:
                await self.redis.close()
                logger.info("[bold green]✅ Redis connection closed gracefully[/]", extra={"markup": True})
            except Exception as e:
                logger.warning(f"[bold yellow]⚠️ Error closing Redis connection[/]: {str(e)}", extra={"markup": True})
            finally:
                self.redis = None
    
    @async_retry(max_attempts=3, delay=0.5)
    @circuit_breaker(max_failures=5, reset_timeout=60)
    async def get(self, key: str, default: Any = None) -> Any:
        """Get value from cache with fallback to memory cache"""
        # Try Redis first
        try:
            if self.redis:
                value = await self.redis.get(key)
                if value is not None:
                    return json.loads(value)
        except Exception as e:
            logger.warning(f"[bold yellow]⚠️ Redis get failed for {key}[/]: {str(e)}", extra={"markup": True})
        
        # Fallback to memory cache
        async with self._lock:
            if key in self.memory_cache and time.time() < self.memory_ttl.get(key, 0):
                return self.memory_cache[key].get('value')
        
        return default
    
    @async_retry(max_attempts=3, delay=0.5)
    @circuit_breaker(max_failures=5, reset_timeout=60)
    async def set(self, key: str, value: Any, ttl: int = 300) -> bool:
        """Set value in cache with TTL"""
        try:
            serialized_value = json.dumps(value)
            
            # Set in Redis
            if self.redis:
                await self.redis.setex(key, ttl, serialized_value)
            
            # Set in memory cache
            async with self._lock:
                self.memory_cache[key] = {'value': value}
                self.memory_ttl[key] = time.time() + ttl
                
                # Cleanup old items if needed
                if len(self.memory_cache) > self.max_memory_items:
                    oldest_key = min(self.memory_ttl, key=self.memory_ttl.get)
                    self.memory_cache.pop(oldest_key, None)
                    self.memory_ttl.pop(oldest_key, None)
            
            return True
        except Exception as e:
            logger.error(f"[bold red]❌ Cache set failed for {key}[/]: {str(e)}", extra={"markup": True})
            return False
    
    @async_retry(max_attempts=3, delay=0.5)
    async def delete(self, key: str) -> bool:
        """Delete key from cache"""
        try:
            # Delete from Redis
            if self.redis:
                await self.redis.delete(key)
            
            # Delete from memory cache
            async with self._lock:
                self.memory_cache.pop(key, None)
                self.memory_ttl.pop(key, None)
            
            return True
        except Exception as e:
            logger.warning(f"[bold yellow]⚠️ Cache delete failed for {key}[/]: {str(e)}", extra={"markup": True})
            return False
    
    @async_retry(max_attempts=3, delay=0.5)
    async def get_list(self, key: str) -> List[Any]:
        """Get list from cache"""
        try:
            if self.redis:
                values = await self.redis.lrange(key, 0, -1)
                return [json.loads(v) for v in values if v is not None]
        except Exception as e:
            logger.warning(f"[bold yellow]⚠️ Redis get_list failed for {key}[/]: {str(e)}", extra={"markup": True})
        
        return []
    
    @async_retry(max_attempts=3, delay=0.5)
    async def add_to_list(self, key: str, value: Any, max_length: int = 1000) -> bool:
        """Add value to list in cache with max length"""
        try:
            serialized_value = json.dumps(value)
            
            if self.redis:
                await self.redis.lpush(key, serialized_value)
                await self.redis.ltrim(key, 0, max_length - 1)
            
            return True
        except Exception as e:
            logger.error(f"[bold red]❌ Cache add_to_list failed for {key}[/]: {str(e)}", extra={"markup": True})
            return False
    
    async def health_check(self) -> Dict[str, Any]:
        """Perform health check on cache system"""
        status = {
            "redis_connected": False,
            "memory_cache_size": len(self.memory_cache),
            "memory_cache_ttl_entries": len(self.memory_ttl)
        }
        
        try:
            if self.redis:
                await self.redis.ping()
                status["redis_connected"] = True
                status["redis_info"] = await self.redis.info()
        except Exception as e:
            logger.warning(f"[bold yellow]⚠️ Redis health check failed[/]: {str(e)}", extra={"markup": True})
        
        return status