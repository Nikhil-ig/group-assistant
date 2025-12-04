# import asyncio
# import json
# import os
# import hmac
# import time
# from typing import Dict, Any

# import redis.asyncio as redis
# from aiogram import Bot
# from sqlalchemy.ext.asyncio import AsyncSession

# from src.config.settings import settings
# from src.models.group import GroupConfig
# from src.services.database import get_group_config

# class ConfigHotReloader:
#     def __init__(self, bot: Bot, db_session: AsyncSession):
#         self.bot = bot
#         self.db = db_session
#         redis_kwargs = {"url": settings.REDIS_URL}
#         # Only include password if it is set (non‑empty)
#         if settings.REDIS_PASSWORD:
#             redis_kwargs["password"] = settings.REDIS_PASSWORD
#         # Only enable SSL if explicitly requested
#         if settings.REDIS_SSL:
#             redis_kwargs["ssl"] = True
#         self.redis = redis.from_url(**redis_kwargs)
#         self.pubsub = self.redis.pubsub()
#         self.local_cache: Dict[int, GroupConfig] = {}
#         self.instance_id = os.getenv("HOSTNAME", "unknown")
#         self.secret_key = settings.HOTRELOAD_SECRET.encode()

#     async def start_listener(self):
#         """Start listening for config updates in background"""
#         await self.pubsub.subscribe("config:updates")
#         asyncio.create_task(self._message_handler())

#     async def _message_handler(self):
#         async for message in self.pubsub.listen():
#             if message["type"] == "message":
#                 try:
#                     payload = json.loads(message["data"])
#                     if self._verify_signature(payload):
#                         await self._process_update(payload["group_id"])
#                 except Exception as e:
#                     await self._log_error(f"Hot-reload failed: {str(e)}")

#     def _verify_signature(self, payload: dict) -> bool:
#         """Verify message authenticity"""
#         signature = payload.pop("signature", "")
#         expected = hmac.new(
#             self.secret_key,
#             json.dumps(payload, sort_keys=True).encode(),
#             "sha256"
#         ).hexdigest()
#         return hmac.compare_digest(signature, expected)

#     async def publish_update(self, group_id: int, changed_key: str):
#         """Publish config change to cluster"""
#         payload = {
#             "group_id": group_id,
#             "changed_key": changed_key,
#             "timestamp": time.time(),
#             "source_instance": self.instance_id
#         }
#         payload["signature"] = hmac.new(
#             self.secret_key,
#             json.dumps(payload, sort_keys=True).encode(),
#             "sha256"
#         ).hexdigest()
        
#         await self.redis.publish("config:updates", json.dumps(payload))

#     async def _process_update(self, group_id: int):
#         """Invalidate cache and reload config"""
#         self.local_cache.pop(group_id, None)
        
#         # Fetch from DB
#         config = await get_group_config(self.db, group_id)
#         self.local_cache[group_id] = config
        
#         # Update Redis cache
#         await self.redis.setex(
#             f"config:{group_id}",
#             300,
#             config.model_dump_json()
#         )
        
#         # Notify admins
#         await self._notify_admins(group_id)

#     async def get_config(self, group_id: int) -> GroupConfig:
#         """Get config with cache fallback"""
#         if group_id in self.local_cache:
#             return self.local_cache[group_id]
        
#         # Try Redis
#         cached = await self.redis.get(f"config:{group_id}")
#         if cached:
#             config = GroupConfig.model_validate_json(cached)
#             self.local_cache[group_id] = config
#             return config
        
#         # Fetch from DB
#         config = await get_group_config(self.db, group_id)
#         self.local_cache[group_id] = config
#         await self.redis.setex(f"config:{group_id}", 300, config.model_dump_json())
#         return config

#     async def _log_error(self, message: str):
#         # In production, use a proper logger
#         print(f"ERROR: {message}")

#     async def _notify_admins(self, group_id: int):
#         # Notify admins about the reload
#         # This would require getting admin IDs from the config and sending messages
#         try:
#             config = await self.get_config(group_id)
#             for admin_id in config.admins:
#                 try:
#                     await self.bot.send_message(admin_id, f"? Config reloaded for group {group_id}")
#                 except Exception:
#                     pass
#         except Exception as e:
#             await self._log_error(f"Failed to notify admins: {e}")


import asyncio
import json
import os
import hmac
import time
from typing import Dict, Any

import redis.asyncio as redis
from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncSession

from src.config.settings import settings
from src.models.group import GroupConfig
from src.services.database import get_group_config


class ConfigHotReloader:
    # def __init__(self, bot: Bot, db_session: AsyncSession):
    #     self.bot = bot
    #     self.db = db_session

    #     # --- FIX: Handle empty/null Redis password correctly ---
    #     redis_password = settings.REDIS_PASSWORD
    #     if not redis_password:      # empty string, None ? disable auth
    #         redis_password = None

    #     # Parse URL manually to avoid from_url auto-auth
    #     self.redis = redis.Redis.from_url(
    #         settings.REDIS_URL,
    #         password=redis_password,
    #         ssl=settings.REDIS_SSL,
    #         decode_responses=True,
    #     )

    #     self.pubsub = self.redis.pubsub()
    #     self.local_cache: Dict[int, GroupConfig] = {}
    #     self.instance_id = os.getenv("HOSTNAME", "unknown")
    #     self.secret_key = settings.HOTRELOAD_SECRET.encode()

    def __init__(self, bot: Bot, db_session: AsyncSession):
        self.bot = bot
        self.db = db_session

        redis_url = settings.REDIS_URL

        # Apply SSL via URL
        if settings.REDIS_SSL and redis_url.startswith("redis://"):
            redis_url = redis_url.replace("redis://", "rediss://", 1)

        # Extract password from URL (if any)
        parsed = redis.ConnectionPool.from_url(redis_url)
        url_password = parsed.connection_kwargs.get("password")

        # Final password decision:
        # - If URL already contains password ? use it
        # - If settings password exists ? use it
        # - If both empty ? DO NOT SEND password (fixes your error)
        final_password = url_password or (settings.REDIS_PASSWORD or None)

        # If no password at all ? do not pass password parameter
        if final_password:
            self.redis = redis.Redis.from_url(
                redis_url,
                password=final_password,
                decode_responses=True,
            )
        else:
            self.redis = redis.Redis.from_url(
                redis_url,
                decode_responses=True,
            )

        self.pubsub = self.redis.pubsub()
        self.local_cache = {}
        self.instance_id = os.getenv("HOSTNAME", "unknown")
        self.secret_key = settings.HOTRELOAD_SECRET.encode()

    # === FIX 1: Handle empty Redis password correctly ===
        redis_password = settings.REDIS_PASSWORD or None

    # === FIX 2: Build URL & handle SSL by converting redis:// → rediss:// ===
        redis_url = settings.REDIS_URL

        if settings.REDIS_SSL:
            if redis_url.startswith("redis://"):
                redis_url = redis_url.replace("redis://", "rediss://", 1)

        # === FIX 3: Create Redis client WITHOUT passing ssl= keyword ===
        self.redis = redis.Redis.from_url(
            redis_url,
            password=redis_password,
            decode_responses=True,
        )

        self.pubsub = self.redis.pubsub()
        self.local_cache: Dict[int, GroupConfig] = {}
        self.instance_id = os.getenv("HOSTNAME", "unknown")
        self.secret_key = settings.HOTRELOAD_SECRET.encode()


    # --------------------------
    # START LISTENING
    # --------------------------
    async def start_listener(self):
        await self.pubsub.subscribe("config:updates")
        asyncio.create_task(self._message_handler())

    # --------------------------
    # MESSAGE HANDLER
    # --------------------------
    async def _message_handler(self):
        async for message in self.pubsub.listen():
            if message["type"] != "message":
                continue

            try:
                payload = json.loads(message["data"])
                if self._verify_signature(payload):
                    await self._process_update(payload["group_id"])
            except Exception as e:
                await self._log_error(f"Hot-reload failed: {e}")

    # --------------------------
    # SIGNATURE VERIFY
    # --------------------------
    def _verify_signature(self, payload: dict) -> bool:
        signature = payload.pop("signature", "")
        expected = hmac.new(
            self.secret_key,
            json.dumps(payload, sort_keys=True).encode(),
            "sha256",
        ).hexdigest()

        return hmac.compare_digest(signature, expected)

    # --------------------------
    # PUBLISH UPDATE
    # --------------------------
    async def publish_update(self, group_id: int, changed_key: str):
        payload = {
            "group_id": group_id,
            "changed_key": changed_key,
            "timestamp": time.time(),
            "source_instance": self.instance_id,
        }

        payload["signature"] = hmac.new(
            self.secret_key,
            json.dumps(payload, sort_keys=True).encode(),
            "sha256",
        ).hexdigest()

        await self.redis.publish("config:updates", json.dumps(payload))

    # --------------------------
    # PROCESS UPDATE
    # --------------------------
    async def _process_update(self, group_id: int):
        self.local_cache.pop(group_id, None)

        config = await get_group_config(self.db, group_id)
        self.local_cache[group_id] = config

        await self.redis.setex(
            f"config:{group_id}",
            300,
            config.model_dump_json(),
        )

        await self._notify_admins(group_id)

    # --------------------------
    # GET CONFIG
    # --------------------------
    async def get_config(self, group_id: int) -> GroupConfig:
        if group_id in self.local_cache:
            return self.local_cache[group_id]

        cached = await self.redis.get(f"config:{group_id}")
        if cached:
            config = GroupConfig.model_validate_json(cached)
            self.local_cache[group_id] = config
            return config

        config = await get_group_config(self.db, group_id)
        self.local_cache[group_id] = config

        await self.redis.setex(
            f"config:{group_id}",
            300,
            config.model_dump_json(),
        )

        return config

    # --------------------------
    # LOG ERROR
    # --------------------------
    async def _log_error(self, message: str):
        print(f"ERROR: {message}")

    # --------------------------
    # NOTIFY ADMINS
    # --------------------------
    async def _notify_admins(self, group_id: int):
        try:
            config = await self.get_config(group_id)

            for admin_id in config.admins:
                try:
                    await self.bot.send_message(
                        admin_id,
                        f"?? Config reloaded for group {group_id}",
                    )
                except Exception:
                    pass
        except Exception as e:
            await self._log_error(f"Failed to notify admins: {e}")
