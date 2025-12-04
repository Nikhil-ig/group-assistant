from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select
from typing import Optional, List
from datetime import datetime

from src.config.settings import settings
from src.models.group import Group, GroupConfig, Base

# Database Setup
engine = create_async_engine(settings.DB_URL, echo=False)
AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

async def get_group_config(session: AsyncSession, group_id: int) -> GroupConfig:
    """Get group config, creating default if not exists"""
    stmt = select(Group).where(Group.id == group_id)
    result = await session.execute(stmt)
    group = result.scalar_one_or_none()
    
    if not group:
        group = Group(id=group_id)
        session.add(group)
        await session.commit()
        await session.refresh(group)
        
    return group.to_pydantic()

async def update_welcome(session: AsyncSession, group_id: int, message: str):
    stmt = select(Group).where(Group.id == group_id)
    result = await session.execute(stmt)
    group = result.scalar_one_or_none()
    
    if group:
        group.welcome_msg = message
        await session.commit()

# Mock function for message retrieval (would normally connect to a message archive)
async def get_recent_messages(group_id: int, since: datetime) -> List:
    # In a real app, this would query a messages table
    return [] 
