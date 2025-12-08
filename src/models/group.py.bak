
from sqlalchemy import Column, Integer, String, DateTime, Boolean, Text, ForeignKey, func, JSON, BigInteger
from sqlalchemy.orm import relationship
from .base import Base
from datetime import datetime

class Group(Base):
    __tablename__ = 'groups'
    __table_args__ = {'extend_existing': True}
    id = Column(BigInteger, primary_key=True)
    group_name = Column(String(255), nullable=False)
    welcome_msg = Column(Text, nullable=True)
    anti_spam_config = Column(JSON, nullable=True)
    helpline_group_id = Column(BigInteger, nullable=True)
    auto_delete_commands = Column(Boolean, default=True)
    night_mode_enabled = Column(Boolean, default=False)
    night_mode_start = Column(Integer, default=0)
    night_mode_end = Column(Integer, default=7)
    block_stickers = Column(Boolean, default=False)
    block_gifs = Column(Boolean, default=False)
    block_voice = Column(Boolean, default=False)
    block_links = Column(Boolean, default=False)
    log_channel_id = Column(BigInteger, nullable=True)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, onupdate=func.now())
    members = relationship("Member", back_populates="group", cascade="all, delete-orphan")
    bans = relationship("Ban", back_populates="group", cascade="all, delete-orphan")
    warnings = relationship("Warning", back_populates="group", cascade="all, delete-orphan")
    blacklisted_items = relationship("BlacklistedItem", back_populates="group", cascade="all, delete-orphan")
    chat_messages = relationship("ChatMessage", back_populates="group", cascade="all, delete-orphan")
    logs = relationship("Log", back_populates="group", cascade="all, delete-orphan")
    rules = relationship("Rule", back_populates="group", cascade="all, delete-orphan")
    def __repr__(self):
        return f"<Group {self.id}: {self.group_name}>"

class Member(Base):
    __tablename__ = 'members'
    id = Column(Integer, primary_key=True)
    group_id = Column(BigInteger, ForeignKey('groups.id'), nullable=False)
    user_id = Column(BigInteger, nullable=False)
    full_name = Column(String(255), nullable=False)
    username = Column(String(255), nullable=True)
    status = Column(String(50), default="member")
    is_whitelisted = Column(Boolean, default=False)
    join_date = Column(DateTime, default=func.now())
    last_active = Column(DateTime, default=func.now())
    message_count = Column(Integer, default=0)
    group = relationship("Group", back_populates="members")
    def __repr__(self):
        return f"<Member {self.user_id} in group {self.group_id}>"

class Ban(Base):
    __tablename__ = 'bans'
    id = Column(Integer, primary_key=True)
    group_id = Column(BigInteger, ForeignKey('groups.id'), nullable=False)
    user_id = Column(BigInteger, nullable=False)
    reason = Column(Text, nullable=False)
    banned_at = Column(DateTime, default=func.now())
    banned_by = Column(BigInteger, nullable=True)
    group = relationship("Group", back_populates="bans")
    def __repr__(self):
        return f"<Ban user {self.user_id} in group {self.group_id}>"

class Warning(Base):
    __tablename__ = 'warnings'
    id = Column(Integer, primary_key=True)
    group_id = Column(BigInteger, ForeignKey('groups.id'), nullable=False)
    user_id = Column(BigInteger, nullable=False)
    admin_id = Column(BigInteger, nullable=False)
    reason = Column(Text, nullable=False)
    created_at = Column(DateTime, default=func.now())
    group = relationship("Group", back_populates="warnings")
    def __repr__(self):
        return f"<Warning for user {self.user_id} in group {self.group_id}>"

class BlacklistedItem(Base):
    __tablename__ = 'blacklisted_items'
    id = Column(Integer, primary_key=True)
    group_id = Column(BigInteger, ForeignKey('groups.id'), nullable=False)
    file_unique_id = Column(String(255), nullable=False)
    file_id = Column(String(255), nullable=False)
    type = Column(String(50), nullable=False)
    pack_name = Column(String(255), nullable=True)
    pack_id = Column(String(255), nullable=True)
    added_by = Column(BigInteger, nullable=False)
    created_at = Column(DateTime, default=func.now())
    group = relationship("Group", back_populates="blacklisted_items")
    def __repr__(self):
        return f"<BlacklistedItem {self.file_unique_id} in group {self.group_id}>"

class ChatMessage(Base):
    __tablename__ = 'chat_messages'
    id = Column(Integer, primary_key=True)
    group_id = Column(BigInteger, ForeignKey('groups.id'), nullable=False)
    user_id = Column(BigInteger, nullable=False)
    user_name = Column(String(255), nullable=False)
    text = Column(Text, nullable=True)
    is_admin = Column(Boolean, default=False)
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime, default=func.now())
    group = relationship("Group", back_populates="chat_messages")
    def __repr__(self):
        return f"<ChatMessage {self.id} in group {self.group_id}>"

class Log(Base):
    __tablename__ = 'logs'
    __table_args__ = {'extend_existing': True}
    id = Column(Integer, primary_key=True)
    group_id = Column(BigInteger, ForeignKey('groups.id'), nullable=False)
    admin_id = Column(BigInteger, nullable=False)
    user_id = Column(BigInteger, nullable=False)
    action = Column(String(50), nullable=False)
    reason = Column(Text, nullable=False, default="No reason provided")
    duration = Column(Integer, nullable=True)
    timestamp = Column(DateTime, default=func.now(), nullable=False)
    group = relationship("Group", back_populates="logs")
    def __repr__(self):
        return f"<Log {self.id}: {self.action} on user {self.user_id} in group {self.group_id}>"

class Rule(Base):
    __tablename__ = 'rules'
    id = Column(Integer, primary_key=True)
    group_id = Column(BigInteger, ForeignKey('groups.id'), nullable=False)
    text = Column(Text, nullable=False)
    position = Column(Integer, default=0)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, onupdate=func.now())
    group = relationship("Group", back_populates="rules")
    def __repr__(self):
        return f"<Rule {self.id}: Group {self.group_id}>"
    def __repr__(self):
        return f"<ChatMessage {self.id} in group {self.group_id}>"

class Log(Base):
    __tablename__ = 'logs'
    
    id = Column(Integer, primary_key=True)
    group_id = Column(BigInteger, ForeignKey('groups.id'), nullable=False)
    user_id = Column(BigInteger, nullable=False)
    admin_id = Column(BigInteger, nullable=False)
    action = Column(String(50), nullable=False)
    reason = Column(Text, nullable=False, default="No reason provided")
    duration = Column(Integer, nullable=True)
    timestamp = Column(DateTime, default=func.now(), nullable=False)
    
    group = relationship("Group", back_populates="logs")
    
    def __repr__(self):
        return f"<Log {self.id}: {self.action} on user {self.user_id} in group {self.group_id}>"

class Rule(Base):
    __tablename__ = 'rules'
    
    id = Column(Integer, primary_key=True)
    group_id = Column(BigInteger, ForeignKey('groups.id'), nullable=False)
    text = Column(Text, nullable=False)
    position = Column(Integer, default=0)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, onupdate=func.now())
    
    group = relationship("Group", back_populates="rules")
    
    def __repr__(self):
        return f"<Rule {self.id}: Group {self.group_id}>"