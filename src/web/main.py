# src/web/main.py
import os
import logging
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Dict, Any

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Telegram Group Assistant API",
    description="Backend for Telegram group management dashboard",
    version="1.0.0"
)

# Configure CORS (allow your dashboard to connect)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, replace with your actual dashboard URL
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Health check endpoint
@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "web-api",
        "version": "1.0.0"
    }

# Group settings model
class GroupSettings(BaseModel):
    welcome_msg: str = "?? Welcome {user}!"
    delete_links: bool = False
    delete_spam: bool = True
    spam_threshold: int = 5
    custom_commands: Dict[str, str] = {}

# Mock database (replace with real DB later)
GROUP_DB = {}

@app.get("/api/groups/{group_id}/settings")
async def get_group_settings(group_id: int):
    """Get group settings"""
    if group_id not in GROUP_DB:
        # Return default settings
        return GroupSettings()
    return GROUP_DB[group_id]

@app.post("/api/groups/{group_id}/settings")
async def update_group_settings(group_id: int, settings: GroupSettings):
    """Update group settings"""
    GROUP_DB[group_id] = settings
    return {"status": "success", "message": f"Settings updated for group {group_id}"}

@app.get("/api/groups/{group_id}/logs")
async def get_group_logs(group_id: int, limit: int = 50):
    """Get group action logs (mock data)"""
    return {
        "logs": [
            {
                "timestamp": "2024-01-15T10:30:00Z",
                "action": "WELCOME_SENT",
                "user": "JohnDoe",
                "details": "Welcome message sent to new member"
            },
            {
                "timestamp": "2024-01-15T10:25:00Z", 
                "action": "LINK_DELETED",
                "user": "Spammer123",
                "details": "Link deleted from message"
            }
        ][:limit]
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)