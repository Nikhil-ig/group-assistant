# src/models/pydantic_models.py
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
from datetime import datetime

class AntiSpamConfig(BaseModel):
    threshold: int = 5
    window_sec: int = 10
    enabled: bool = True

class GroupConfig(BaseModel):
    group_id: int
    group_name: Optional[str] = "Unknown Group"
    welcome_msg: Optional[str] = None
    anti_spam_config: AntiSpamConfig = AntiSpamConfig()
    helpline_group_id: Optional[int] = None
    auto_delete_commands: bool = False
    night_mode_enabled: bool = False
    night_mode_start: int = 0
    night_mode_end: int = 7
    block_stickers: bool = False
    block_gifs: bool = False
    block_voice: bool = False
    block_links: bool = False
    log_channel_id: Optional[int] = None

class MemberSchema(BaseModel):
    user_id: int
    full_name: str
    username: Optional[str] = None
    status: str = "member"
    is_whitelisted: bool = False
    join_date: datetime

class BanSchema(BaseModel):
    user_id: int
    reason: str
    banned_at: datetime

class RuleSchema(BaseModel):
    id: int
    text: str
    created_at: datetime

class ChatMessageSchema(BaseModel):
    id: int
    user_id: int
    user_name: str
    text: str
    created_at: datetime
    is_admin_reply: bool = False