# # src/services/database.py

# from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
# from sqlalchemy.orm import sessionmaker
# from sqlalchemy import select, desc
# from typing import Optional, List
# from datetime import datetime, timedelta
# import random

# from src.config.settings import settings
# from src.models.group import (
#     Group, GroupConfig, Base, Member, Ban, Rule, ChatMessage,
#     MemberSchema, BanSchema, RuleSchema, ChatMessageSchema
# )

# # Database Setup
# engine = create_async_engine(settings.DB_URL, echo=False)
# AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

# async def init_db():
#     try:
#         async with engine.begin() as conn:
#             await conn.run_sync(Base.metadata.create_all)
#     except (OSError, Exception) as e:
#         import sys
#         print(f"\n{'='*60}", file=sys.stderr)
#         print(f"CRITICAL DATABASE ERROR: Could not connect to PostgreSQL", file=sys.stderr)
#         print(f"{'='*60}", file=sys.stderr)
#         print(f"Error details: {str(e)}", file=sys.stderr)
#         print(f"Target DB_URL: {settings.DB_URL.replace(settings.DB_URL.split(':')[2].split('@')[0], '******') if '@' in settings.DB_URL else settings.DB_URL}", file=sys.stderr)
#         print(f"\nPossible fixes:", file=sys.stderr)
#         print(f"1. Check if Docker containers are running: 'docker ps'", file=sys.stderr)
#         print(f"2. Check if .env file exists and has correct POSTGRES_* values", file=sys.stderr)
#         print(f"3. Ensure 'DB_URL' in .env matches the container credentials", file=sys.stderr)
#         print(f"{'='*60}\n", file=sys.stderr)
#         sys.exit(1)

# async def get_group_config(session: AsyncSession, group_id: int) -> GroupConfig:
#     """Get group config, creating default if not exists"""
#     stmt = select(Group).where(Group.id == group_id)
#     result = await session.execute(stmt)
#     group = result.scalar_one_or_none()
    
#     if not group:
#         group = Group(id=group_id, group_name="New Group")
#         session.add(group)
#         await session.commit()
#         await session.refresh(group)
        
#     return group.to_pydantic()

# async def update_welcome(session: AsyncSession, group_id: int, message: str):
#     stmt = select(Group).where(Group.id == group_id)
#     result = await session.execute(stmt)
#     group = result.scalar_one_or_none()
    
#     if group:
#         group.welcome_msg = message
#         await session.commit()

# # --- New Features ---

# async def get_members(session: AsyncSession, group_id: int) -> List[MemberSchema]:
#     stmt = select(Member).where(Member.group_id == group_id)
#     result = await session.execute(stmt)
#     return [
#         MemberSchema(
#             user_id=m.user_id, full_name=m.full_name, username=m.username,
#             status=m.status, join_date=m.join_date
#         ) for m in result.scalars().all()
#     ]

# async def get_bans(session: AsyncSession, group_id: int) -> List[BanSchema]:
#     stmt = select(Ban).where(Ban.group_id == group_id)
#     result = await session.execute(stmt)
#     return [
#         BanSchema(user_id=b.user_id, reason=b.reason, banned_at=b.banned_at)
#         for b in result.scalars().all()
#     ]

# async def get_rules(session: AsyncSession, group_id: int) -> List[RuleSchema]:
#     stmt = select(Rule).where(Rule.group_id == group_id)
#     result = await session.execute(stmt)
#     return [
#         RuleSchema(id=r.id, text=r.text, created_at=r.created_at)
#         for r in result.scalars().all()
#     ]

# async def get_chat_history(session: AsyncSession, group_id: int, limit: int = 50) -> List[ChatMessageSchema]:
#     stmt = select(ChatMessage).where(ChatMessage.group_id == group_id).order_by(desc(ChatMessage.created_at)).limit(limit)
#     result = await session.execute(stmt)
#     msgs = result.scalars().all()
#     return [
#         ChatMessageSchema(
#             id=m.id, user_id=m.user_id, user_name=m.user_name,
#             text=m.text, created_at=m.created_at, is_admin_reply=m.is_admin_reply
#         ) for m in msgs
#     ][::-1] # Reverse to show oldest first

# async def add_chat_message(session: AsyncSession, group_id: int, user_id: int, user_name: str, text: str, is_admin: bool = False):
#     msg = ChatMessage(
#         group_id=group_id, user_id=user_id, user_name=user_name,
#         text=text, is_admin_reply=is_admin
#     )
#     session.add(msg)
#     await session.commit()

# async def seed_dummy_data(session: AsyncSession, group_id: int):
#     """Populate DB with fake data for testing"""
#     # 1. Ensure Group
#     await get_group_config(session, group_id)
    
#     # 2. Add Members
#     names = ["Alice", "Bob", "Charlie", "David", "Eve", "Frank", "Grace"]
#     for i, name in enumerate(names):
#         m = Member(
#             group_id=group_id, user_id=1000+i, full_name=name,
#             username=f"user_{name.lower()}", status="member",
#             join_date=datetime.utcnow() - timedelta(days=random.randint(1, 30))
#         )
#         session.add(m)
    
#     # 3. Add Bans
#     b = Ban(group_id=group_id, user_id=999, reason="Spamming links", banned_at=datetime.utcnow())
#     session.add(b)
    
#     # 4. Add Rules
#     rules = ["No spamming", "Be respectful", "No NSFW content", "English only"]
#     for r in rules:
#         session.add(Rule(group_id=group_id, text=r))
        
#     # 5. Add Chat History
#     messages = [
#         ("Alice", "Hello everyone!"),
#         ("Bob", "Hi Alice, welcome!"),
#         ("Charlie", "Is this the official group?"),
#         ("David", "Yes it is."),
#         ("Eve", "I have a question about the bot."),
#         ("Frank", "Ask away!"),
#     ]
#     for name, text in messages:
#         # Find user_id from seeded members (simple hack)
#         uid = 1000 + names.index(name) if name in names else 2000
#         session.add(ChatMessage(
#             group_id=group_id, user_id=uid, user_name=name, text=text,
#             created_at=datetime.utcnow() - timedelta(minutes=random.randint(1, 60))
#         ))
        
#     await session.commit()

# # Mock function for message retrieval (would normally connect to a message archive)
# async def get_recent_messages(group_id: int, since: datetime) -> List:
#     # In a real app, this would query a messages table
#     return []

# src/services/database.py
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select, desc
from typing import Optional, List
from datetime import datetime, timedelta
import random

from src.config.settings import settings
# At the top of src/services/database.py, replace the import line with:
from src.models.group import (
    Group, Base, Member, Ban, Rule, ChatMessage,
    Member as MemberModel,
    Ban as BanModel,
    Rule as RuleModel,
    ChatMessage as ChatMessageModel
)
from src.models.pydantic_models import (
    GroupConfig, MemberSchema, BanSchema, RuleSchema, ChatMessageSchema
)

# Database Setup
engine = create_async_engine(settings.DB_URL, echo=False)
AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

async def init_db():
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    except (OSError, Exception) as e:
        import sys
        print(f"\n{'='*60}", file=sys.stderr)
        print(f"CRITICAL DATABASE ERROR: Could not connect to PostgreSQL", file=sys.stderr)
        print(f"{'='*60}", file=sys.stderr)
        print(f"Error details: {str(e)}", file=sys.stderr)
        print(f"Target DB_URL: {settings.DB_URL.replace(settings.DB_URL.split(':')[2].split('@')[0], '******') if '@' in settings.DB_URL else settings.DB_URL}", file=sys.stderr)
        print(f"\nPossible fixes:", file=sys.stderr)
        print(f"1. Check if Docker containers are running: 'docker ps'", file=sys.stderr)
        print(f"2. Check if .env file exists and has correct POSTGRES_* values", file=sys.stderr)
        print(f"3. Ensure 'DB_URL' in .env matches the container credentials", file=sys.stderr)
        print(f"{'='*60}\n", file=sys.stderr)
        sys.exit(1)

async def get_group_config(session: AsyncSession, group_id: int) -> GroupConfig:
    """Get group config, creating default if not exists"""
    stmt = select(Group).where(Group.id == group_id)
    result = await session.execute(stmt)
    group = result.scalar_one_or_none()
    
    if not group:
        group = Group(id=group_id, group_name="New Group")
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

# --- New Features ---

async def get_members(session: AsyncSession, group_id: int) -> List[MemberSchema]:
    stmt = select(MemberModel).where(MemberModel.group_id == group_id)
    result = await session.execute(stmt)
    return [
        MemberSchema(
            user_id=m.user_id, full_name=m.full_name, username=m.username,
            status=m.status, join_date=m.join_date
        ) for m in result.scalars().all()
    ]

async def get_bans(session: AsyncSession, group_id: int) -> List[BanSchema]:
    stmt = select(BanModel).where(BanModel.group_id == group_id)
    result = await session.execute(stmt)
    return [
        BanSchema(user_id=b.user_id, reason=b.reason, banned_at=b.banned_at)
        for b in result.scalars().all()
    ]

async def get_rules(session: AsyncSession, group_id: int) -> List[RuleSchema]:
    stmt = select(RuleModel).where(RuleModel.group_id == group_id)
    result = await session.execute(stmt)
    return [
        RuleSchema(id=r.id, text=r.text, created_at=r.created_at)
        for r in result.scalars().all()
    ]

async def get_chat_history(session: AsyncSession, group_id: int, limit: int = 50) -> List[ChatMessageSchema]:
    stmt = select(ChatMessageModel).where(ChatMessageModel.group_id == group_id).order_by(desc(ChatMessageModel.created_at)).limit(limit)
    result = await session.execute(stmt)
    msgs = result.scalars().all()
    return [
        ChatMessageSchema(
            id=m.id, user_id=m.user_id, user_name=m.user_name,
            text=m.text, created_at=m.created_at, is_admin_reply=m.is_admin_reply
        ) for m in msgs
    ][::-1] # Reverse to show oldest first

async def add_chat_message(session: AsyncSession, group_id: int, user_id: int, user_name: str, text: str, is_admin: bool = False):
    msg = ChatMessageModel(
        group_id=group_id, user_id=user_id, user_name=user_name,
        text=text, is_admin_reply=is_admin
    )
    session.add(msg)
    await session.commit()

async def seed_dummy_data(session: AsyncSession, group_id: int):
    """Populate DB with fake data for testing"""
    # 1. Ensure Group
    await get_group_config(session, group_id)
    
    # 2. Add Members
    names = ["Alice", "Bob", "Charlie", "David", "Eve", "Frank", "Grace"]
    for i, name in enumerate(names):
        m = MemberModel(
            group_id=group_id, user_id=1000+i, full_name=name,
            username=f"user_{name.lower()}", status="member",
            join_date=datetime.utcnow() - timedelta(days=random.randint(1, 30))
        )
        session.add(m)
    
    # 3. Add Bans
    b = BanModel(group_id=group_id, user_id=999, reason="Spamming links", banned_at=datetime.utcnow())
    session.add(b)
    
    # 4. Add Rules
    rules = ["No spamming", "Be respectful", "No NSFW content", "English only"]
    for r in rules:
        session.add(RuleModel(group_id=group_id, text=r))
        
    # 5. Add Chat History
    messages = [
        ("Alice", "Hello everyone!"),
        ("Bob", "Hi Alice, welcome!"),
        ("Charlie", "Is this the official group?"),
        ("David", "Yes it is."),
        ("Eve", "I have a question about the bot."),
        ("Frank", "Ask away!"),
    ]
    for name, text in messages:
        # Find user_id from seeded members (simple hack)
        uid = 1000 + names.index(name) if name in names else 2000
        session.add(ChatMessageModel(
            group_id=group_id, user_id=uid, user_name=name, text=text,
            created_at=datetime.utcnow() - timedelta(minutes=random.randint(1, 60))
        ))
        
    await session.commit()

# Mock function for message retrieval (would normally connect to a message archive)
async def get_recent_messages(group_id: int, since: datetime) -> List:
    # In a real app, this would query a messages table
    return []