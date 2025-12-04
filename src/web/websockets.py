import json
import asyncio
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from src.config.settings import settings
import redis.asyncio as redis

router = APIRouter()

@router.websocket("/ws/logs/{group_id}")
async def logs_websocket(websocket: WebSocket, group_id: int):
    await websocket.accept()
    
    # In a real app, verify token here
    # token = websocket.query_params.get("token")
    
    redis = redis.from_url(settings.REDIS_URL, decode_responses=True)
    pubsub = redis.pubsub()
    await pubsub.subscribe(f"group_logs:{group_id}")
    
    try:
        async for message in pubsub.listen():
            if message["type"] == "message":
                await websocket.send_text(message["data"])
    except WebSocketDisconnect:
        pass
    finally:
        await pubsub.unsubscribe(f"group_logs:{group_id}")
        await redis.close()
