from typing import List, Optional, Dict
from pydantic import BaseModel, Field
from sqlalchemy import Column, Integer, String, JSON, Boolean, BigInteger
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()

# Pydantic Models for JSON fields
class AntiSpamConfig(BaseModel):
    threshold: int = 5
    window_sec: int = 10
    enabled: bool = True

class GroupConfig(BaseModel):
    group_id: int
    welcome_msg: Optional[str] = None
    anti_spam: AntiSpamConfig = Field(default_factory=AntiSpamConfig)
    admins: List[int] = Field(default_factory=list)
    premium_active: bool = False
    
    class Config:
        from_attributes = True

# SQLAlchemy Model
class Group(Base):
    __tablename__ = "groups"
    
    id = Column(BigInteger, primary_key=True)
    group_name = Column(String)
    welcome_msg = Column(String, nullable=True)
    anti_spam_config = Column(JSON, default=lambda: AntiSpamConfig().model_dump())
    admin_ids = Column(JSON, default=list)
    is_premium = Column(Boolean, default=False)
    
    def to_pydantic(self) -> GroupConfig:
        return GroupConfig(
            group_id=self.id,
            welcome_msg=self.welcome_msg,
            anti_spam=AntiSpamConfig(**self.anti_spam_config),
            admins=self.admin_ids,
            premium_active=self.is_premium
        )
