# src/api/main.py
from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, RedirectResponse, JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.exc import SQLAlchemyError
from aiogram import Bot
from aiogram.types import ChatPermissions
from datetime import datetime, timedelta
import os
import logging
from typing import Optional, List, Dict, Any
from src.web.auth import validate_telegram_hash
from src.services.database import (
    get_group_config, update_welcome,
    get_members, get_bans, get_rules, get_chat_history, add_chat_message,
    init_db, close_db
)
from src.models.group import GroupConfig, MemberSchema, BanSchema, RuleSchema, ChatMessageSchema, AntiSpamConfig
from src.models.pydantic_models import (
    GroupConfig, MemberSchema, BanSchema, RuleSchema, ChatMessageSchema, AntiSpamConfig
)
from src.config.settings import settings
from contextlib import asynccontextmanager

class ChatMessageRequest(BaseModel):
    user_id: int = Field(..., description="ID of the user sending the message")
    user_name: str = Field(..., description="Name of the user")
    text: str = Field(..., description="Message text")


# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """FastAPI lifespan context for startup and shutdown"""
    # Startup
    logger.info("Initializing MongoDB connection for web API...")
    await init_db()
    logger.info("✓ MongoDB connected for web API")
    
    yield
    
    # Shutdown
    logger.info("Closing MongoDB connection for web API...")
    await close_db()
    logger.info("✓ MongoDB connection closed")


app = FastAPI(
    title="Guardian Bot Admin API",
    description="API for managing Telegram group moderation",
    version="2.1.0",
    lifespan=lifespan
)

# Mount static files (Dashboard)
static_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
logger.info(f"🔧 Mounting static files from: {static_dir}")
if not os.path.exists(static_dir):
    os.makedirs(static_dir, exist_ok=True)
app.mount("/static", StaticFiles(directory=static_dir, html=True), name="static")

@app.get("/")
async def read_root():
    """Serve the main dashboard page"""
    index_path = os.path.join(static_dir, "index.html")
    if not os.path.exists(index_path):
        # Create a simple placeholder if index.html doesn't exist
        with open(index_path, "w") as f:
            f.write("""
            <!DOCTYPE html>
            <html>
            <head>
                <title>Guardian Bot Admin Dashboard</title>
                <style>
                    body { font-family: Arial, sans-serif; text-align: center; margin-top: 50px; }
                    h1 { color: #4CAF50; }
                    p { color: #666; }
                    .button {
                        background-color: #4CAF50;
                        border: none;
                        color: white;
                        padding: 15px 32px;
                        text-align: center;
                        text-decoration: none;
                        display: inline-block;
                        font-size: 16px;
                        margin: 4px 2px;
                        cursor: pointer;
                        border-radius: 4px;
                    }
                </style>
            </head>
            <body>
                <h1>Guardian Bot Admin Dashboard</h1>
                <p>Access powerful moderation tools and detailed analytics</p>
                <a href="/dashboard" class="button">Open Dashboard</a>
            </body>
            </html>
            """)
    return FileResponse(index_path)

# Dependency to get DB session
async def get_db() -> AsyncSession:
    # MongoDB is async and connection is managed globally
    # This dependency is no longer needed; endpoints should call MongoDB functions directly
    pass

# Dependency to get Bot instance
from typing import AsyncGenerator
async def get_bot() -> AsyncGenerator[Bot, None]:
    """Get Bot instance with proper cleanup"""
    bot = Bot(token=settings.BOT_TOKEN)
    try:
        yield bot
    finally:
        await bot.session.close()

@app.get("/health", tags=["Health"])
async def health_check():
    """Health check endpoint"""
    return {
        "status": "ok", 
        "timestamp": datetime.utcnow().isoformat(),
        "service": "guardian-bot-api",
        "version": "2.1.0"
    }

# --- Authentication Endpoints ---
class TelegramAuthData(BaseModel):
    id: int
    first_name: str
    username: str = ""
    photo_url: str = ""
    auth_date: int
    hash: str

@app.post("/auth/telegram", tags=["Authentication"])
async def telegram_auth(data: TelegramAuthData):
    """Validate Telegram authentication data"""
    try:
        if not validate_telegram_hash(data.model_dump()):
            logger.warning(f"⚠️ Invalid auth data attempt for user {data.id}")
            raise HTTPException(status_code=401, detail="Invalid auth data")
        logger.info(f"✅ User {data.id} authenticated successfully")
        return {
            "token": f"mock-jwt-token-{data.id}",
            "user": {
                "id": data.id,
                "first_name": data.first_name,
                "username": data.username,
                "photo_url": data.photo_url
            }
        }
    except Exception as e:
        logger.error(f"❌ Authentication error: {str(e)}")
        raise HTTPException(status_code=500, detail="Authentication failed")

# --- Command Request Models ---
class BanUserRequest(BaseModel):
    user_id: int = Field(..., description="ID of the user to ban")
    reason: str = Field("No reason provided", description="Reason for banning the user")

class KickUserRequest(BaseModel):
    user_id: int = Field(..., description="ID of the user to kick")
    reason: str = Field("No reason provided", description="Reason for kicking the user")

class MuteUserRequest(BaseModel):
    user_id: int = Field(..., description="ID of the user to mute")
    duration_minutes: int = Field(60, ge=1, le=1440, description="Duration of mute in minutes (1-1440)")
    reason: str = Field("No reason provided", description="Reason for muting the user")

class WarnUserRequest(BaseModel):
    user_id: int = Field(..., description="ID of the user to warn")
    reason: str = Field("No reason provided", description="Reason for warning the user")

class PurgeMessagesRequest(BaseModel):
    count: int = Field(..., ge=1, le=100, description="Number of messages to delete (1-100)")

class PinMessageRequest(BaseModel):
    message_id: int = Field(..., description="ID of the message to pin")
    disable_notification: bool = Field(False, description="Disable notification for pinned message")

class BlacklistItemRequest(BaseModel):
    file_unique_id: str = Field(..., description="Unique ID of the file")
    file_id: str = Field(..., description="File ID of the media")
    type: str = Field(..., description="Type of media: 'sticker', 'gif', or 'sticker_pack'")
    pack_name: Optional[str] = Field(None, description="Name of the sticker pack (if applicable)")

class NightModeRequest(BaseModel):
    enabled: bool = Field(..., description="Enable or disable night mode")
    start_hour: Optional[int] = Field(0, ge=0, le=23, description="Start hour for night mode (0-23)")
    end_hour: Optional[int] = Field(7, ge=0, le=23, description="End hour for night mode (0-23)")

class MediaLockRequest(BaseModel):
    type: str = Field(..., description="Type of media to lock: 'sticker', 'gif', 'voice', 'links', or 'all'")
    lock: bool = Field(..., description="True to lock, False to unlock")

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
    pack_name: Optional[str] = None
    added_by: int
    created_at: datetime

class RuleCreateRequest(BaseModel):
    text: str = Field(..., description="Text of the rule")
    position: Optional[int] = Field(0, description="Position of the rule in the list")

class RuleUpdateRequest(BaseModel):
    text: Optional[str] = None
    position: Optional[int] = None

class AutoModerationConfig(BaseModel):
    enabled: bool = Field(False, description="Enable or disable auto-moderation")
    spam_threshold: int = Field(5, ge=1, le=20, description="Number of messages to trigger spam detection")
    spam_window_seconds: int = Field(10, ge=1, le=60, description="Time window in seconds for spam detection")
    delete_spam: bool = Field(True, description="Delete spam messages")
    warn_for_spam: bool = Field(True, description="Warn users for spam")
    banned_words: List[str] = Field(default_factory=list, description="List of banned words")
    max_mentions: int = Field(5, ge=0, description="Maximum number of mentions allowed per message")

class WelcomeConfig(BaseModel):
    enabled: bool = Field(True, description="Enable or disable welcome messages")
    message: str = Field("Welcome {name} to {group}!", description="Welcome message template")
    delete_previous: bool = Field(True, description="Delete previous welcome messages")

class ScanMessagesRequest(BaseModel):
    limit: int = Field(50, ge=10, le=200, description="Number of messages to scan (10-200)")
    include_deleted: bool = Field(False, description="Include deleted messages in scan")

class StatsResponse(BaseModel):
    total_members: int
    active_members: int
    banned_members: int
    total_messages: int
    messages_today: int
    deleted_messages: int
    total_warnings: int
    total_bans: int
    average_messages_per_user: float
    peak_activity_hour: int
    growth_rate: float

class ModerationLog(BaseModel):
    id: int
    timestamp: datetime
    action: str
    admin_id: int
    user_id: int
    reason: str
    duration: Optional[int] = None
    group_id: int

# --- Group Management Endpoints ---
@app.get("/api/groups/{group_id}", response_model=dict, tags=["Groups"])
async def get_group(group_id: int):
    """Get group configuration and statistics"""
    try:
        # Get group config from MongoDB
        group_config = await get_group_config(group_id)
        if not group_config:
            logger.info(f"🆕 Creating new group entry for ID: {group_id}")
            group_config = GroupConfig(group_id=group_id, group_name="New Group")
            await update_group_config(group_id, group_config)
        
        # Calculate statistics
        members = await get_members(group_id)
        member_count = len(members) if members else 0
        
        bans = await get_bans(group_id)
        ban_count = len(bans) if bans else 0
        
        today = datetime.utcnow().date()
        messages = await get_chat_history(group_id, limit=1000)
        msg_count = sum(1 for m in messages if m.created_at.date() == today) if messages else 0
        
        # Prepare response
        resp = group_config.model_dump()
        resp.update({
            "member_count": member_count,
            "ban_count": ban_count,
            "msg_count_today": msg_count
        })
        
        return resp
    except Exception as e:
        logger.error(f"❌ Failed to fetch group info: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to fetch group info")

@app.put("/api/groups/{group_id}/config", tags=["Groups"])
async def update_group_config(
    group_id: int, 
    req: UpdateGroupRequest, 
    db: AsyncSession = Depends(get_db)
):
    """Update group configuration"""
    try:
        stmt = select(Group).where(Group.id == group_id)
        result = await db.execute(stmt)
        group = result.scalar_one_or_none()
        
        if not group:
            logger.warning(f"⚠️ Group {group_id} not found for config update")
            raise HTTPException(status_code=404, detail="Group not found")
        
        # Update fields if provided
        update_fields = {}
        
        if req.welcome_msg is not None: 
            group.welcome_msg = req.welcome_msg
            update_fields["welcome_msg"] = req.welcome_msg
        
        if req.anti_spam is not None: 
            group.anti_spam_config = req.anti_spam.model_dump()
            update_fields["anti_spam"] = req.anti_spam.model_dump()
        
        if req.helpline_group_id is not None: 
            group.helpline_group_id = req.helpline_group_id
            update_fields["helpline_group_id"] = req.helpline_group_id
        
        if req.auto_delete_commands is not None: 
            group.auto_delete_commands = req.auto_delete_commands
            update_fields["auto_delete_commands"] = req.auto_delete_commands
        
        if req.night_mode_enabled is not None: 
            group.night_mode_enabled = req.night_mode_enabled
            update_fields["night_mode_enabled"] = req.night_mode_enabled
        
        if req.night_mode_start is not None: 
            group.night_mode_start = req.night_mode_start
            update_fields["night_mode_start"] = req.night_mode_start
        
        if req.night_mode_end is not None: 
            group.night_mode_end = req.night_mode_end
            update_fields["night_mode_end"] = req.night_mode_end
        
        if req.block_stickers is not None: 
            group.block_stickers = req.block_stickers
            update_fields["block_stickers"] = req.block_stickers
        
        if req.block_gifs is not None: 
            group.block_gifs = req.block_gifs
            update_fields["block_gifs"] = req.block_gifs
        
        if req.block_voice is not None: 
            group.block_voice = req.block_voice
            update_fields["block_voice"] = req.block_voice
        
        if req.block_links is not None: 
            group.block_links = req.block_links
            update_fields["block_links"] = req.block_links
        
        if req.log_channel_id is not None: 
            group.log_channel_id = req.log_channel_id
            update_fields["log_channel_id"] = req.log_channel_id
        
        await db.commit()
        logger.info(f"✅ Updated config for group {group_id}: {update_fields}")
        return {"status": "updated", "updated_fields": list(update_fields.keys())}
        
    except SQLAlchemyError as e:
        await db.rollback()
        logger.error(f"❌ Database error updating group {group_id} config: {str(e)}")
        raise HTTPException(status_code=500, detail="Database error")
    except Exception as e:
        await db.rollback()
        logger.error(f"❌ Unexpected error updating group {group_id} config: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")

# --- Blacklist Management Endpoints ---
@app.get("/api/groups/{group_id}/blacklist", response_model=List[BlacklistSchema], tags=["Blacklist"])
async def get_blacklist(group_id: int, db: AsyncSession = Depends(get_db)):
    """Get all blacklisted items for a group"""
    try:
        stmt = select(BlacklistedItem).where(BlacklistedItem.group_id == group_id)
        result = await db.execute(stmt)
        items = result.scalars().all()
        logger.info(f"📋 Retrieved {len(items)} blacklisted items for group {group_id}")
        return [
            BlacklistSchema(
                id=item.id,
                file_unique_id=item.file_unique_id,
                type=item.type,
                pack_name=item.pack_name,
                added_by=item.added_by,
                created_at=item.created_at
            ) for item in items
        ]
    except SQLAlchemyError as e:
        logger.error(f"❌ Database error getting blacklist for group {group_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Database error")
    except Exception as e:
        logger.error(f"❌ Unexpected error getting blacklist for group {group_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")

@app.post("/api/groups/{group_id}/blacklist", response_model=dict, tags=["Blacklist"])
async def add_to_blacklist(
    group_id: int, 
    request: BlacklistItemRequest, 
    db: AsyncSession = Depends(get_db)
):
    """Add an item to the blacklist"""
    try:
        # Check if already blacklisted
        stmt = select(BlacklistedItem).where(
            BlacklistedItem.group_id == group_id,
            BlacklistedItem.file_unique_id == request.file_unique_id
        )
        existing = (await db.execute(stmt)).scalar_one_or_none()
        
        if existing:
            logger.warning(f"⚠️ Item {request.file_unique_id} already blacklisted in group {group_id}")
            raise HTTPException(status_code=400, detail="Item already blacklisted")
        
        # Create new blacklist item
        item = BlacklistedItem(
            group_id=group_id,
            file_unique_id=request.file_unique_id,
            file_id=request.file_id,
            type=request.type,
            pack_name=request.pack_name,
            added_by=0  # System admin
        )
        db.add(item)
        await db.commit()
        await db.refresh(item)
        
        logger.info(f"✅ Added {request.type} to blacklist in group {group_id}")
        return {
            "status": "success",
            "item": {
                "id": item.id,
                "file_unique_id": item.file_unique_id,
                "type": item.type,
                "pack_name": item.pack_name,
                "added_by": item.added_by,
                "created_at": item.created_at.isoformat()
            }
        }
    except SQLAlchemyError as e:
        await db.rollback()
        logger.error(f"❌ Database error adding to blacklist for group {group_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Database error")
    except Exception as e:
        await db.rollback()
        logger.error(f"❌ Unexpected error adding to blacklist for group {group_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")

@app.delete("/api/groups/{group_id}/blacklist/{item_id}", tags=["Blacklist"])
async def delete_blacklist_item(
    group_id: int, 
    item_id: int, 
    db: AsyncSession = Depends(get_db)
):
    """Remove an item from the blacklist"""
    try:
        stmt = select(BlacklistedItem).where(
            BlacklistedItem.id == item_id, 
            BlacklistedItem.group_id == group_id
        )
        result = await db.execute(stmt)
        item = result.scalar_one_or_none()
        
        if not item:
            logger.warning(f"⚠️ Blacklist item {item_id} not found in group {group_id}")
            raise HTTPException(status_code=404, detail="Item not found")
        
        await db.delete(item)
        await db.commit()
        
        logger.info(f"🗑️ Removed item {item_id} from blacklist in group {group_id}")
        return {"status": "deleted", "item_id": item_id}
        
    except SQLAlchemyError as e:
        await db.rollback()
        logger.error(f"❌ Database error deleting blacklist item {item_id} in group {group_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Database error")
    except Exception as e:
        await db.rollback()
        logger.error(f"❌ Unexpected error deleting blacklist item {item_id} in group {group_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")

@app.get("/api/groups/{group_id}/blacklist/preview/{item_id}", tags=["Blacklist"])
async def get_blacklist_preview(
    group_id: int, 
    item_id: int, 
    db: AsyncSession = Depends(get_db)
):
    """Get preview URL for blacklisted sticker/GIF"""
    try:
        stmt = select(BlacklistedItem).where(
            BlacklistedItem.id == item_id,
            BlacklistedItem.group_id == group_id
        )
        result = await db.execute(stmt)
        item = result.scalar_one_or_none()
        
        if not item or not item.file_id:
            logger.warning(f"⚠️ Item {item_id} not found or has no file_id in group {group_id}")
            raise HTTPException(status_code=404, detail="Item not found or no file_id")
        
        bot = Bot(token=settings.BOT_TOKEN)
        try:
            file = await bot.get_file(item.file_id)
            file_path = file.file_path
            
            if not file_path:
                raise HTTPException(status_code=404, detail="File path not available")
            
            # Construct direct URL to Telegram file
            file_url = f"https://api.telegram.org/file/bot{settings.BOT_TOKEN}/{file_path}"
            logger.info(f"🖼️ Generated preview URL for item {item_id} in group {group_id}")
            
            return {
                "url": file_url,
                "type": item.type,
                "pack_name": item.pack_name
            }
        finally:
            await bot.session.close()
    except Exception as e:
        logger.error(f"❌ Failed to fetch preview for item {item_id} in group {group_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to fetch preview: {str(e)}")

# --- Moderation Command Endpoints ---
@app.post("/api/groups/{group_id}/commands/ban", tags=["Moderation"])
async def ban_user(
    group_id: int,
    request: BanUserRequest,
    bot: Bot = Depends(get_bot),
    db: AsyncSession = Depends(get_db)
):
    """Ban a user from the group"""
    try:
        # Ban the user via Telegram API
        await bot.ban_chat_member(chat_id=group_id, user_id=request.user_id)
        
        # Add ban record to database
        ban_record = Ban(
            group_id=group_id,
            user_id=request.user_id,
            reason=request.reason,
            banned_at=datetime.utcnow()
        )
        db.add(ban_record)
        
        # Update member status if exists
        stmt = select(Member).where(Member.user_id == request.user_id, Member.group_id == group_id)
        result = await db.execute(stmt)
        member = result.scalar_one_or_none()
        
        if member:
            member.status = "banned"
        
        await db.commit()
        
        logger.info(f"🔨 User {request.user_id} banned from group {group_id} - Reason: {request.reason}")
        
        # Log the action
        log_entry = Log(
            group_id=group_id,
            admin_id=0,  # System
            user_id=request.user_id,
            action="BAN",
            reason=request.reason,
            timestamp=datetime.utcnow()
        )
        db.add(log_entry)
        await db.commit()
        
        return {
            "status": "success", 
            "message": f"User {request.user_id} banned successfully",
            "user_id": request.user_id,
            "group_id": group_id
        }
        
    except Exception as e:
        await db.rollback()
        logger.error(f"❌ Failed to ban user {request.user_id} in group {group_id}: {str(e)}")
        if "user not found" in str(e).lower() or "not a member" in str(e).lower():
            raise HTTPException(
                status_code=404, 
                detail="User not found in the group or already banned"
            )
        raise HTTPException(status_code=400, detail=f"Failed to ban user: {str(e)}")

@app.post("/api/groups/{group_id}/commands/kick", tags=["Moderation"])
async def kick_user(
    group_id: int,
    request: KickUserRequest,
    bot: Bot = Depends(get_bot),
    db: AsyncSession = Depends(get_db)
):
    """Kick a user from the group (they can rejoin)"""
    try:
        # Kick = ban + unban
        await bot.ban_chat_member(chat_id=group_id, user_id=request.user_id)
        await bot.unban_chat_member(chat_id=group_id, user_id=request.user_id)
        
        logger.info(f"👢 User {request.user_id} kicked from group {group_id} - Reason: {request.reason}")
        
        # Log the action
        log_entry = Log(
            group_id=group_id,
            admin_id=0,  # System
            user_id=request.user_id,
            action="KICK",
            reason=request.reason,
            timestamp=datetime.utcnow()
        )
        db.add(log_entry)
        await db.commit()
        
        return {
            "status": "success", 
            "message": f"User {request.user_id} kicked successfully",
            "user_id": request.user_id,
            "group_id": group_id
        }
        
    except Exception as e:
        logger.error(f"❌ Failed to kick user {request.user_id} in group {group_id}: {str(e)}")
        if "user not found" in str(e).lower() or "not a member" in str(e).lower():
            raise HTTPException(
                status_code=404, 
                detail="User not found in the group"
            )
        raise HTTPException(status_code=400, detail=f"Failed to kick user: {str(e)}")

@app.post("/api/groups/{group_id}/commands/mute", tags=["Moderation"])
async def mute_user(
    group_id: int,
    request: MuteUserRequest,
    bot: Bot = Depends(get_bot),
    db: AsyncSession = Depends(get_db)
):
    """Mute a user for specified duration"""
    try:
        until_date = datetime.now() + timedelta(minutes=request.duration_minutes)
        permissions = ChatPermissions(can_send_messages=False)
        
        await bot.restrict_chat_member(
            chat_id=group_id,
            user_id=request.user_id,
            permissions=permissions,
            until_date=until_date
        )
        
        logger.info(
            f"🔇 User {request.user_id} muted in group {group_id} "
            f"for {request.duration_minutes} minutes - Reason: {request.reason}"
        )
        
        # Log the action
        log_entry = Log(
            group_id=group_id,
            admin_id=0,  # System
            user_id=request.user_id,
            action="MUTE",
            reason=request.reason,
            duration=request.duration_minutes,
            timestamp=datetime.utcnow()
        )
        db.add(log_entry)
        await db.commit()
        
        return {
            "status": "success", 
            "message": f"User {request.user_id} muted for {request.duration_minutes} minutes",
            "user_id": request.user_id,
            "group_id": group_id,
            "duration_minutes": request.duration_minutes,
            "expires_at": until_date.isoformat()
        }
        
    except Exception as e:
        logger.error(f"❌ Failed to mute user {request.user_id} in group {group_id}: {str(e)}")
        if "user not found" in str(e).lower() or "not a member" in str(e).lower():
            raise HTTPException(
                status_code=404, 
                detail="User not found in the group"
            )
        raise HTTPException(status_code=400, detail=f"Failed to mute user: {str(e)}")

@app.post("/api/groups/{group_id}/commands/warn", tags=["Moderation"])
async def warn_user(
    group_id: int,
    request: WarnUserRequest,
    bot: Bot = Depends(get_bot),
    db: AsyncSession = Depends(get_db)
):
    """Warn a user; ban after 3 warnings"""
    try:
        # Add warning to database
        warning = Warning(
            group_id=group_id,
            user_id=request.user_id,
            reason=request.reason,
            admin_id=0  # System admin ID
        )
        db.add(warning)
        await db.commit()
        
        # Check warning count
        stmt = select(func.count(Warning.id)).where(
            Warning.group_id == group_id, 
            Warning.user_id == request.user_id
        )
        count = (await db.execute(stmt)).scalar()
        
        response_data = {
            "status": "success",
            "user_id": request.user_id,
            "group_id": group_id,
            "warnings": count,
            "banned": False,
            "message": f"User warned ({count}/3 warnings)"
        }
        
        # Auto-ban after 3 warnings
        if count >= 3:
            await bot.ban_chat_member(chat_id=group_id, user_id=request.user_id)
            
            ban_record = Ban(
                group_id=group_id,
                user_id=request.user_id,
                reason="Exceeded warning limit",
                banned_at=datetime.utcnow()
            )
            db.add(ban_record)
            
            stmt_member = select(Member).where(
                Member.user_id == request.user_id, 
                Member.group_id == group_id
            )
            member = (await db.execute(stmt_member)).scalar_one_or_none()
            
            if member:
                member.status = "banned"
            
            response_data["banned"] = True
            response_data["message"] = "User banned after exceeding warning limit (3/3)"
            logger.info(f"🔨 User {request.user_id} banned from group {group_id} after {count} warnings")
        else:
            logger.info(f"⚠️ User {request.user_id} warned in group {group_id} ({count}/3 warnings)")
        
        await db.commit()
        
        # Log the action
        action = "BAN" if response_data["banned"] else "WARN"
        log_entry = Log(
            group_id=group_id,
            admin_id=0,  # System
            user_id=request.user_id,
            action=action,
            reason=request.reason if not response_data["banned"] else "Exceeded warning limit",
            timestamp=datetime.utcnow()
        )
        db.add(log_entry)
        await db.commit()
        
        return response_data
        
    except Exception as e:
        await db.rollback()
        logger.error(f"❌ Failed to warn user {request.user_id} in group {group_id}: {str(e)}")
        if "user not found" in str(e).lower() or "not a member" in str(e).lower():
            raise HTTPException(
                status_code=404, 
                detail="User not found in the group"
            )
        raise HTTPException(status_code=400, detail=f"Failed to warn user: {str(e)}")

@app.post("/api/groups/{group_id}/commands/purge", tags=["Moderation"])
async def purge_messages(
    group_id: int,
    request: PurgeMessagesRequest,
    bot: Bot = Depends(get_bot),
    db: AsyncSession = Depends(get_db)
):
    """Delete the last N messages in the group"""
    if request.count <= 0 or request.count > 100:
        logger.warning(f"⚠️ Invalid purge count {request.count} for group {group_id}")
        raise HTTPException(status_code=400, detail="Invalid message count (1-100)")
    
    try:
        deleted_count = 0
        
        # Get the latest message to establish a baseline
        latest_message = await bot.send_message(chat_id=group_id, text="Purging messages...")
        latest_msg_id = latest_message.message_id
        
        # Delete messages from newest to oldest
        for offset in range(1, request.count + 2):  # +1 for the status message, +1 for range()
            msg_id = latest_msg_id - offset
            try:
                await bot.delete_message(chat_id=group_id, message_id=msg_id)
                deleted_count += 1
                # Small delay to avoid flood limits
                await asyncio.sleep(0.1)
            except Exception as delete_error:
                # Skip messages that can't be deleted (already deleted, not found, etc.)
                logger.debug(f"⏭️ Skipping message {msg_id}: {str(delete_error)}")
                continue
        
        # Delete the status message
        try:
            await bot.delete_message(chat_id=group_id, message_id=latest_msg_id)
        except:
            pass
        
        logger.info(f"🧹 Purged {deleted_count} messages in group {group_id}")
        
        # Log the action
        log_entry = Log(
            group_id=group_id,
            admin_id=0,  # System
            user_id=0,
            action="PURGE",
            reason=f"Purged {request.count} messages",
            duration=deleted_count,
            timestamp=datetime.utcnow()
        )
        db.add(log_entry)
        await db.commit()
        
        return {
            "status": "success",
            "deleted_count": deleted_count,
            "requested_count": request.count,
            "group_id": group_id
        }
        
    except Exception as e:
        logger.error(f"❌ Failed to purge messages in group {group_id}: {str(e)}")
        raise HTTPException(status_code=400, detail=f"Failed to purge messages: {str(e)}")

@app.post("/api/groups/{group_id}/commands/pin", tags=["Moderation"])
async def pin_message(
    group_id: int,
    request: PinMessageRequest,
    bot: Bot = Depends(get_bot),
    db: AsyncSession = Depends(get_db)
):
    """Pin a message in the group"""
    try:
        await bot.pin_chat_message(
            chat_id=group_id,
            message_id=request.message_id,
            disable_notification=request.disable_notification
        )
        
        logger.info(f"📌 Message {request.message_id} pinned in group {group_id}")
        
        # Log the action
        log_entry = Log(
            group_id=group_id,
            admin_id=0,  # System
            user_id=0,
            action="PIN",
            reason=f"Pinned message {request.message_id}",
            timestamp=datetime.utcnow()
        )
        db.add(log_entry)
        await db.commit()
        
        return {
            "status": "success", 
            "message": "Message pinned successfully",
            "message_id": request.message_id,
            "group_id": group_id,
            "disable_notification": request.disable_notification
        }
        
    except Exception as e:
        logger.error(f"❌ Failed to pin message {request.message_id} in group {group_id}: {str(e)}")
        if "message to pin not found" in str(e).lower():
            raise HTTPException(status_code=404, detail="Message not found")
        raise HTTPException(status_code=400, detail=f"Failed to pin message: {str(e)}")

@app.post("/api/groups/{group_id}/commands/unpin", tags=["Moderation"])
async def unpin_message(
    group_id: int,
    request: PinMessageRequest,
    bot: Bot = Depends(get_bot),
    db: AsyncSession = Depends(get_db)
):
    """Unpin a message in the group"""
    try:
        await bot.unpin_chat_message(
            chat_id=group_id,
            message_id=request.message_id
        )
        
        logger.info(f"📌 Message {request.message_id} unpinned in group {group_id}")
        
        # Log the action
        log_entry = Log(
            group_id=group_id,
            admin_id=0,  # System
            user_id=0,
            action="UNPIN",
            reason=f"Unpinned message {request.message_id}",
            timestamp=datetime.utcnow()
        )
        db.add(log_entry)
        await db.commit()
        
        return {
            "status": "success", 
            "message": "Message unpinned successfully",
            "message_id": request.message_id,
            "group_id": group_id
        }
        
    except Exception as e:
        logger.error(f"❌ Failed to unpin message {request.message_id} in group {group_id}: {str(e)}")
        if "message to unpin not found" in str(e).lower() or "chat not found" in str(e).lower():
            raise HTTPException(status_code=404, detail="Message not found or not pinned")
        raise HTTPException(status_code=400, detail=f"Failed to unpin message: {str(e)}")

# --- New Rule Endpoints ---
@app.get("/api/groups/{group_id}/rules", response_model=List[RuleSchema], tags=["Rules"])
async def get_rules(group_id: int, db: AsyncSession = Depends(get_db)):
    """Get all rules for a group"""
    try:
        stmt = select(Rule).where(Rule.group_id == group_id).order_by(Rule.position)
        result = await db.execute(stmt)
        return result.scalars().all()
    except Exception as e:
        logger.error(f"❌ Failed to get rules for group {group_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to get rules")

@app.post("/api/groups/{group_id}/rules", response_model=RuleSchema, tags=["Rules"])
async def create_rule(group_id: int, rule: RuleCreateRequest, db: AsyncSession = Depends(get_db)):
    """Create a new rule for a group"""
    try:
        new_rule = Rule(
            group_id=group_id,
            text=rule.text,
            position=rule.position
        )
        db.add(new_rule)
        await db.commit()
        await db.refresh(new_rule)
        
        # Log the action
        log_entry = Log(
            group_id=group_id,
            admin_id=0,  # System
            user_id=0,
            action="RULE_ADD",
            reason=f"Added rule: {rule.text}",
            timestamp=datetime.utcnow()
        )
        db.add(log_entry)
        await db.commit()
        
        logger.info(f"✅ Created rule {new_rule.id} for group {group_id}")
        return new_rule
    except Exception as e:
        await db.rollback()
        logger.error(f"❌ Failed to create rule for group {group_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to create rule")

@app.put("/api/groups/{group_id}/rules/{rule_id}", response_model=RuleSchema, tags=["Rules"])
async def update_rule(group_id: int, rule_id: int, update_data: RuleUpdateRequest, db: AsyncSession = Depends(get_db)):
    """Update a rule in a group"""
    try:
        stmt = select(Rule).where(Rule.id == rule_id, Rule.group_id == group_id)
        result = await db.execute(stmt)
        rule = result.scalar_one_or_none()
        
        if not rule:
            raise HTTPException(status_code=404, detail="Rule not found")
        
        if update_data.text is not None:
            rule.text = update_data.text
        
        if update_data.position is not None:
            rule.position = update_data.position
        
        await db.commit()
        await db.refresh(rule)
        
        # Log the action
        log_entry = Log(
            group_id=group_id,
            admin_id=0,  # System
            user_id=0,
            action="RULE_UPDATE",
            reason=f"Updated rule {rule_id}",
            timestamp=datetime.utcnow()
        )
        db.add(log_entry)
        await db.commit()
        
        logger.info(f"✅ Updated rule {rule_id} for group {group_id}")
        return rule
    except Exception as e:
        await db.rollback()
        logger.error(f"❌ Failed to update rule {rule_id} for group {group_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to update rule")

@app.delete("/api/groups/{group_id}/rules/{rule_id}", tags=["Rules"])
async def delete_rule(group_id: int, rule_id: int, db: AsyncSession = Depends(get_db)):
    """Delete a rule from a group"""
    try:
        stmt = select(Rule).where(Rule.id == rule_id, Rule.group_id == group_id)
        result = await db.execute(stmt)
        rule = result.scalar_one_or_none()
        
        if not rule:
            raise HTTPException(status_code=404, detail="Rule not found")
        
        await db.delete(rule)
        await db.commit()
        
        # Log the action
        log_entry = Log(
            group_id=group_id,
            admin_id=0,  # System
            user_id=0,
            action="RULE_REMOVE",
            reason=f"Removed rule {rule_id}",
            timestamp=datetime.utcnow()
        )
        db.add(log_entry)
        await db.commit()
        
        logger.info(f"✅ Deleted rule {rule_id} from group {group_id}")
        return {"status": "deleted", "rule_id": rule_id}
    except Exception as e:
        await db.rollback()
        logger.error(f"❌ Failed to delete rule {rule_id} from group {group_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to delete rule")

# --- Auto-Moderation Endpoints ---
@app.get("/api/groups/{group_id}/automod", response_model=AutoModerationConfig, tags=["Auto-Moderation"])
async def get_automod_config(group_id: int, db: AsyncSession = Depends(get_db)):
    """Get auto-moderation configuration for a group"""
    try:
        stmt = select(Group).where(Group.id == group_id)
        result = await db.execute(stmt)
        group = result.scalar_one_or_none()
        
        if not group:
            raise HTTPException(status_code=404, detail="Group not found")
        
        # Extract auto-moderation config from group
        config = group.anti_spam_config or {}
        
        return AutoModerationConfig(
            enabled=config.get("enabled", False),
            spam_threshold=config.get("threshold", 5),
            spam_window_seconds=config.get("window_sec", 10),
            delete_spam=config.get("delete_spam", True),
            warn_for_spam=config.get("warn_for_spam", True),
            banned_words=config.get("banned_words", []),
            max_mentions=config.get("max_mentions", 5)
        )
    except Exception as e:
        logger.error(f"❌ Failed to get auto-moderation config for group {group_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to get auto-moderation config")

@app.put("/api/groups/{group_id}/automod", response_model=dict, tags=["Auto-Moderation"])
async def update_automod_config(group_id: int, config: AutoModerationConfig, db: AsyncSession = Depends(get_db)):
    """Update auto-moderation configuration for a group"""
    try:
        stmt = select(Group).where(Group.id == group_id)
        result = await db.execute(stmt)
        group = result.scalar_one_or_none()
        
        if not group:
            raise HTTPException(status_code=404, detail="Group not found")
        
        # Update anti_spam_config
        group.anti_spam_config = {
            "enabled": config.enabled,
            "threshold": config.spam_threshold,
            "window_sec": config.spam_window_seconds,
            "delete_spam": config.delete_spam,
            "warn_for_spam": config.warn_for_spam,
            "banned_words": config.banned_words,
            "max_mentions": config.max_mentions
        }
        
        await db.commit()
        
        # Log the action
        log_entry = Log(
            group_id=group_id,
            admin_id=0,  # System
            user_id=0,
            action="SETTINGS_UPDATE",
            reason="Auto-moderation configuration updated",
            timestamp=datetime.utcnow()
        )
        db.add(log_entry)
        await db.commit()
        
        logger.info(f"✅ Updated auto-moderation config for group {group_id}")
        return {"status": "updated", "config": config.model_dump()}
    except Exception as e:
        await db.rollback()
        logger.error(f"❌ Failed to update auto-moderation config for group {group_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to update auto-moderation config")

# --- Welcome Message Endpoints ---
@app.get("/api/groups/{group_id}/welcome", response_model=WelcomeConfig, tags=["Welcome"])
async def get_welcome_config(group_id: int, db: AsyncSession = Depends(get_db)):
    """Get welcome message configuration for a group"""
    try:
        stmt = select(Group).where(Group.id == group_id)
        result = await db.execute(stmt)
        group = result.scalar_one_or_none()
        
        if not group:
            raise HTTPException(status_code=404, detail="Group not found")
        
        return WelcomeConfig(
            enabled=bool(group.welcome_msg),
            message=group.welcome_msg or "Welcome {name} to {group}!",
            delete_previous=True
        )
    except Exception as e:
        logger.error(f"❌ Failed to get welcome config for group {group_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to get welcome config")

@app.put("/api/groups/{group_id}/welcome", response_model=dict, tags=["Welcome"])
async def update_welcome_config(group_id: int, config: WelcomeConfig, db: AsyncSession = Depends(get_db)):
    """Update welcome message configuration for a group"""
    try:
        stmt = select(Group).where(Group.id == group_id)
        result = await db.execute(stmt)
        group = result.scalar_one_or_none()
        
        if not group:
            raise HTTPException(status_code=404, detail="Group not found")
        
        group.welcome_msg = config.message if config.enabled else None
        
        await db.commit()
        
        # Log the action
        log_entry = Log(
            group_id=group_id,
            admin_id=0,  # System
            user_id=0,
            action="SETTINGS_UPDATE",
            reason="Welcome message configuration updated",
            timestamp=datetime.utcnow()
        )
        db.add(log_entry)
        await db.commit()
        
        logger.info(f"✅ Updated welcome config for group {group_id}")
        return {"status": "updated", "config": config.model_dump()}
    except Exception as e:
        await db.rollback()
        logger.error(f"❌ Failed to update welcome config for group {group_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to update welcome config")

# --- Scan Messages Endpoint ---
@app.post("/api/groups/{group_id}/scan", response_model=dict, tags=["Analytics"])
async def scan_messages(
    group_id: int,
    request: ScanMessagesRequest,
    db: AsyncSession = Depends(get_db)
):
    """Scan recent messages for violations"""
    try:
        # This is a simplified implementation - in a real app, you would scan actual messages
        violations = 3
        deleted = 2
        warned = 1
        
        logger.info(f"🔍 Scanned {request.limit} messages in group {group_id}, found {violations} violations")
        
        # Log the action
        log_entry = Log(
            group_id=group_id,
            admin_id=0,  # System
            user_id=0,
            action="SCAN",
            reason=f"Scanned {request.limit} messages",
            duration=violations,
            timestamp=datetime.utcnow()
        )
        db.add(log_entry)
        await db.commit()
        
        return {
            "status": "success",
            "scan_result": {
                "messages_scanned": request.limit,
                "violations_found": violations,
                "messages_deleted": deleted,
                "users_warned": warned
            }
        }
        
    except Exception as e:
        logger.error(f"❌ Failed to scan messages in group {group_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to scan messages: {str(e)}")

# --- Statistics Endpoint ---
@app.get("/api/groups/{group_id}/stats", response_model=StatsResponse, tags=["Analytics"])
async def get_group_statistics(
    group_id: int,
    db: AsyncSession = Depends(get_db)
):
    """Get detailed group statistics"""
    try:
        # Get comprehensive statistics
        stmt_members = select(
            func.count().filter(Member.status == "member").label("active"),
            func.count().filter(Member.status == "banned").label("banned"),
            func.count().filter(Member.status == "left").label("left"),
            func.max(Member.join_date).label("newest"),
            func.min(Member.join_date).label("oldest")
        ).where(Member.group_id == group_id)
        member_stats = (await db.execute(stmt_members)).first()
        
        # Get message statistics
        stmt_messages = select(
            func.count().label("total"),
            func.count().filter(func.date(ChatMessage.created_at) == datetime.utcnow().date()).label("today"),
            func.count().filter(ChatMessage.is_deleted == True).label("deleted")
        ).where(ChatMessage.group_id == group_id)
        msg_stats = (await db.execute(stmt_messages)).first()
        
        # Get moderation statistics
        stmt_mod = select(
            func.count().filter(Warning.created_at >= datetime.utcnow() - timedelta(days=7)).label("warnings_7d"),
            func.count().filter(Ban.banned_at >= datetime.utcnow() - timedelta(days=7)).label("bans_7d")
        ).where(Warning.group_id == group_id)
        mod_stats = (await db.execute(stmt_mod)).first()
        
        # Get activity statistics
        stmt_activity = select(
            func.avg(ChatMessage.created_at).label("avg_time"),
            func.count().filter(ChatMessage.created_at >= datetime.utcnow() - timedelta(hours=1)).label("active_1h"),
            func.count().filter(ChatMessage.created_at >= datetime.utcnow() - timedelta(days=1)).label("active_24h")
        ).where(ChatMessage.group_id == group_id)
        activity_stats = (await db.execute(stmt_activity)).first()
        
        # Calculate growth rate
        if member_stats.oldest and member_stats.newest:
            days_active = (datetime.utcnow() - member_stats.oldest).days or 1
            growth_rate = member_stats.active / days_active
        else:
            growth_rate = 0.0
        
        # Calculate peak activity hour
        peak_hour = 0
        if activity_stats.avg_time:
            peak_hour = activity_stats.avg_time.hour
        
        # Calculate average messages per user
        avg_messages_per_user = 0
        if member_stats.active > 0:
            avg_messages_per_user = msg_stats.total / member_stats.active
        
        stats = {
            "total_members": member_stats.active + member_stats.banned + member_stats.left,
            "active_members": member_stats.active,
            "banned_members": member_stats.banned,
            "total_messages": msg_stats.total,
            "messages_today": msg_stats.today,
            "deleted_messages": msg_stats.deleted,
            "total_warnings": mod_stats.warnings_7d,
            "total_bans": mod_stats.bans_7d,
            "average_messages_per_user": avg_messages_per_user,
            "peak_activity_hour": peak_hour,
            "growth_rate": growth_rate
        }
        
        logger.info(f"📈 Generated statistics for group {group_id}")
        return stats
        
    except Exception as e:
        logger.error(f"❌ Failed to get statistics for group {group_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get statistics")

# --- Logs Endpoints ---
@app.get("/api/groups/{group_id}/logs", response_model=List[ModerationLog], tags=["Logs"])
async def get_moderation_logs(
    group_id: int,
    limit: int = 50,
    db: AsyncSession = Depends(get_db)
):
    """Get real moderation logs for the group"""
    try:
        stmt = select(Log).where(Log.group_id == group_id).order_by(Log.timestamp.desc()).limit(limit)
        result = await db.execute(stmt)
        logs = result.scalars().all()
        return logs
    except Exception as e:
        logger.error(f"❌ Error fetching logs for group {group_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to fetch logs")

# --- Chat & Member Endpoints ---
@app.post("/api/debug/seed/{group_id}", tags=["Debug"])
async def seed_data(group_id: int, db: AsyncSession = Depends(get_db)):
    """Seed dummy data for testing"""
    try:
        # await seed_dummy_data(db, group_id)  # Function removed in MongoDB migration
        logger.info(f"🌱 Seeded dummy data for group {group_id} (function not implemented)")
        return {"status": "seeded", "group_id": group_id, "note": "seed_dummy_data not implemented"}
    except Exception as e:
        logger.error(f"❌ Failed to seed data for group {group_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to seed data")

@app.get("/api/groups/{group_id}/members", response_model=list[MemberSchema], tags=["Members"])
async def list_members(group_id: int, db: AsyncSession = Depends(get_db)):
    """List all members in a group"""
    try:
        members = await get_members(db, group_id)
        logger.info(f"👥 Retrieved {len(members)} members for group {group_id}")
        return members
    except Exception as e:
        logger.error(f"❌ Failed to get members for group {group_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to get members")

@app.get("/api/groups/{group_id}/bans", response_model=list[BanSchema], tags=["Bans"])
async def list_bans(group_id: int, db: AsyncSession = Depends(get_db)):
    """List all banned users in a group"""
    try:
        bans = await get_bans(db, group_id)
        logger.info(f"🔨 Retrieved {len(bans)} bans for group {group_id}")
        return bans
    except Exception as e:
        logger.error(f"❌ Failed to get bans for group {group_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to get bans")

@app.get("/api/groups/{group_id}/chat", response_model=list[ChatMessageSchema], tags=["Chat"])
async def list_chat(group_id: int, db: AsyncSession = Depends(get_db)):
    """Get chat history for a group"""
    try:
        messages = await get_chat_history(db, group_id)
        logger.info(f"💬 Retrieved {len(messages)} messages for group {group_id}")
        return messages
    except Exception as e:
        logger.error(f"❌ Failed to get chat history for group {group_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to get chat history")

@app.post("/api/groups/{group_id}/chat/reply", tags=["Chat"])
async def reply_chat(
    group_id: int, 
    req: ChatMessageRequest, 
    bot: Bot = Depends(get_bot),
    db: AsyncSession = Depends(get_db)
):
    """Send a reply message to the group"""
    try:
        # Send message via bot
        sent_message = await bot.send_message(
            chat_id=group_id,
            text=f"[Admin Reply]: {req.text}"
        )
        
        # Add to chat history
        await add_chat_message(db, group_id, req.user_id, req.user_name, req.text, is_admin=True)
        
        logger.info(f"📤 Admin reply sent to group {group_id} (Message ID: {sent_message.message_id})")
        
        return {
            "status": "sent",
            "message_id": sent_message.message_id,
            "group_id": group_id,
            "timestamp": datetime.utcnow().isoformat()
        }
        
    except Exception as e:
        logger.error(f"❌ Failed to send reply to group {group_id}: {str(e)}")
        raise HTTPException(status_code=400, detail=f"Failed to send message: {str(e)}")

# --- Error Handlers ---
@app.exception_handler(404)
async def not_found_exception_handler(request, exc):
    """Custom 404 error handler"""
    logger.warning(f"⚠️ 404 Not Found: {request.url}")
    return JSONResponse(
        status_code=404,
        content={
            "detail": "Resource not found",
            "path": str(request.url),
            "timestamp": datetime.utcnow().isoformat()
        }
    )

@app.exception_handler(500)
async def internal_exception_handler(request, exc):
    """Custom 500 error handler"""
    logger.error(f"❌ 500 Internal Error at {request.url}: {str(exc)}")
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Internal server error",
            "path": str(request.url),
            "timestamp": datetime.utcnow().isoformat()
        }
    )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001, reload=True)