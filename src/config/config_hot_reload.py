import asyncio
import json
import os
import hmac
import time
from typing import Dict, Any

import aioredis
from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncSession

from src.config.settings import settings
from src.models.group import GroupConfig
from src.services.database import get_group_config

class ConfigHotReloader:
    def __init__(self, bot: Bot, db_session: AsyncSession):
        self.bot = bot
        self.db = db_session
        self.redis = aioredis.from_url(
            settings.REDIS_URL,
            password=settings.REDIS_PASSWORD,
            ssl=settings.REDIS_SSL
        )
        self.pubsub = self.redis.pubsub()
        self.local_cache: Dict[int, GroupConfig] = {}
        self.instance_id = os.getenv("HOSTNAME", "unknown")
        self.secret_key = settings.HOTRELOAD_SECRET.encode()

    async def start_listener(self):
        """Start listening for config updates in background"""
        await self.pubsub.subscribe("config:updates")
        asyncio.create_task(self._message_handler())

    async def _message_handler(self):
        async for message in self.pubsub.listen():
            if message["type"] == "message":
                try:
                    payload = json.loads(message["data"])
                    if self._verify_signature(payload):
                        await self._process_update(payload["group_id"])
                except Exception as e:
                    await self._log_error(f"Hot-reload failed: {str(e)}")

    def _verify_signature(self, payload: dict) -> bool:
        """Verify message authenticity"""
        signature = payload.pop("signature", "")
        expected = hmac.new(
            self.secret_key,
            json.dumps(payload, sort_keys=True).encode(),
            "sha256"
        ).hexdigest()
        return hmac.compare_digest(signature, expected)

    async def publish_update(self, group_id: int, changed_key: str):
        """Publish config change to cluster"""
        payload = {
            "group_id": group_id,
            "changed_key": changed_key,
            "timestamp": time.time(),
            "source_instance": self.instance_id
        }
        payload["signature"] = hmac.new(
            self.secret_key,
            json.dumps(payload, sort_keys=True).encode(),
            "sha256"
        ).hexdigest()
        
        await self.redis.publish("config:updates", json.dumps(payload))

    async def _process_update(self, group_id: int):
        """Invalidate cache and reload config"""
        self.local_cache.pop(group_id, None)
        
        # Fetch from DB
        config = await get_group_config(self.db, group_id)
        self.local_cache[group_id] = config
        
        # Update Redis cache
        await self.redis.setex(
            f"config:{group_id}",
            300,
            config.model_dump_json()
        )
        
        # Notify admins
        await self._notify_admins(group_id)

    async def get_config(self, group_id: int) -> GroupConfig:
        """Get config with cache fallback"""
        if group_id in self.local_cache:
            return self.local_cache[group_id]
        
        # Try Redis
        cached = await self.redis.get(f"config:{group_id}")
        if cached:
            config = GroupConfig.model_validate_json(cached)
            self.local_cache[group_id] = config
            return config
        
        # Fetch from DB
        config = await get_group_config(self.db, group_id)
        self.local_cache[group_id] = config
        await self.redis.setex(f"config:{group_id}", 300, config.model_dump_json())
        return config