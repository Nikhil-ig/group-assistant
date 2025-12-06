from fastapi import FastAPI, HTTPException, Depends
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
import os
from typing import Optional, List
from datetime import datetime

from src.web.auth import validate_telegram_hash
from src.web.websockets import router as ws_router
from src.services.database import (
    AsyncSessionLocal, get_group_config, update_welcome,
    get_members, get_bans, get_rules, get_chat_history, add_chat_message, seed_dummy_data
)
from src.models.group import (
    Group, GroupConfig, MemberSchema, BanSchema, RuleSchema, ChatMessageSchema,
    Member, Ban, ChatMessage, Warning, AntiSpamConfig, BlacklistedItem
)

app = FastAPI()
app.include_router(ws_router)

# Mount static files (Dashboard)
static_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
print(f"? Mounting static files from: {static_dir}")
if not os.path.exists(static_dir):
    os.makedirs(static_dir)

app.mount("/static", StaticFiles(directory=static_dir, html=True), name="static")

@app.get("/")
async def read_root():
    return FileResponse(os.path.join(static_dir, "index.html"))

# Dependency to get DB session
async def get_db():
    session = AsyncSessionLocal()
    try:
        yield session
    finally:
        await session.close()

class TelegramAuthData(BaseModel):
    id: int
    first_name: str
    username: str = ""
    photo_url: str = ""
    auth_date: int
    hash: str



class ChatMessageRequest(BaseModel):
    user_id: int
    user_name: str
    text: str

@app.post("/auth/telegram")
async def telegram_auth(data: TelegramAuthData):
    if not validate_telegram_hash(data.model_dump()):
        raise HTTPException(status_code=401, detail="Invalid auth data")
    return {"token": "mock-jwt-token", "user": data}


class UpdateGroupRequest(BaseModel):
    welcome_msg: Optional[str] = None
    anti_spam: Optional[AntiSpamConfig] = None
    helpline_group_id: Optional[int] = None
    auto_delete_commands: Optional[bool] = None
    night_mode_enabled: Optional[bool] = None
    night_mode_start: Optional[int] = None
    night_mode_end: Optional[int] = None
    block_stickers: Optional[bool] = None
    block_gifs: Optional[bool] = None
    block_voice: Optional[bool] = None
    block_links: Optional[bool] = None
    log_channel_id: Optional[int] = None

class BlacklistSchema(BaseModel):
    id: int
    file_unique_id: str
    type: str
    added_by: int
    created_at: datetime

@app.get("/api/groups/{group_id}")
async def get_group(group_id: int, db: AsyncSession = Depends(get_db)):
    """Get group config + Real Stats"""
    # 1. Get Config
    stmt = select(Group).where(Group.id == group_id)
    result = await db.execute(stmt)
    group = result.scalar_one_or_none()
    
    if not group:
        group = Group(id=group_id, group_name="New Group")
        db.add(group)
        await db.commit()
        await db.refresh(group)
    
    # 2. Calculate Stats
    # Active Members
    stmt_members = select(func.count()).where(Member.group_id == group_id, Member.status == "member")
    member_count = (await db.execute(stmt_members)).scalar()
    
    # Bans
    stmt_bans = select(func.count()).where(Ban.group_id == group_id)
    ban_count = (await db.execute(stmt_bans)).scalar()
    
    # Messages Today
    today = datetime.utcnow().date()
    stmt_msgs = select(func.count()).where(ChatMessage.group_id == group_id, func.date(ChatMessage.created_at) == today)
    msg_count = (await db.execute(stmt_msgs)).scalar()
    
    # Hack: Attach stats to the response
    resp = group.to_pydantic().model_dump()
    resp["stats"] = {
        "members": member_count,
        "bans": ban_count,
        "messages_today": msg_count
    }
    return resp

@app.put("/api/groups/{group_id}/config")
async def update_group_config(group_id: int, req: UpdateGroupRequest, db: AsyncSession = Depends(get_db)):
    stmt = select(Group).where(Group.id == group_id)
    result = await db.execute(stmt)
    group = result.scalar_one_or_none()
    
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
        
    if req.welcome_msg is not None: group.welcome_msg = req.welcome_msg
    if req.anti_spam is not None: group.anti_spam_config = req.anti_spam.model_dump()
    if req.helpline_group_id is not None: group.helpline_group_id = req.helpline_group_id
    if req.auto_delete_commands is not None: group.auto_delete_commands = req.auto_delete_commands
    
    if req.night_mode_enabled is not None: group.night_mode_enabled = req.night_mode_enabled
    if req.night_mode_start is not None: group.night_mode_start = req.night_mode_start
    if req.night_mode_end is not None: group.night_mode_end = req.night_mode_end
    
    if req.block_stickers is not None: group.block_stickers = req.block_stickers
    if req.block_gifs is not None: group.block_gifs = req.block_gifs
    if req.block_voice is not None: group.block_voice = req.block_voice
    if req.block_links is not None: group.block_links = req.block_links
    
    if req.log_channel_id is not None: group.log_channel_id = req.log_channel_id
    
    await db.commit()
    return {"status": "updated"}

@app.get("/api/groups/{group_id}/blacklist", response_model=List[BlacklistSchema])
async def get_blacklist(group_id: int, db: AsyncSession = Depends(get_db)):
    stmt = select(BlacklistedItem).where(BlacklistedItem.group_id == group_id)
    result = await db.execute(stmt)
    return [
        BlacklistSchema(
            id=item.id,
            file_unique_id=item.file_unique_id,
            type=item.type,
            added_by=item.added_by,
            created_at=item.created_at
        ) for item in result.scalars().all()
    ]

@app.delete("/api/groups/{group_id}/blacklist/{item_id}")
async def delete_blacklist_item(group_id: int, item_id: int, db: AsyncSession = Depends(get_db)):
    stmt = select(BlacklistedItem).where(BlacklistedItem.id == item_id, BlacklistedItem.group_id == group_id)
    result = await db.execute(stmt)
    item = result.scalar_one_or_none()
    
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
        
    await db.delete(item)
    await db.commit()
    return {"status": "deleted"}

# --- New Endpoints ---

@app.post("/api/debug/seed/{group_id}")
async def seed_data(group_id: int, db: AsyncSession = Depends(get_db)):
    await seed_dummy_data(db, group_id)
    return {"status": "seeded"}

@app.get("/api/groups/{group_id}/members", response_model=list[MemberSchema])
async def list_members(group_id: int, db: AsyncSession = Depends(get_db)):
    return await get_members(db, group_id)

@app.get("/api/groups/{group_id}/bans", response_model=list[BanSchema])
async def list_bans(group_id: int, db: AsyncSession = Depends(get_db)):
    return await get_bans(db, group_id)

@app.get("/api/groups/{group_id}/rules", response_model=list[RuleSchema])
async def list_rules(group_id: int, db: AsyncSession = Depends(get_db)):
    return await get_rules(db, group_id)

@app.get("/api/groups/{group_id}/chat", response_model=list[ChatMessageSchema])
async def list_chat(group_id: int, db: AsyncSession = Depends(get_db)):
    return await get_chat_history(db, group_id)

@app.post("/api/groups/{group_id}/chat/reply")
async def reply_chat(group_id: int, req: ChatMessageRequest, db: AsyncSession = Depends(get_db)):
    # In a real app, this would also send to Telegram via Bot API
    await add_chat_message(db, group_id, req.user_id, req.user_name, req.text, is_admin=True)
    return {"status": "sent"}

@app.get("/health")
async def health_check():
    return {"status": "ok"}


