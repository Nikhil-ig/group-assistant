# src/models/group.py

from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime, timezone


class AntiSpamConfig(BaseModel):
    threshold: int = 5
    window_sec: int = 10
    enabled: bool = True


class RuleSchema(BaseModel):
    text: str
    position: int = 0
    created_at: datetime = Field(default_factory=datetime.utcnow)


class GroupConfig(BaseModel):
    group_id: int
    group_name: Optional[str] = "Unknown Group"
    welcome_msg: Optional[str] = None
    anti_spam: AntiSpamConfig = Field(default_factory=AntiSpamConfig)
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
    is_premium: bool = False
    premium_months: int = 0
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    member_count: int = 0
    admins: List[int] = Field(default_factory=list)  # Add this field
    allow_whitelist_override: bool = True  # Allow whitelisted users to bypass restrictions
    default_restrictions: List[str] = Field(default_factory=list)  # Default restrictions for new members
    
    # Advanced settings features
    welcome_msg: Optional[str] = None
    rules: List[RuleSchema] = Field(default_factory=list)  
    log_channel_id: Optional[int] = None
    blacklist: List[str] = Field(default_factory=list)


    class Config:
        from_attributes = True


class MemberSchema(BaseModel):
    user_id: int
    full_name: str
    username: Optional[str] = None
    status: str = "member"
    is_whitelisted: bool = False
    join_date: datetime = Field(default_factory=datetime.utcnow)
    last_active: datetime = Field(default_factory=datetime.utcnow)
    message_count: int = 0
    # New fields for per-feature restrictions
    restricted_features: List[str] = Field(default_factory=list)  # e.g., ["links", "stickers", "gifs", "voice", "bio_links"]
    restriction_reason: Optional[str] = None
    restriction_set_by: Optional[int] = None
    restriction_set_at: Optional[datetime] = None


class BanSchema(BaseModel):
    user_id: int
    reason: str
    banned_at: datetime = Field(default_factory=datetime.utcnow)
    banned_by: Optional[int] = None


class WarningSchema(BaseModel):
    user_id: int
    admin_id: int
    reason: str
    created_at: datetime = Field(default_factory=datetime.utcnow)



class ChatMessageSchema(BaseModel):
    user_id: int
    user_name: str
    text: Optional[str] = None
    is_admin: bool = False
    is_deleted: bool = False
    created_at: datetime = Field(default_factory=datetime.utcnow)


class BlacklistedItemSchema(BaseModel):
    file_unique_id: str
    file_id: str
    type: str
    pack_name: Optional[str] = None
    pack_id: Optional[str] = None
    added_by: int
    created_at: datetime = Field(default_factory=datetime.utcnow)


class LogSchema(BaseModel):
    admin_id: int
    user_id: int
    action: str
    reason: str = "No reason provided"
    duration: Optional[int] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


