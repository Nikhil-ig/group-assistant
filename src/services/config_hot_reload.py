# src/services/config_hot_reload.py
import asyncio
import json
import hmac
import time
from typing import Dict, Any, Optional, List
import redis.asyncio as redis
from aiogram import Bot
from src.config.settings import settings
from src.services.database import get_group_config
from src.models.group import GroupConfig
from src.utils.decorators import async_retry, circuit_breaker
import logging

logger = logging.getLogger("guardian_bot")

class ConfigHotReloader:
    """Secure configuration hot-reloading system with Redis pub/sub"""
    
    def __init__(self):
        self.redis = None
        self.pubsub = None
        self.local_cache: Dict[int, Dict[str, Any]] = {}
        self.instance_id = settings.INSTANCE_ID or "unknown"
        self.secret_key = settings.HOTRELOAD_SECRET.encode()
        self._lock = asyncio.Lock()
        self._shutdown = False
        self._reconnect_attempts = 0
        self._max_reconnect_attempts = 10
        self._reconnect_delay = 5.0
    
    async def _ensure_redis_connection(self) -> bool:
        """Ensure Redis connection is established, reconnect if needed"""
        if self.redis and await self._is_redis_alive():
            return True
        
        # Try to reconnect if connection is lost
        if self._reconnect_attempts >= self._max_reconnect_attempts:
            logger.error("[bold red]❌ Max Redis reconnect attempts reached for hot-reloader[/]", extra={"markup": True})
            return False
        
        try:
            self._reconnect_attempts += 1
            logger.warning(
                f"[bold yellow]⚠️ Reconnecting to Redis for hot-reloader (attempt {self._reconnect_attempts}/{self._max_reconnect_attempts})[/]",
                extra={"markup": True}
            )
            
            # Close existing connection if exists
            if self.redis:
                try:
                    await self.redis.close()
                except:
                    pass
            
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
            
            self.redis = await redis.from_url(
                redis_url,
                **connection_kwargs
            )
            
            # Test connection
            await self.redis.ping()
            self._reconnect_attempts = 0
            logger.info("[bold green]✅ Redis connection re-established for hot-reloader[/]", extra={"markup": True})
            return True
            
        except Exception as e:
            logger.error(
                f"[bold red]❌ Redis reconnection failed for hot-reloader[/]: {str(e)}",
                exc_info=True,
                extra={"markup": True}
            )
            await asyncio.sleep(self._reconnect_delay)
            return False
    
    async def _is_redis_alive(self) -> bool:
        """Check if Redis connection is alive"""
        try:
            if not self.redis:
                return False
            await self.redis.ping()
            return True
        except Exception as e:
            logger.warning(f"[bold yellow]⚠️ Redis connection check failed[/]: {str(e)}", extra={"markup": True})
            return False
    
    @async_retry(max_attempts=3, delay=1.0)
    @circuit_breaker(max_failures=5, reset_timeout=60)
    async def start_listener(self):
        """Start listening for configuration updates"""
        try:
            if not await self._ensure_redis_connection():
                logger.error("[bold red]❌ Cannot start hot-reloader without Redis connection[/]", extra={"markup": True})
                return
            
            self.pubsub = self.redis.pubsub()
            await self.pubsub.subscribe("config:updates")
            
            logger.info("[bold green]✅ Config hot-reloader started[/]", extra={"markup": True})
            asyncio.create_task(self._message_handler())
            
        except Exception as e:
            logger.error(
                f"[bold red]❌ Failed to start config hot-reloader[/]: {str(e)}",
                exc_info=True,
                extra={"markup": True}
            )
            raise
    
    async def _message_handler(self):
        """Handle incoming configuration update messages"""
        try:
            while not self._shutdown:
                try:
                    if not await self._ensure_redis_connection():
                        await asyncio.sleep(self._reconnect_delay)
                        continue
                    
                    message = await self.pubsub.get_message(ignore_subscribe_messages=True, timeout=5.0)
                    
                    if message and message["type"] == "message":
                        try:
                            payload = json.loads(message["data"])
                            if self._verify_signature(payload):
                                await self._process_update(payload["group_id"])
                            else:
                                logger.warning("[bold yellow]⚠️ Invalid signature on config update message[/]", extra={"markup": True})
                        except json.JSONDecodeError:
                            logger.warning("[bold yellow]⚠️ Invalid JSON in config update message[/]", extra={"markup": True})
                        except Exception as e:
                            logger.error(
                                f"[bold red]❌ Error processing config update[/]: {str(e)}",
                                exc_info=True,
                                extra={"markup": True}
                            )
                    
                    # Periodic health check
                    if not await self._is_redis_alive():
                        logger.warning("[bold yellow]⚠️ Redis connection lost in message handler[/]", extra={"markup": True})
                except asyncio.TimeoutError:
                    continue
                except Exception as e:
                    logger.error(
                        f"[bold red]❌ Error in message handler[/]: {str(e)}",
                        exc_info=True,
                        extra={"markup": True}
                    )
                    await asyncio.sleep(1.0)
        
        except asyncio.CancelledError:
            logger.info("[bold blue]ℹ️ Config hot-reloader stopped[/]", extra={"markup": True})
        except Exception as e:
            logger.critical(
                f"[bold red]🔥 Critical error in message handler[/]: {str(e)}",
                exc_info=True,
                extra={"markup": True}
            )
        finally:
            try:
                if self.pubsub:
                    await self.pubsub.close()
                if self.redis:
                    await self.redis.close()
            except Exception as e:
                logger.warning(f"[bold yellow]⚠️ Error closing connections[/]: {str(e)}", extra={"markup": True})
    
    def _verify_signature(self, payload: Dict[str, Any]) -> bool:
        """Verify message signature to prevent tampering"""
        try:
            signature = payload.pop("signature", "")
            if not signature:
                return False
            
            expected = hmac.new(
                self.secret_key,
                json.dumps(payload, sort_keys=True).encode(),
                "sha256"
            ).hexdigest()
            
            return hmac.compare_digest(signature, expected)
        except Exception as e:
            logger.error(f"[bold red]❌ Signature verification failed[/]: {str(e)}", extra={"markup": True})
            return False
    
    @async_retry(max_attempts=3, delay=0.5)
    @circuit_breaker(max_failures=5, reset_timeout=30)
    async def publish_update(self, group_id: int, changed_key: str, admin_id: Optional[int] = None):
        """Publish configuration update to Redis"""
        try:
            if not await self._ensure_redis_connection():
                logger.warning("[bold yellow]⚠️ Skipping config update publish - no Redis connection[/]", extra={"markup": True})
                return
            
            payload = {
                "group_id": group_id,
                "changed_key": changed_key,
                "timestamp": time.time(),
                "source_instance": self.instance_id,
                "admin_id": admin_id
            }
            
            payload["signature"] = hmac.new(
                self.secret_key,
                json.dumps(payload, sort_keys=True).encode(),
                "sha256"
            ).hexdigest()
            
            await self.redis.publish("config:updates", json.dumps(payload))
            logger.debug(f"[bold blue]📤 Published config update for group {group_id}[/]", extra={"markup": True})
            
        except Exception as e:
            logger.error(
                f"[bold red]❌ Failed to publish config update for group {group_id}[/]: {str(e)}",
                exc_info=True,
                extra={"markup": True}
            )
            raise
    
    async def _process_update(self, group_id: int):
        """Process configuration update for a group"""
        async with self._lock:
            try:
                logger.info(f"[bold blue]🔄 Processing config update for group {group_id}[/]", extra={"markup": True})
                # Get fresh config from database
                config_data = await get_group_config(group_id)
                if config_data:
                    config = GroupConfig(**config_data)
                    # Update local cache
                    self.local_cache[group_id] = json.loads(config.model_dump_json())
                # Update Redis cache with TTL
                if await self._ensure_redis_connection():
                    await self.redis.setex(
                        f"config:{group_id}",
                        300,  # 5 minutes TTL
                        json.dumps(config.model_dump(mode='json'))
                    )
                # Clear related caches including admin cache
                await self._clear_related_caches(group_id)
                
                # Trigger admin backfill if needed
                # (This could be a separate process to avoid blocking)
                # TODO: Consider making this async without waiting
                logger.info(f"[bold green]✅ Config updated for group {group_id}[/]", extra={"markup": True})
                return config
            except Exception as e:
                logger.error(
                    f"[bold red]❌ Failed to process config update for group {group_id}[/]: {str(e)}",
                    exc_info=True,
                    extra={"markup": True}
                )
                raise
        
    async def _clear_related_caches(self, group_id: int):
        """Clear caches related to this group"""
        try:
            if await self._ensure_redis_connection():
                # Delete all keys starting with f"cache:{group_id}:"
                keys = await self.redis.keys(f"cache:{group_id}:*")
                if keys:
                    await self.redis.delete(*keys)
                    logger.debug(f"[bold blue]🧹 Cleared {len(keys)} related caches for group {group_id}[/]", extra={"markup": True})
        except Exception as e:
            logger.warning(f"[bold yellow]⚠️ Error clearing related caches[/]: {str(e)}", extra={"markup": True})
    
    @async_retry(max_attempts=3, delay=0.5)
    async def get_config(self, group_id: int) -> Optional[GroupConfig]:
        """Get configuration for a group with caching"""
        try:
            # Check local cache first
            if group_id in self.local_cache:
                cached_config = self.local_cache[group_id]
                return GroupConfig.model_validate(cached_config)
            
            # Check Redis cache
            if await self._ensure_redis_connection():
                cached = await self.redis.get(f"config:{group_id}")
                if cached:
                    config_data = json.loads(cached)
                    self.local_cache[group_id] = config_data
                    return GroupConfig.model_validate(config_data)
            
            # Fetch from database if not in cache (MongoDB now)
            config_data = await get_group_config(group_id)
            if config_data:
                config = GroupConfig(**config_data)
                # Update caches
                config_json = json.loads(config.model_dump_json())
                self.local_cache[group_id] = config_json
            
            if await self._ensure_redis_connection():
                await self.redis.setex(
                    f"config:{group_id}",
                    300,  # 5 minutes TTL
                    json.dumps(config_data)
                )
            
            return config
            
        except Exception as e:
            logger.error(
                f"[bold red]❌ Failed to get config for group {group_id}[/]: {str(e)}",
                exc_info=True,
                extra={"markup": True}
            )
            raise
    
    async def shutdown(self):
        """Graceful shutdown of the hot-reloader"""
        self._shutdown = True
        try:
            if self.pubsub:
                await self.pubsub.close()
            if self.redis:
                await self.redis.close()
            logger.info("[bold green]✅ Config hot-reloader shutdown complete[/]", extra={"markup": True})
        except Exception as e:
            logger.warning(f"[bold yellow]⚠️ Error during hot-reloader shutdown[/]: {str(e)}", extra={"markup": True})