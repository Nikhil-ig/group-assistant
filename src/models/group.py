from typing import List, Optional, Dict
from pydantic import BaseModel, Field
from sqlalchemy import Column, Integer, String, JSON, Boolean, BigInteger, ForeignKey, DateTime, Text
from sqlalchemy.orm import relationship
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime

Base = declarative_base()

# --- Pydantic Models ---

class AntiSpamConfig(BaseModel):
    threshold: int = 5
    window_sec: int = 10
    enabled: bool = True

class MemberSchema(BaseModel):
    user_id: int
    full_name: str
    username: Optional[str] = None
    status: str = "member"  # member, admin, restricted, left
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

class GroupConfig(BaseModel):
    group_id: int
    group_name: Optional[str] = "Unknown Group"
    welcome_msg: Optional[str] = None
    anti_spam: AntiSpamConfig = Field(default_factory=AntiSpamConfig)
    admins: List[int] = Field(default_factory=list)
    premium_active: bool = False
    helpline_group_id: Optional[int] = None
    helpline_group_id: Optional[int] = None
    auto_delete_commands: bool = False
    
    # Moderation
    night_mode_enabled: bool = False
    night_mode_start: int = 0
    night_mode_end: int = 7
    block_stickers: bool = False
    block_gifs: bool = False
    block_voice: bool = False
    block_links: bool = False
    
    class Config:
        from_attributes = True

# --- SQLAlchemy Models ---

class Group(Base):
    __tablename__ = "groups"
    
    id = Column(BigInteger, primary_key=True)
    group_name = Column(String, default="Unknown Group")
    welcome_msg = Column(String, nullable=True)
    anti_spam_config = Column(JSON, default=lambda: AntiSpamConfig().model_dump())
    admin_ids = Column(JSON, default=list)
    is_premium = Column(Boolean, default=False)
    
    # New Fields
    helpline_group_id = Column(BigInteger, nullable=True)
    auto_delete_commands = Column(Boolean, default=False)
    
    # Moderation Config
    night_mode_enabled = Column(Boolean, default=False)
    night_mode_start = Column(Integer, default=0) # 0 = 12 AM
    night_mode_end = Column(Integer, default=7)   # 7 = 7 AM
    
    block_stickers = Column(Boolean, default=False)
    block_gifs = Column(Boolean, default=False)
    block_voice = Column(Boolean, default=False)
    block_links = Column(Boolean, default=False)

    # Relationships
    members = relationship("Member", back_populates="group", cascade="all, delete-orphan")
    bans = relationship("Ban", back_populates="group", cascade="all, delete-orphan")
    rules = relationship("Rule", back_populates="group", cascade="all, delete-orphan")
    chat_history = relationship("ChatMessage", back_populates="group", cascade="all, delete-orphan")
    warnings = relationship("Warning", back_populates="group", cascade="all, delete-orphan")
    blacklisted_items = relationship("BlacklistedItem", back_populates="group", cascade="all, delete-orphan")
    
    # Logging
    log_channel_id = Column(BigInteger, nullable=True)
    
    def to_pydantic(self) -> "GroupConfig":
        return GroupConfig(
            group_id=self.id,
            group_name=self.group_name,
            welcome_msg=self.welcome_msg,
            anti_spam=AntiSpamConfig(**self.anti_spam_config),
            admins=self.admin_ids,
            premium_active=self.is_premium,
            helpline_group_id=self.helpline_group_id,
            auto_delete_commands=self.auto_delete_commands,
            night_mode_enabled=self.night_mode_enabled,
            night_mode_start=self.night_mode_start,
            night_mode_end=self.night_mode_end,
            block_stickers=self.block_stickers,
            block_gifs=self.block_gifs,
            block_voice=self.block_voice,
            block_links=self.block_links,
            log_channel_id=self.log_channel_id
        )

class Member(Base):
    __tablename__ = "members"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    group_id = Column(BigInteger, ForeignKey("groups.id"))
    user_id = Column(BigInteger)
    full_name = Column(String)
    username = Column(String, nullable=True)
    status = Column(String, default="member")
    is_whitelisted = Column(Boolean, default=False)
    join_date = Column(DateTime, default=datetime.utcnow)
    
    group = relationship("Group", back_populates="members")

class Ban(Base):
    __tablename__ = "bans"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    group_id = Column(BigInteger, ForeignKey("groups.id"))
    user_id = Column(BigInteger)
    reason = Column(String)
    banned_at = Column(DateTime, default=datetime.utcnow)
    
    group = relationship("Group", back_populates="bans")

class Rule(Base):
    __tablename__ = "rules"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    group_id = Column(BigInteger, ForeignKey("groups.id"))
    text = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    group = relationship("Group", back_populates="rules")

class ChatMessage(Base):
    __tablename__ = "chat_messages"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    group_id = Column(BigInteger, ForeignKey("groups.id"))
    user_id = Column(BigInteger)
    user_name = Column(String)
    text = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    is_admin_reply = Column(Boolean, default=False)
    
    group = relationship("Group", back_populates="chat_history")

class Warning(Base):
    __tablename__ = "warnings"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    group_id = Column(BigInteger, ForeignKey("groups.id"))
    user_id = Column(BigInteger)
    reason = Column(String)
    admin_id = Column(BigInteger)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    group = relationship("Group", back_populates="warnings")

class BlacklistedItem(Base):
    __tablename__ = "blacklisted_items"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    group_id = Column(BigInteger, ForeignKey("groups.id"))
    file_unique_id = Column(String) # For stickers/GIFs
    type = Column(String) # 'sticker' or 'gif'
    added_by = Column(BigInteger)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    group = relationship("Group", back_populates="blacklisted_items")
