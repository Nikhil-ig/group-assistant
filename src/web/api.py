# from fastapi import FastAPI, HTTPException, Depends, status
# from fastapi.staticfiles import StaticFiles
# from fastapi.responses import FileResponse, RedirectResponse, JSONResponse
# from pydantic import BaseModel, Field
# from sqlalchemy.ext.asyncio import AsyncSession
# from sqlalchemy import select, func, update
# from sqlalchemy.exc import SQLAlchemyError
# from aiogram import Bot
# from aiogram.types import ChatPermissions
# from datetime import datetime, timedelta
# import os
# import logging
# from typing import Optional, List, Dict, Any
# from src.web.auth import validate_telegram_hash
# from src.web.websockets import router as ws_router
# from src.services.database import (
#     AsyncSessionLocal, get_group_config, update_welcome,
#     get_members, get_bans, get_rules, get_chat_history, add_chat_message, seed_dummy_data
# )
# from src.models.group import (
#     Group, GroupConfig, MemberSchema, BanSchema, RuleSchema, ChatMessageSchema,
#     Member, Ban, ChatMessage, Warning, AntiSpamConfig, BlacklistedItem
# )
# from src.config.settings import settings

# # Configure logging
# logging.basicConfig(level=logging.INFO)
# logger = logging.getLogger(__name__)

# app = FastAPI(title="Telegram Bot Admin API", version="1.0.0")

# app.include_router(ws_router)

# # Mount static files (Dashboard)
# static_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
# logger.info(f"🔧 Mounting static files from: {static_dir}")
# if not os.path.exists(static_dir):
#     os.makedirs(static_dir, exist_ok=True)
# app.mount("/static", StaticFiles(directory=static_dir, html=True), name="static")

# @app.get("/")
# async def read_root():
#     """Serve the main dashboard page"""
#     index_path = os.path.join(static_dir, "index.html")
#     if not os.path.exists(index_path):
#         # Create a simple placeholder if index.html doesn't exist
#         with open(index_path, "w") as f:
#             f.write("<h1>Admin Dashboard</h1><p>Loading...</p>")
#     return FileResponse(index_path)

# # Dependency to get DB session
# async def get_db() -> AsyncSession:
#     """Get database session with proper cleanup"""
#     session = AsyncSessionLocal()
#     try:
#         yield session
#     finally:
#         await session.close()

# # Dependency to get Bot instance
# async def get_bot() -> Bot:
#     """Get Bot instance with proper cleanup"""
#     bot = Bot(token=settings.BOT_TOKEN)
#     try:
#         yield bot
#     finally:
#         await bot.session.close()

# @app.get("/health")
# async def health_check():
#     """Health check endpoint"""
#     return {
#         "status": "ok", 
#         "timestamp": datetime.utcnow().isoformat(),
#         "service": "telegram-bot-api"
#     }

# # --- Authentication Endpoints ---
# class TelegramAuthData(BaseModel):
#     id: int
#     first_name: str
#     username: str = ""
#     photo_url: str = ""
#     auth_date: int
#     hash: str

# @app.post("/auth/telegram")
# async def telegram_auth(data: TelegramAuthData):
#     """Validate Telegram authentication data"""
#     try:
#         if not validate_telegram_hash(data.model_dump()):
#             logger.warning(f"⚠️ Invalid auth data attempt for user {data.id}")
#             raise HTTPException(status_code=401, detail="Invalid auth data")
        
#         logger.info(f"✅ User {data.id} authenticated successfully")
#         return {
#             "token": f"mock-jwt-token-{data.id}",
#             "user": {
#                 "id": data.id,
#                 "first_name": data.first_name,
#                 "username": data.username,
#                 "photo_url": data.photo_url
#             }
#         }
#     except Exception as e:
#         logger.error(f"❌ Authentication error: {str(e)}")
#         raise HTTPException(status_code=500, detail="Authentication failed")

# # --- Command Request Models ---
# class BanUserRequest(BaseModel):
#     user_id: int = Field(..., description="ID of the user to ban")
#     reason: str = Field("No reason provided", description="Reason for banning the user")

# class KickUserRequest(BaseModel):
#     user_id: int = Field(..., description="ID of the user to kick")
#     reason: str = Field("No reason provided", description="Reason for kicking the user")

# class MuteUserRequest(BaseModel):
#     user_id: int = Field(..., description="ID of the user to mute")
#     duration_minutes: int = Field(60, ge=1, le=1440, description="Duration of mute in minutes (1-1440)")
#     reason: str = Field("No reason provided", description="Reason for muting the user")

# class WarnUserRequest(BaseModel):
#     user_id: int = Field(..., description="ID of the user to warn")
#     reason: str = Field("No reason provided", description="Reason for warning the user")

# class PurgeMessagesRequest(BaseModel):
#     count: int = Field(..., ge=1, le=100, description="Number of messages to delete (1-100)")

# class PinMessageRequest(BaseModel):
#     message_id: int = Field(..., description="ID of the message to pin")
#     disable_notification: bool = Field(False, description="Disable notification for pinned message")

# class BlacklistItemRequest(BaseModel):
#     file_unique_id: str = Field(..., description="Unique ID of the file")
#     file_id: str = Field(..., description="File ID of the media")
#     type: str = Field(..., description="Type of media: 'sticker', 'gif', or 'sticker_pack'")
#     pack_name: Optional[str] = Field(None, description="Name of the sticker pack (if applicable)")

# class NightModeRequest(BaseModel):
#     enabled: bool = Field(..., description="Enable or disable night mode")
#     start_hour: Optional[int] = Field(0, ge=0, le=23, description="Start hour for night mode (0-23)")
#     end_hour: Optional[int] = Field(7, ge=0, le=23, description="End hour for night mode (0-23)")

# class MediaLockRequest(BaseModel):
#     type: str = Field(..., description="Type of media to lock: 'sticker', 'gif', 'voice', 'links', or 'all'")
#     lock: bool = Field(..., description="True to lock, False to unlock")

# class UpdateGroupRequest(BaseModel):
#     welcome_msg: Optional[str] = None
#     anti_spam: Optional[AntiSpamConfig] = None
#     helpline_group_id: Optional[int] = None
#     auto_delete_commands: Optional[bool] = None
#     night_mode_enabled: Optional[bool] = None
#     night_mode_start: Optional[int] = None
#     night_mode_end: Optional[int] = None
#     block_stickers: Optional[bool] = None
#     block_gifs: Optional[bool] = None
#     block_voice: Optional[bool] = None
#     block_links: Optional[bool] = None
#     log_channel_id: Optional[int] = None

# class BlacklistSchema(BaseModel):
#     id: int
#     file_unique_id: str
#     type: str
#     pack_name: Optional[str] = None
#     added_by: int
#     created_at: datetime

# # --- Group Management Endpoints ---
# @app.get("/api/groups/{group_id}")
# async def get_group(group_id: int, db: AsyncSession = Depends(get_db)):
#     """Get group configuration and statistics"""
#     try:
#         # Get group config
#         stmt = select(Group).where(Group.id == group_id)
#         result = await db.execute(stmt)
#         group = result.scalar_one_or_none()
        
#         if not group:
#             logger.info(f"🆕 Creating new group entry for ID: {group_id}")
#             group = Group(id=group_id, group_name="New Group")
#             db.add(group)
#             await db.commit()
#             await db.refresh(group)
        
#         # Calculate statistics
#         member_count = (await db.execute(
#             select(func.count()).where(Member.group_id == group_id, Member.status == "member")
#         )).scalar() or 0
        
#         ban_count = (await db.execute(
#             select(func.count()).where(Ban.group_id == group_id)
#         )).scalar() or 0
        
#         today = datetime.utcnow().date()
#         msg_count = (await db.execute(
#             select(func.count()).where(
#                 ChatMessage.group_id == group_id, 
#                 func.date(ChatMessage.created_at) == today
#             )
#         )).scalar() or 0
        
#         # Prepare response
#         resp = group.to_pydantic().model_dump()
#         resp["stats"] = {
#             "members": member_count,
#             "bans": ban_count,
#             "messages_today": msg_count,
#             "last_updated": datetime.utcnow().isoformat()
#         }
        
#         logger.info(f"📊 Retrieved group data for ID: {group_id}")
#         return resp
        
#     except SQLAlchemyError as e:
#         logger.error(f"❌ Database error getting group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Database error")
#     except Exception as e:
#         logger.error(f"❌ Unexpected error getting group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Internal server error")

# @app.put("/api/groups/{group_id}/config")
# async def update_group_config(
#     group_id: int, 
#     req: UpdateGroupRequest, 
#     db: AsyncSession = Depends(get_db)
# ):
#     """Update group configuration"""
#     try:
#         stmt = select(Group).where(Group.id == group_id)
#         result = await db.execute(stmt)
#         group = result.scalar_one_or_none()
        
#         if not group:
#             logger.warning(f"⚠️ Group {group_id} not found for config update")
#             raise HTTPException(status_code=404, detail="Group not found")
        
#         # Update fields if provided
#         update_fields = {}
#         if req.welcome_msg is not None: 
#             group.welcome_msg = req.welcome_msg
#             update_fields["welcome_msg"] = req.welcome_msg
#         if req.anti_spam is not None: 
#             group.anti_spam_config = req.anti_spam.model_dump()
#             update_fields["anti_spam"] = req.anti_spam.model_dump()
#         if req.helpline_group_id is not None: 
#             group.helpline_group_id = req.helpline_group_id
#             update_fields["helpline_group_id"] = req.helpline_group_id
#         if req.auto_delete_commands is not None: 
#             group.auto_delete_commands = req.auto_delete_commands
#             update_fields["auto_delete_commands"] = req.auto_delete_commands
#         if req.night_mode_enabled is not None: 
#             group.night_mode_enabled = req.night_mode_enabled
#             update_fields["night_mode_enabled"] = req.night_mode_enabled
#         if req.night_mode_start is not None: 
#             group.night_mode_start = req.night_mode_start
#             update_fields["night_mode_start"] = req.night_mode_start
#         if req.night_mode_end is not None: 
#             group.night_mode_end = req.night_mode_end
#             update_fields["night_mode_end"] = req.night_mode_end
#         if req.block_stickers is not None: 
#             group.block_stickers = req.block_stickers
#             update_fields["block_stickers"] = req.block_stickers
#         if req.block_gifs is not None: 
#             group.block_gifs = req.block_gifs
#             update_fields["block_gifs"] = req.block_gifs
#         if req.block_voice is not None: 
#             group.block_voice = req.block_voice
#             update_fields["block_voice"] = req.block_voice
#         if req.block_links is not None: 
#             group.block_links = req.block_links
#             update_fields["block_links"] = req.block_links
#         if req.log_channel_id is not None: 
#             group.log_channel_id = req.log_channel_id
#             update_fields["log_channel_id"] = req.log_channel_id
        
#         await db.commit()
#         logger.info(f"✅ Updated config for group {group_id}: {update_fields}")
#         return {"status": "updated", "updated_fields": list(update_fields.keys())}
        
#     except SQLAlchemyError as e:
#         await db.rollback()
#         logger.error(f"❌ Database error updating group {group_id} config: {str(e)}")
#         raise HTTPException(status_code=500, detail="Database error")
#     except Exception as e:
#         await db.rollback()
#         logger.error(f"❌ Unexpected error updating group {group_id} config: {str(e)}")
#         raise HTTPException(status_code=500, detail="Internal server error")

# # --- Blacklist Management Endpoints ---
# @app.get("/api/groups/{group_id}/blacklist", response_model=List[BlacklistSchema])
# async def get_blacklist(group_id: int, db: AsyncSession = Depends(get_db)):
#     """Get all blacklisted items for a group"""
#     try:
#         stmt = select(BlacklistedItem).where(BlacklistedItem.group_id == group_id)
#         result = await db.execute(stmt)
#         items = result.scalars().all()
        
#         logger.info(f"📋 Retrieved {len(items)} blacklisted items for group {group_id}")
#         return [
#             BlacklistSchema(
#                 id=item.id,
#                 file_unique_id=item.file_unique_id,
#                 type=item.type,
#                 pack_name=item.pack_name,
#                 added_by=item.added_by,
#                 created_at=item.created_at
#             ) for item in items
#         ]
#     except SQLAlchemyError as e:
#         logger.error(f"❌ Database error getting blacklist for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Database error")
#     except Exception as e:
#         logger.error(f"❌ Unexpected error getting blacklist for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Internal server error")

# @app.post("/api/groups/{group_id}/blacklist")
# async def add_to_blacklist(
#     group_id: int, 
#     request: BlacklistItemRequest, 
#     db: AsyncSession = Depends(get_db)
# ):
#     """Add an item to the blacklist"""
#     try:
#         # Check if already blacklisted
#         stmt = select(BlacklistedItem).where(
#             BlacklistedItem.group_id == group_id,
#             BlacklistedItem.file_unique_id == request.file_unique_id
#         )
#         existing = (await db.execute(stmt)).scalar_one_or_none()
        
#         if existing:
#             logger.warning(f"⚠️ Item {request.file_unique_id} already blacklisted in group {group_id}")
#             raise HTTPException(status_code=400, detail="Item already blacklisted")
        
#         # Create new blacklist item
#         item = BlacklistedItem(
#             group_id=group_id,
#             file_unique_id=request.file_unique_id,
#             file_id=request.file_id,
#             type=request.type,
#             pack_name=request.pack_name,
#             added_by=0  # System admin
#         )
#         db.add(item)
#         await db.commit()
#         await db.refresh(item)
        
#         logger.info(f"✅ Added {request.type} to blacklist in group {group_id}")
#         return {
#             "status": "success",
#             "item": BlacklistSchema(
#                 id=item.id,
#                 file_unique_id=item.file_unique_id,
#                 type=item.type,
#                 pack_name=item.pack_name,
#                 added_by=item.added_by,
#                 created_at=item.created_at
#             )
#         }
#     except SQLAlchemyError as e:
#         await db.rollback()
#         logger.error(f"❌ Database error adding to blacklist for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Database error")
#     except Exception as e:
#         await db.rollback()
#         logger.error(f"❌ Unexpected error adding to blacklist for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Internal server error")

# @app.delete("/api/groups/{group_id}/blacklist/{item_id}")
# async def delete_blacklist_item(
#     group_id: int, 
#     item_id: int, 
#     db: AsyncSession = Depends(get_db)
# ):
#     """Remove an item from the blacklist"""
#     try:
#         stmt = select(BlacklistedItem).where(
#             BlacklistedItem.id == item_id, 
#             BlacklistedItem.group_id == group_id
#         )
#         result = await db.execute(stmt)
#         item = result.scalar_one_or_none()
        
#         if not item:
#             logger.warning(f"⚠️ Blacklist item {item_id} not found in group {group_id}")
#             raise HTTPException(status_code=404, detail="Item not found")
        
#         await db.delete(item)
#         await db.commit()
        
#         logger.info(f"🗑️ Removed item {item_id} from blacklist in group {group_id}")
#         return {"status": "deleted", "item_id": item_id}
#     except SQLAlchemyError as e:
#         await db.rollback()
#         logger.error(f"❌ Database error deleting blacklist item {item_id} in group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Database error")
#     except Exception as e:
#         await db.rollback()
#         logger.error(f"❌ Unexpected error deleting blacklist item {item_id} in group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Internal server error")

# @app.get("/api/groups/{group_id}/blacklist/preview/{item_id}")
# async def get_blacklist_preview(
#     group_id: int, 
#     item_id: int, 
#     db: AsyncSession = Depends(get_db)
# ):
#     """Get preview URL for blacklisted sticker/GIF"""
#     try:
#         stmt = select(BlacklistedItem).where(
#             BlacklistedItem.id == item_id,
#             BlacklistedItem.group_id == group_id
#         )
#         result = await db.execute(stmt)
#         item = result.scalar_one_or_none()
        
#         if not item or not item.file_id:
#             logger.warning(f"⚠️ Item {item_id} not found or has no file_id in group {group_id}")
#             raise HTTPException(status_code=404, detail="Item not found or no file_id")
        
#         bot = Bot(token=settings.BOT_TOKEN)
#         try:
#             file = await bot.get_file(item.file_id)
#             file_path = file.file_path
            
#             if not file_path:
#                 raise HTTPException(status_code=404, detail="File path not available")
            
#             # Construct direct URL to Telegram file
#             file_url = f"https://api.telegram.org/file/bot{settings.BOT_TOKEN}/{file_path}"
            
#             logger.info(f"🖼️ Generated preview URL for item {item_id} in group {group_id}")
#             # return {
#             #     "url": file_url,
#             #     "type": item.type,
#             #     "pack_name": item.pack_name
#             # }
#             return RedirectResponse(url=file_url)
#         finally:
#             await bot.session.close()
            
#     except Exception as e:
#         logger.error(f"❌ Failed to fetch preview for item {item_id} in group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail=f"Failed to fetch preview: {str(e)}")

# # --- Moderation Command Endpoints ---
# @app.post("/api/groups/{group_id}/commands/ban")
# async def ban_user(
#     group_id: int,
#     request: BanUserRequest,
#     bot: Bot = Depends(get_bot),
#     db: AsyncSession = Depends(get_db)
# ):
#     """Ban a user from the group"""
#     try:
#         # Ban the user via Telegram API
#         await bot.ban_chat_member(chat_id=group_id, user_id=request.user_id)
        
#         # Add ban record to database
#         ban_record = Ban(
#             group_id=group_id,
#             user_id=request.user_id,
#             reason=request.reason,
#             banned_at=datetime.utcnow()
#         )
#         db.add(ban_record)
        
#         # Update member status if exists
#         stmt = select(Member).where(Member.user_id == request.user_id, Member.group_id == group_id)
#         result = await db.execute(stmt)
#         member = result.scalar_one_or_none()
#         if member:
#             member.status = "banned"
        
#         await db.commit()
#         logger.info(f"🔨 User {request.user_id} banned from group {group_id} - Reason: {request.reason}")
        
#         # Log to channel if configured
#         group_stmt = select(Group).where(Group.id == group_id)
#         group_result = await db.execute(group_stmt)
#         group = group_result.scalar_one_or_none()
        
#         if group and group.log_channel_id:
#             try:
#                 log_text = (
#                     f"🔨 <b>Ban Action</b>\n"
#                     f"• <b>Group:</b> {group.group_name}\n"
#                     f"• <b>User ID:</b> {request.user_id}\n"
#                     f"• <b>Reason:</b> {request.reason}\n"
#                     f"• <b>Time:</b> {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')}"
#                 )
#                 await bot.send_message(group.log_channel_id, log_text, parse_mode="HTML")
#             except Exception as log_error:
#                 logger.warning(f"⚠️ Failed to log ban action to channel: {str(log_error)}")
        
#         return {
#             "status": "success", 
#             "message": f"User {request.user_id} banned successfully",
#             "user_id": request.user_id,
#             "group_id": group_id
#         }
#     except Exception as e:
#         await db.rollback()
#         logger.error(f"❌ Failed to ban user {request.user_id} in group {group_id}: {str(e)}")
#         if "user not found" in str(e).lower() or "not a member" in str(e).lower():
#             raise HTTPException(
#                 status_code=404, 
#                 detail="User not found in the group or already banned"
#             )
#         raise HTTPException(status_code=400, detail=f"Failed to ban user: {str(e)}")

# @app.post("/api/groups/{group_id}/commands/kick")
# async def kick_user(
#     group_id: int,
#     request: KickUserRequest,
#     bot: Bot = Depends(get_bot),
#     db: AsyncSession = Depends(get_db)
# ):
#     """Kick a user from the group (they can rejoin)"""
#     try:
#         # Kick = ban + unban
#         await bot.ban_chat_member(chat_id=group_id, user_id=request.user_id)
#         await bot.unban_chat_member(chat_id=group_id, user_id=request.user_id)
        
#         logger.info(f"👢 User {request.user_id} kicked from group {group_id} - Reason: {request.reason}")
        
#         # Log to channel if configured
#         group_stmt = select(Group).where(Group.id == group_id)
#         group_result = await db.execute(group_stmt)
#         group = group_result.scalar_one_or_none()
        
#         if group and group.log_channel_id:
#             try:
#                 log_text = (
#                     f"👢 <b>Kick Action</b>\n"
#                     f"• <b>Group:</b> {group.group_name}\n"
#                     f"• <b>User ID:</b> {request.user_id}\n"
#                     f"• <b>Reason:</b> {request.reason}\n"
#                     f"• <b>Time:</b> {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')}"
#                 )
#                 await bot.send_message(group.log_channel_id, log_text, parse_mode="HTML")
#             except Exception as log_error:
#                 logger.warning(f"⚠️ Failed to log kick action to channel: {str(log_error)}")
        
#         return {
#             "status": "success", 
#             "message": f"User {request.user_id} kicked successfully",
#             "user_id": request.user_id,
#             "group_id": group_id
#         }
#     except Exception as e:
#         logger.error(f"❌ Failed to kick user {request.user_id} in group {group_id}: {str(e)}")
#         if "user not found" in str(e).lower() or "not a member" in str(e).lower():
#             raise HTTPException(
#                 status_code=404, 
#                 detail="User not found in the group"
#             )
#         raise HTTPException(status_code=400, detail=f"Failed to kick user: {str(e)}")

# @app.post("/api/groups/{group_id}/commands/mute")
# async def mute_user(
#     group_id: int,
#     request: MuteUserRequest,
#     bot: Bot = Depends(get_bot),
#     db: AsyncSession = Depends(get_db)
# ):
#     """Mute a user for specified duration"""
#     try:
#         until_date = datetime.now() + timedelta(minutes=request.duration_minutes)
#         permissions = ChatPermissions(can_send_messages=False)
        
#         await bot.restrict_chat_member(
#             chat_id=group_id,
#             user_id=request.user_id,
#             permissions=permissions,
#             until_date=until_date
#         )
        
#         logger.info(
#             f"🔇 User {request.user_id} muted in group {group_id} "
#             f"for {request.duration_minutes} minutes - Reason: {request.reason}"
#         )
        
#         # Log to channel if configured
#         group_stmt = select(Group).where(Group.id == group_id)
#         group_result = await db.execute(group_stmt)
#         group = group_result.scalar_one_or_none()
        
#         if group and group.log_channel_id:
#             try:
#                 log_text = (
#                     f"🔇 <b>Mute Action</b>\n"
#                     f"• <b>Group:</b> {group.group_name}\n"
#                     f"• <b>User ID:</b> {request.user_id}\n"
#                     f"• <b>Duration:</b> {request.duration_minutes} minutes\n"
#                     f"• <b>Reason:</b> {request.reason}\n"
#                     f"• <b>Time:</b> {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')}"
#                 )
#                 await bot.send_message(group.log_channel_id, log_text, parse_mode="HTML")
#             except Exception as log_error:
#                 logger.warning(f"⚠️ Failed to log mute action to channel: {str(log_error)}")
        
#         return {
#             "status": "success", 
#             "message": f"User {request.user_id} muted for {request.duration_minutes} minutes",
#             "user_id": request.user_id,
#             "group_id": group_id,
#             "duration_minutes": request.duration_minutes,
#             "expires_at": until_date.isoformat()
#         }
#     except Exception as e:
#         logger.error(f"❌ Failed to mute user {request.user_id} in group {group_id}: {str(e)}")
#         if "user not found" in str(e).lower() or "not a member" in str(e).lower():
#             raise HTTPException(
#                 status_code=404, 
#                 detail="User not found in the group"
#             )
#         raise HTTPException(status_code=400, detail=f"Failed to mute user: {str(e)}")

# @app.post("/api/groups/{group_id}/commands/warn")
# async def warn_user(
#     group_id: int,
#     request: WarnUserRequest,
#     bot: Bot = Depends(get_bot),
#     db: AsyncSession = Depends(get_db)
# ):
#     """Warn a user; ban after 3 warnings"""
#     try:
#         # Add warning to database
#         warning = Warning(
#             group_id=group_id,
#             user_id=request.user_id,
#             reason=request.reason,
#             admin_id=0  # System admin ID
#         )
#         db.add(warning)
#         await db.commit()
        
#         # Check warning count
#         stmt = select(func.count(Warning.id)).where(
#             Warning.group_id == group_id, 
#             Warning.user_id == request.user_id
#         )
#         count = (await db.execute(stmt)).scalar()
        
#         response_data = {
#             "status": "success",
#             "user_id": request.user_id,
#             "group_id": group_id,
#             "warnings": count,
#             "banned": False,
#             "message": f"User warned ({count}/3 warnings)"
#         }
        
#         # Auto-ban after 3 warnings
#         if count >= 3:
#             await bot.ban_chat_member(chat_id=group_id, user_id=request.user_id)
#             ban_record = Ban(
#                 group_id=group_id,
#                 user_id=request.user_id,
#                 reason="Exceeded warning limit",
#                 banned_at=datetime.utcnow()
#             )
#             db.add(ban_record)
            
#             stmt_member = select(Member).where(
#                 Member.user_id == request.user_id, 
#                 Member.group_id == group_id
#             )
#             member = (await db.execute(stmt_member)).scalar_one_or_none()
#             if member:
#                 member.status = "banned"
            
#             response_data["banned"] = True
#             response_data["message"] = "User banned after exceeding warning limit (3/3)"
#             logger.info(f"🔨 User {request.user_id} banned from group {group_id} after {count} warnings")
#         else:
#             logger.info(f"⚠️ User {request.user_id} warned in group {group_id} ({count}/3 warnings)")
        
#         await db.commit()
        
#         # Log to channel if configured
#         group_stmt = select(Group).where(Group.id == group_id)
#         group_result = await db.execute(group_stmt)
#         group = group_result.scalar_one_or_none()
        
#         if group and group.log_channel_id:
#             try:
#                 action = "Banned" if response_data["banned"] else "Warned"
#                 log_text = (
#                     f"{action} <b>Warning Action</b>\n"
#                     f"• <b>Group:</b> {group.group_name}\n"
#                     f"• <b>User ID:</b> {request.user_id}\n"
#                     f"• <b>Warning Count:</b> {count}/3\n"
#                     f"• <b>Reason:</b> {request.reason}\n"
#                     f"• <b>Time:</b> {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')}"
#                 )
#                 await bot.send_message(group.log_channel_id, log_text, parse_mode="HTML")
#             except Exception as log_error:
#                 logger.warning(f"⚠️ Failed to log warning action to channel: {str(log_error)}")
        
#         return response_data
#     except Exception as e:
#         await db.rollback()
#         logger.error(f"❌ Failed to warn user {request.user_id} in group {group_id}: {str(e)}")
#         if "user not found" in str(e).lower() or "not a member" in str(e).lower():
#             raise HTTPException(
#                 status_code=404, 
#                 detail="User not found in the group"
#             )
#         raise HTTPException(status_code=400, detail=f"Failed to warn user: {str(e)}")

# @app.post("/api/groups/{group_id}/commands/purge")
# async def purge_messages(
#     group_id: int,
#     request: PurgeMessagesRequest,
#     bot: Bot = Depends(get_bot),
#     db: AsyncSession = Depends(get_db)
# ):
#     """Delete the last N messages in the group"""
#     if request.count <= 0 or request.count > 100:
#         logger.warning(f"⚠️ Invalid purge count {request.count} for group {group_id}")
#         raise HTTPException(status_code=400, detail="Invalid message count (1-100)")
    
#     try:
#         deleted_count = 0
#         # Get the latest message to establish a baseline
#         # Note: This is a simplified approach - in production we would need to store message IDs
#         latest_message = await bot.send_message(chat_id=group_id, text="🧹 Purging messages...")
#         latest_msg_id = latest_message.message_id
        
#         # Delete messages from newest to oldest
#         for offset in range(1, request.count + 2):  # +1 for the status message, +1 for range()
#             msg_id = latest_msg_id - offset
#             try:
#                 await bot.delete_message(chat_id=group_id, message_id=msg_id)
#                 deleted_count += 1
#                 # Small delay to avoid flood limits
#                 await asyncio.sleep(0.1)
#             except Exception as delete_error:
#                 # Skip messages that can't be deleted (already deleted, not found, etc.)
#                 logger.debug(f"⏭️ Skipping message {msg_id}: {str(delete_error)}")
#                 continue
        
#         # Delete the status message
#         try:
#             await bot.delete_message(chat_id=group_id, message_id=latest_msg_id)
#         except:
#             pass
        
#         logger.info(f"🧹 Purged {deleted_count} messages in group {group_id}")
        
#         # Log to channel if configured
#         group_stmt = select(Group).where(Group.id == group_id)
#         group_result = await db.execute(group_stmt)
#         group = group_result.scalar_one_or_none()
        
#         if group and group.log_channel_id:
#             try:
#                 log_text = (
#                     f"🧹 <b>Purge Action</b>\n"
#                     f"• <b>Group:</b> {group.group_name}\n"
#                     f"• <b>Messages Deleted:</b> {deleted_count}/{request.count}\n"
#                     f"• <b>Time:</b> {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')}"
#                 )
#                 await bot.send_message(group.log_channel_id, log_text, parse_mode="HTML")
#             except Exception as log_error:
#                 logger.warning(f"⚠️ Failed to log purge action to channel: {str(log_error)}")
        
#         return {
#             "status": "success",
#             "deleted_count": deleted_count,
#             "requested_count": request.count,
#             "group_id": group_id
#         }
#     except Exception as e:
#         logger.error(f"❌ Failed to purge messages in group {group_id}: {str(e)}")
#         raise HTTPException(status_code=400, detail=f"Failed to purge messages: {str(e)}")

# @app.post("/api/groups/{group_id}/commands/pin")
# async def pin_message(
#     group_id: int,
#     request: PinMessageRequest,
#     bot: Bot = Depends(get_bot)
# ):
#     """Pin a message in the group"""
#     try:
#         await bot.pin_chat_message(
#             chat_id=group_id,
#             message_id=request.message_id,
#             disable_notification=request.disable_notification
#         )
        
#         logger.info(f"📌 Message {request.message_id} pinned in group {group_id}")
#         return {
#             "status": "success", 
#             "message": "Message pinned successfully",
#             "message_id": request.message_id,
#             "group_id": group_id,
#             "disable_notification": request.disable_notification
#         }
#     except Exception as e:
#         logger.error(f"❌ Failed to pin message {request.message_id} in group {group_id}: {str(e)}")
#         if "message to pin not found" in str(e).lower():
#             raise HTTPException(status_code=404, detail="Message not found")
#         raise HTTPException(status_code=400, detail=f"Failed to pin message: {str(e)}")

# @app.post("/api/groups/{group_id}/commands/unpin")
# async def unpin_message(
#     group_id: int,
#     request: PinMessageRequest,
#     bot: Bot = Depends(get_bot)
# ):
#     """Unpin a message in the group"""
#     try:
#         await bot.unpin_chat_message(
#             chat_id=group_id,
#             message_id=request.message_id
#         )
        
#         logger.info(f"📌 Message {request.message_id} unpinned in group {group_id}")
#         return {
#             "status": "success", 
#             "message": "Message unpinned successfully",
#             "message_id": request.message_id,
#             "group_id": group_id
#         }
#     except Exception as e:
#         logger.error(f"❌ Failed to unpin message {request.message_id} in group {group_id}: {str(e)}")
#         if "message to unpin not found" in str(e).lower() or "chat not found" in str(e).lower():
#             raise HTTPException(status_code=404, detail="Message not found or not pinned")
#         raise HTTPException(status_code=400, detail=f"Failed to unpin message: {str(e)}")

# @app.post("/api/groups/{group_id}/commands/toggle_nightmode")
# async def toggle_nightmode(
#     group_id: int,
#     request: NightModeRequest,
#     db: AsyncSession = Depends(get_db)
# ):
#     """Toggle night mode settings"""
#     try:
#         stmt = select(Group).where(Group.id == group_id)
#         result = await db.execute(stmt)
#         group = result.scalar_one_or_none()
        
#         if not group:
#             logger.warning(f"⚠️ Group {group_id} not found for night mode toggle")
#             raise HTTPException(status_code=404, detail="Group not found")
        
#         # Validate hours if enabled
#         if request.enabled:
#             if request.start_hour is None or request.end_hour is None:
#                 raise HTTPException(status_code=400, detail="Start and end hours are required when enabling night mode")
#             if request.start_hour == request.end_hour:
#                 raise HTTPException(status_code=400, detail="Start and end hours must be different")
        
#         # Update settings
#         group.night_mode_enabled = request.enabled
#         if request.enabled:
#             group.night_mode_start = request.start_hour
#             group.night_mode_end = request.end_hour
        
#         await db.commit()
#         logger.info(
#             f"🌙 Night mode {'enabled' if request.enabled else 'disabled'} for group {group_id} "
#             f"({request.start_hour}:00 - {request.end_hour}:00)"
#         )
        
#         return {
#             "status": "success", 
#             "night_mode": {
#                 "enabled": request.enabled,
#                 "start_hour": request.start_hour,
#                 "end_hour": request.end_hour
#             },
#             "group_id": group_id
#         }
#     except Exception as e:
#         await db.rollback()
#         logger.error(f"❌ Failed to toggle night mode for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=400, detail=f"Failed to update night mode: {str(e)}")

# @app.post("/api/groups/{group_id}/commands/lock_media")
# async def lock_media(
#     group_id: int,
#     request: MediaLockRequest,
#     db: AsyncSession = Depends(get_db)
# ):
#     """Lock or unlock specific media types"""
#     try:
#         stmt = select(Group).where(Group.id == group_id)
#         result = await db.execute(stmt)
#         group = result.scalar_one_or_none()
        
#         if not group:
#             logger.warning(f"⚠️ Group {group_id} not found for media lock")
#             raise HTTPException(status_code=404, detail="Group not found")
        
#         valid_types = ["sticker", "gif", "voice", "links", "all"]
#         if request.type not in valid_types:
#             raise HTTPException(
#                 status_code=400, 
#                 detail=f"Invalid media type. Valid types are: {', '.join(valid_types)}"
#             )
        
#         # Update media lock settings
#         if request.type == "all":
#             group.block_stickers = request.lock
#             group.block_gifs = request.lock
#             group.block_voice = request.lock
#             group.block_links = request.lock
#         elif request.type == "sticker":
#             group.block_stickers = request.lock
#         elif request.type == "gif":
#             group.block_gifs = request.lock
#         elif request.type == "voice":
#             group.block_voice = request.lock
#         elif request.type == "links":
#             group.block_links = request.lock
        
#         await db.commit()
#         action = "locked" if request.lock else "unlocked"
#         logger.info(f"🔒 Media type '{request.type}' {action} for group {group_id}")
        
#         return {
#             "status": "success", 
#             "action": action,
#             "media_type": request.type,
#             "group_id": group_id,
#             "settings": {
#                 "block_stickers": group.block_stickers,
#                 "block_gifs": group.block_gifs,
#                 "block_voice": group.block_voice,
#                 "block_links": group.block_links
#             }
#         }
#     except Exception as e:
#         await db.rollback()
#         logger.error(f"❌ Failed to update media lock settings for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=400, detail=f"Failed to update media settings: {str(e)}")

# # --- Chat & Member Endpoints ---
# class ChatMessageRequest(BaseModel):
#     user_id: int = Field(..., description="ID of the user sending the message")
#     user_name: str = Field(..., description="Name of the user")
#     text: str = Field(..., description="Message text")

# @app.post("/api/debug/seed/{group_id}")
# async def seed_data(group_id: int, db: AsyncSession = Depends(get_db)):
#     """Seed dummy data for testing"""
#     try:
#         await seed_dummy_data(db, group_id)
#         logger.info(f"🌱 Seeded dummy data for group {group_id}")
#         return {"status": "seeded", "group_id": group_id}
#     except Exception as e:
#         logger.error(f"❌ Failed to seed data for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to seed data")

# @app.get("/api/groups/{group_id}/members", response_model=list[MemberSchema])
# async def list_members(group_id: int, db: AsyncSession = Depends(get_db)):
#     """List all members in a group"""
#     try:
#         members = await get_members(db, group_id)
#         logger.info(f"👥 Retrieved {len(members)} members for group {group_id}")
#         return members
#     except Exception as e:
#         logger.error(f"❌ Failed to get members for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to get members")

# @app.get("/api/groups/{group_id}/bans", response_model=list[BanSchema])
# async def list_bans(group_id: int, db: AsyncSession = Depends(get_db)):
#     """List all banned users in a group"""
#     try:
#         bans = await get_bans(db, group_id)
#         logger.info(f"🔨 Retrieved {len(bans)} bans for group {group_id}")
#         return bans
#     except Exception as e:
#         logger.error(f"❌ Failed to get bans for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to get bans")

# @app.get("/api/groups/{group_id}/rules", response_model=list[RuleSchema])
# async def list_rules(group_id: int, db: AsyncSession = Depends(get_db)):
#     """List all rules for a group"""
#     try:
#         rules = await get_rules(db, group_id)
#         logger.info(f"📜 Retrieved {len(rules)} rules for group {group_id}")
#         return rules
#     except Exception as e:
#         logger.error(f"❌ Failed to get rules for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to get rules")

# @app.get("/api/groups/{group_id}/chat", response_model=list[ChatMessageSchema])
# async def list_chat(group_id: int, db: AsyncSession = Depends(get_db)):
#     """Get chat history for a group"""
#     try:
#         messages = await get_chat_history(db, group_id)
#         logger.info(f"💬 Retrieved {len(messages)} messages for group {group_id}")
#         return messages
#     except Exception as e:
#         logger.error(f"❌ Failed to get chat history for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to get chat history")

# @app.post("/api/groups/{group_id}/chat/reply")
# async def reply_chat(
#     group_id: int, 
#     req: ChatMessageRequest, 
#     bot: Bot = Depends(get_bot),
#     db: AsyncSession = Depends(get_db)
# ):
#     """Send a reply message to the group"""
#     try:
#         # Send message via bot
#         sent_message = await bot.send_message(
#             chat_id=group_id,
#             text=f"💬 <b>Admin Reply:</b>\n{req.text}",
#             parse_mode="HTML"
#         )
        
#         # Add to chat history
#         await add_chat_message(db, group_id, req.user_id, req.user_name, req.text, is_admin=True)
        
#         logger.info(f"📤 Admin reply sent to group {group_id} (Message ID: {sent_message.message_id})")
#         return {
#             "status": "sent",
#             "message_id": sent_message.message_id,
#             "group_id": group_id,
#             "timestamp": datetime.utcnow().isoformat()
#         }
#     except Exception as e:
#         logger.error(f"❌ Failed to send reply to group {group_id}: {str(e)}")
#         raise HTTPException(status_code=400, detail=f"Failed to send message: {str(e)}")

# # --- Error Handlers ---
# @app.exception_handler(404)
# async def not_found_exception_handler(request, exc):
#     """Custom 404 error handler"""
#     logger.warning(f"⚠️ 404 Not Found: {request.url}")
#     return JSONResponse(
#         status_code=404,
#         content={"detail": "Resource not found", "path": str(request.url)}
#     )

# @app.exception_handler(500)
# async def internal_exception_handler(request, exc):
#     """Custom 500 error handler"""
#     logger.error(f"❌ 500 Internal Error at {request.url}: {str(exc)}")
#     return JSONResponse(
#         status_code=500,
#         content={"detail": "Internal server error", "path": str(request.url)}
#     )


# # --- Logs ---

# @app.get("/api/groups/{group_id}/logs")
# async def get_moderation_logs(group_id: int, db: AsyncSession = Depends(get_db)):
#     """Get real moderation logs for the group"""
#     try:
#         # Create aliases for Member table to avoid ambiguity
#         TargetMember = aliased(Member)
        
#         # Get bans with user information
#         ban_query = (
#             select(
#                 Ban.banned_at.label('timestamp'),
#                 literal_column("'BAN'").label('action'),
#                 literal_column("'Admin'").label('admin_name'),
#                 TargetMember.full_name.label('target_name'),
#                 Ban.reason
#             )
#             .join(TargetMember, (Ban.user_id == TargetMember.user_id) & (Ban.group_id == TargetMember.group_id))
#             .where(Ban.group_id == group_id)
#             .order_by(Ban.banned_at.desc())
#             .limit(50)
#         )
#         ban_result = await db.execute(ban_query)
        
#         # Get warnings with user information
#         WarningTarget = aliased(Member)
#         warn_query = (
#             select(
#                 Warning.created_at.label('timestamp'),
#                 literal_column("'WARN'").label('action'),
#                 literal_column("'Admin'").label('admin_name'),
#                 WarningTarget.full_name.label('target_name'),
#                 Warning.reason
#             )
#             .join(WarningTarget, (Warning.user_id == WarningTarget.user_id) & (Warning.group_id == WarningTarget.group_id))
#             .where(Warning.group_id == group_id)
#             .order_by(Warning.created_at.desc())
#             .limit(50)
#         )
#         warn_result = await db.execute(warn_query)
        
#         # Combine results
#         logs = []
        
#         # Process bans
#         for row in ban_result.all():
#             logs.append({
#                 'timestamp': row.timestamp.isoformat() if hasattr(row.timestamp, 'isoformat') else str(row.timestamp),
#                 'action': row.action,
#                 'admin_name': row.admin_name,
#                 'target_name': row.target_name,
#                 'reason': row.reason
#             })
        
#         # Process warnings
#         for row in warn_result.all():
#             logs.append({
#                 'timestamp': row.timestamp.isoformat() if hasattr(row.timestamp, 'isoformat') else str(row.timestamp),
#                 'action': row.action,
#                 'admin_name': row.admin_name,
#                 'target_name': row.target_name,
#                 'reason': row.reason
#             })
        
#         # Sort all logs by timestamp descending
#         logs.sort(key=lambda x: x['timestamp'], reverse=True)
        
#         return logs[:100]  # Return up to 100 most recent logs
#     except Exception as e:
#         print(f"Error fetching logs: {e}")
#         return []



# # --- Additional Imports ---
# from sqlalchemy.orm import joinedload
# from sqlalchemy import and_, or_, text
# from datetime import date, timedelta
# import json
# from src.models.rules import Rule
# from src.models.auto_mod import BlockedWord, AutoModConfig
# from src.models.whitelist import WhitelistItem
# from src.models.report import Report
# from src.models.notification import NotificationSettings
# from src.utils.formatters import format_user_mention

# # --- Rule Management Endpoints ---
# @app.get("/api/groups/{group_id}/rules", response_model=List[RuleSchema])
# async def get_rules(group_id: int, db: AsyncSession = Depends(get_db)):
#     """Get all rules for a group"""
#     try:
#         stmt = select(Rule).where(Rule.group_id == group_id).order_by(Rule.position)
#         result = await db.execute(stmt)
#         rules = result.scalars().all()
        
#         logger.info(f"📜 Retrieved {len(rules)} rules for group {group_id}")
#         return rules
#     except Exception as e:
#         logger.error(f"❌ Failed to get rules for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to get rules")

# @app.post("/api/groups/{group_id}/rules")
# async def create_rule(
#     group_id: int,
#     rule_text: str = Field(..., min_length=5, description="Rule text content"),
#     db: AsyncSession = Depends(get_db)
# ):
#     """Create a new rule for the group"""
#     try:
#         # Get current maximum position
#         max_pos = (await db.execute(
#             select(func.max(Rule.position)).where(Rule.group_id == group_id)
#         )).scalar() or 0
        
#         new_rule = Rule(
#             group_id=group_id,
#             text=rule_text,
#             position=max_pos + 1,
#             created_at=datetime.utcnow()
#         )
#         db.add(new_rule)
#         await db.commit()
#         await db.refresh(new_rule)
        
#         logger.info(f"✅ Created new rule (ID: {new_rule.id}) for group {group_id}")
#         return {
#             "status": "created",
#             "rule": new_rule.to_pydantic() if hasattr(new_rule, 'to_pydantic') else new_rule
#         }
#     except Exception as e:
#         await db.rollback()
#         logger.error(f"❌ Failed to create rule for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to create rule")

# @app.put("/api/groups/{group_id}/rules/{rule_id}")
# async def update_rule(
#     group_id: int,
#     rule_id: int,
#     rule_text: str = Field(..., min_length=5, description="Updated rule text"),
#     db: AsyncSession = Depends(get_db)
# ):
#     """Update an existing rule"""
#     try:
#         stmt = select(Rule).where(Rule.id == rule_id, Rule.group_id == group_id)
#         result = await db.execute(stmt)
#         rule = result.scalar_one_or_none()
        
#         if not rule:
#             logger.warning(f"⚠️ Rule {rule_id} not found in group {group_id}")
#             raise HTTPException(status_code=404, detail="Rule not found")
        
#         rule.text = rule_text
#         rule.updated_at = datetime.utcnow()
#         await db.commit()
        
#         logger.info(f"✅ Updated rule {rule_id} for group {group_id}")
#         return {
#             "status": "updated",
#             "rule": rule.to_pydantic() if hasattr(rule, 'to_pydantic') else rule
#         }
#     except Exception as e:
#         await db.rollback()
#         logger.error(f"❌ Failed to update rule {rule_id} for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to update rule")

# @app.delete("/api/groups/{group_id}/rules/{rule_id}")
# async def delete_rule(
#     group_id: int,
#     rule_id: int,
#     db: AsyncSession = Depends(get_db)
# ):
#     """Delete a rule from the group"""
#     try:
#         stmt = select(Rule).where(Rule.id == rule_id, Rule.group_id == group_id)
#         result = await db.execute(stmt)
#         rule = result.scalar_one_or_none()
        
#         if not rule:
#             logger.warning(f"⚠️ Rule {rule_id} not found in group {group_id}")
#             raise HTTPException(status_code=404, detail="Rule not found")
        
#         await db.delete(rule)
        
#         # Reorder remaining rules
#         remaining_rules = (await db.execute(
#             select(Rule).where(Rule.group_id == group_id).order_by(Rule.position)
#         )).scalars().all()
        
#         for i, r in enumerate(remaining_rules, 1):
#             r.position = i
        
#         await db.commit()
        
#         logger.info(f"🗑️ Deleted rule {rule_id} from group {group_id}")
#         return {"status": "deleted", "rule_id": rule_id}
#     except Exception as e:
#         await db.rollback()
#         logger.error(f"❌ Failed to delete rule {rule_id} from group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to delete rule")

# @app.post("/api/groups/{group_id}/rules/reorder")
# async def reorder_rules(
#     group_id: int,
#     rule_order: List[int] = Field(..., description="List of rule IDs in new order"),
#     db: AsyncSession = Depends(get_db)
# ):
#     """Reorder rules in the group"""
#     try:
#         # Fetch all rules for this group
#         stmt = select(Rule).where(Rule.group_id == group_id)
#         result = await db.execute(stmt)
#         rules = result.scalars().all()
        
#         if len(rules) != len(rule_order):
#             raise HTTPException(status_code=400, detail="Rule count mismatch")
        
#         # Create ID to rule mapping
#         rule_map = {rule.id: rule for rule in rules}
        
#         # Update positions
#         for position, rule_id in enumerate(rule_order, 1):
#             if rule_id not in rule_map:
#                 raise HTTPException(status_code=400, detail=f"Rule ID {rule_id} not found")
#             rule_map[rule_id].position = position
        
#         await db.commit()
        
#         logger.info(f"🔄 Reordered {len(rules)} rules for group {group_id}")
#         return {"status": "reordered", "count": len(rules)}
#     except Exception as e:
#         await db.rollback()
#         logger.error(f"❌ Failed to reorder rules for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to reorder rules")

# # --- Auto-Moderation Endpoints ---
# @app.get("/api/groups/{group_id}/auto_mod")
# async def get_auto_mod_config(group_id: int, db: AsyncSession = Depends(get_db)):
#     """Get auto-moderation configuration for the group"""
#     try:
#         stmt = select(AutoModConfig).where(AutoModConfig.group_id == group_id)
#         result = await db.execute(stmt)
#         config = result.scalar_one_or_none()
        
#         if not config:
#             # Return default config
#             return {
#                 "enabled": False,
#                 "message_threshold": 5,
#                 "time_window": 10,
#                 "delete_messages": True,
#                 "warn_users": True,
#                 "ban_threshold": 3,
#                 "block_links": False,
#                 "block_media": False
#             }
        
#         return config.to_pydantic().model_dump() if hasattr(config, 'to_pydantic') else config
#     except Exception as e:
#         logger.error(f"❌ Failed to get auto-mod config for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to get auto-mod config")

# @app.put("/api/groups/{group_id}/auto_mod")
# async def update_auto_mod_config(
#     group_id: int,
#     config: dict,
#     db: AsyncSession = Depends(get_db)
# ):
#     """Update auto-moderation configuration"""
#     try:
#         stmt = select(AutoModConfig).where(AutoModConfig.group_id == group_id)
#         result = await db.execute(stmt)
#         current_config = result.scalar_one_or_none()
        
#         if not current_config:
#             current_config = AutoModConfig(group_id=group_id)
#             db.add(current_config)
        
#         # Update fields
#         for key, value in config.items():
#             if hasattr(current_config, key):
#                 setattr(current_config, key, value)
        
#         current_config.updated_at = datetime.utcnow()
#         await db.commit()
        
#         logger.info(f"✅ Updated auto-mod config for group {group_id}")
#         return {"status": "updated", "config": current_config}
#     except Exception as e:
#         await db.rollback()
#         logger.error(f"❌ Failed to update auto-mod config for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to update auto-mod config")

# # --- Blocked Words Endpoints ---
# @app.get("/api/groups/{group_id}/blocked_words")
# async def get_blocked_words(group_id: int, db: AsyncSession = Depends(get_db)):
#     """Get all blocked words for a group"""
#     try:
#         stmt = select(BlockedWord).where(BlockedWord.group_id == group_id)
#         result = await db.execute(stmt)
#         words = result.scalars().all()
        
#         logger.info(f"⚠️ Retrieved {len(words)} blocked words for group {group_id}")
#         return [word.word for word in words]
#     except Exception as e:
#         logger.error(f"❌ Failed to get blocked words for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to get blocked words")

# @app.post("/api/groups/{group_id}/blocked_words")
# async def add_blocked_word(
#     group_id: int,
#     word: str = Field(..., min_length=2, description="Word to block"),
#     db: AsyncSession = Depends(get_db)
# ):
#     """Add a word to the blocked words list"""
#     try:
#         word = word.strip().lower()
#         if len(word) < 2:
#             raise HTTPException(status_code=400, detail="Word too short")
        
#         # Check if already exists
#         stmt = select(BlockedWord).where(
#             BlockedWord.group_id == group_id,
#             BlockedWord.word == word
#         )
#         existing = (await db.execute(stmt)).scalar_one_or_none()
        
#         if existing:
#             raise HTTPException(status_code=400, detail="Word already blocked")
        
#         new_word = BlockedWord(
#             group_id=group_id,
#             word=word,
#             added_at=datetime.utcnow()
#         )
#         db.add(new_word)
#         await db.commit()
        
#         logger.info(f"✅ Added blocked word '{word}' for group {group_id}")
#         return {"status": "added", "word": word}
#     except Exception as e:
#         await db.rollback()
#         logger.error(f"❌ Failed to add blocked word for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to add blocked word")

# @app.delete("/api/groups/{group_id}/blocked_words/{word_id}")
# async def delete_blocked_word(
#     group_id: int,
#     word_id: int,
#     db: AsyncSession = Depends(get_db)
# ):
#     """Remove a word from the blocked words list"""
#     try:
#         stmt = select(BlockedWord).where(
#             BlockedWord.id == word_id,
#             BlockedWord.group_id == group_id
#         )
#         result = await db.execute(stmt)
#         word = result.scalar_one_or_none()
        
#         if not word:
#             raise HTTPException(status_code=404, detail="Blocked word not found")
        
#         await db.delete(word)
#         await db.commit()
        
#         logger.info(f"🗑️ Removed blocked word (ID: {word_id}) from group {group_id}")
#         return {"status": "deleted", "word_id": word_id}
#     except Exception as e:
#         await db.rollback()
#         logger.error(f"❌ Failed to delete blocked word {word_id} from group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to delete blocked word")

# # --- Whitelist Endpoints ---
# @app.get("/api/groups/{group_id}/whitelist")
# async def get_whitelist(group_id: int, db: AsyncSession = Depends(get_db)):
#     """Get all whitelisted users for a group"""
#     try:
#         stmt = select(WhitelistItem).where(WhitelistItem.group_id == group_id)
#         result = await db.execute(stmt)
#         items = result.scalars().all()
        
#         logger.info(f"🌟 Retrieved {len(items)} whitelisted users for group {group_id}")
#         return [
#             {
#                 "user_id": item.user_id,
#                 "reason": item.reason,
#                 "added_at": item.added_at.isoformat(),
#                 "added_by": item.added_by
#             } for item in items
#         ]
#     except Exception as e:
#         logger.error(f"❌ Failed to get whitelist for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to get whitelist")

# @app.post("/api/groups/{group_id}/whitelist")
# async def add_to_whitelist(
#     group_id: int,
#     user_id: int = Field(..., description="ID of the user to whitelist"),
#     reason: str = Field("No reason provided", description="Reason for whitelisting"),
#     db: AsyncSession = Depends(get_db)
# ):
#     """Add a user to the whitelist"""
#     try:
#         # Check if already whitelisted
#         stmt = select(WhitelistItem).where(
#             WhitelistItem.group_id == group_id,
#             WhitelistItem.user_id == user_id
#         )
#         existing = (await db.execute(stmt)).scalar_one_or_none()
        
#         if existing:
#             raise HTTPException(status_code=400, detail="User already whitelisted")
        
#         # Get user info
#         bot = Bot(token=settings.BOT_TOKEN)
#         try:
#             user = await bot.get_chat(user_id)
#             user_name = user.full_name
#         except Exception as e:
#             logger.warning(f"⚠️ Could not fetch user info for {user_id}: {str(e)}")
#             user_name = f"User {user_id}"
#         finally:
#             await bot.session.close()
        
#         # Add to whitelist
#         item = WhitelistItem(
#             group_id=group_id,
#             user_id=user_id,
#             reason=reason,
#             added_by=0,  # System admin
#             added_at=datetime.utcnow()
#         )
#         db.add(item)
        
#         # Update member record if exists
#         stmt_member = select(Member).where(
#             Member.user_id == user_id,
#             Member.group_id == group_id
#         )
#         result = await db.execute(stmt_member)
#         member = result.scalar_one_or_none()
        
#         if member:
#             member.is_whitelisted = True
        
#         await db.commit()
        
#         # Log action
#         group_stmt = select(Group).where(Group.id == group_id)
#         group = (await db.execute(group_stmt)).scalar_one_or_none()
#         if group and group.log_channel_id:
#             bot = Bot(token=settings.BOT_TOKEN)
#             try:
#                 log_text = (
#                     f"🌟 <b>Whitelist Action</b>\n"
#                     f"• <b>Group:</b> {group.group_name}\n"
#                     f"• <b>User:</b> {user_name} ({user_id})\n"
#                     f"• <b>Reason:</b> {reason}\n"
#                     f"• <b>Time:</b> {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')}"
#                 )
#                 await bot.send_message(group.log_channel_id, log_text, parse_mode="HTML")
#             finally:
#                 await bot.session.close()
        
#         logger.info(f"✅ Added user {user_id} to whitelist in group {group_id}")
#         return {
#             "status": "success",
#             "user_id": user_id,
#             "user_name": user_name,
#             "reason": reason
#         }
#     except Exception as e:
#         await db.rollback()
#         logger.error(f"❌ Failed to add user {user_id} to whitelist in group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to add to whitelist")

# @app.delete("/api/groups/{group_id}/whitelist/{user_id}")
# async def remove_from_whitelist(
#     group_id: int,
#     user_id: int,
#     db: AsyncSession = Depends(get_db)
# ):
#     """Remove a user from the whitelist"""
#     try:
#         stmt = select(WhitelistItem).where(
#             WhitelistItem.group_id == group_id,
#             WhitelistItem.user_id == user_id
#         )
#         result = await db.execute(stmt)
#         item = result.scalar_one_or_none()
        
#         if not item:
#             raise HTTPException(status_code=404, detail="User not in whitelist")
        
#         await db.delete(item)
        
#         # Update member record if exists
#         stmt_member = select(Member).where(
#             Member.user_id == user_id,
#             Member.group_id == group_id
#         )
#         result = await db.execute(stmt_member)
#         member = result.scalar_one_or_none()
        
#         if member:
#             member.is_whitelisted = False
        
#         await db.commit()
        
#         logger.info(f"❌ Removed user {user_id} from whitelist in group {group_id}")
#         return {"status": "removed", "user_id": user_id}
#     except Exception as e:
#         await db.rollback()
#         logger.error(f"❌ Failed to remove user {user_id} from whitelist in group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to remove from whitelist")

# # --- Welcome Message Endpoints ---
# @app.get("/api/groups/{group_id}/welcome/preview")
# async def preview_welcome_message(
#     group_id: int,
#     user_id: Optional[int] = None,
#     db: AsyncSession = Depends(get_db)
# ):
#     """Preview welcome message with user variables substituted"""
#     try:
#         stmt = select(Group).where(Group.id == group_id)
#         result = await db.execute(stmt)
#         group = result.scalar_one_or_none()
        
#         if not group or not group.welcome_msg:
#             raise HTTPException(status_code=404, detail="Welcome message not configured")
        
#         # Get user info if provided
#         user_name = "New Member"
#         username = ""
#         if user_id:
#             bot = Bot(token=settings.BOT_TOKEN)
#             try:
#                 user = await bot.get_chat(user_id)
#                 user_name = user.full_name
#                 username = user.username or ""
#             finally:
#                 await bot.session.close()
        
#         # Format the welcome message
#         welcome_text = group.welcome_msg.format(
#             name=user_name,
#             username=f"@{username}" if username else "",
#             group=group.group_name or "the group"
#         )
        
#         logger.info(f"🔍 Previewed welcome message for group {group_id}")
#         return {
#             "preview": welcome_text,
#             "original_template": group.welcome_msg
#         }
#     except Exception as e:
#         logger.error(f"❌ Failed to preview welcome message for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to preview welcome message")

# # --- Advanced Moderation Endpoints ---
# @app.post("/api/groups/{group_id}/scan")
# async def scan_messages(
#     group_id: int,
#     hours: int = Field(24, ge=1, le=168, description="Number of hours to scan back"),
#     db: AsyncSession = Depends(get_db)
# ):
#     """Scan recent messages for violations"""
#     try:
#         # Get time threshold
#         since = datetime.utcnow() - timedelta(hours=hours)
        
#         # Get messages to scan
#         stmt = select(ChatMessage).where(
#             ChatMessage.group_id == group_id,
#             ChatMessage.created_at >= since
#         ).order_by(ChatMessage.created_at.desc()).limit(500)
        
#         result = await db.execute(stmt)
#         messages = result.scalars().all()
        
#         # Get auto-mod config
#         auto_mod_stmt = select(AutoModConfig).where(AutoModConfig.group_id == group_id)
#         auto_mod = (await db.execute(auto_mod_stmt)).scalar_one_or_none()
        
#         # Get blocked words
#         blocked_stmt = select(BlockedWord).where(BlockedWord.group_id == group_id)
#         blocked_words = [bw.word for bw in (await db.execute(blocked_stmt)).scalars().all()]
        
#         violations = []
#         scanned_count = len(messages)
        
#         for msg in messages:
#             # Skip if no text
#             if not msg.text:
#                 continue
                
#             text_lower = msg.text.lower()
            
#             # Check for blocked words
#             for word in blocked_words:
#                 if word in text_lower:
#                     violations.append({
#                         "message_id": msg.id,
#                         "user_id": msg.user_id,
#                         "user_name": msg.user_name,
#                         "text": msg.text,
#                         "violation_type": "blocked_word",
#                         "details": {"word": word},
#                         "created_at": msg.created_at.isoformat()
#                     })
#                     break
            
#             # Check for links if blocked
#             if auto_mod and auto_mod.block_links:
#                 url_pattern = r"(https?://\S+|www\.\S+)"
#                 if re.search(url_pattern, text_lower):
#                     violations.append({
#                         "message_id": msg.id,
#                         "user_id": msg.user_id,
#                         "user_name": msg.user_name,
#                         "text": msg.text,
#                         "violation_type": "blocked_link",
#                         "details": {},
#                         "created_at": msg.created_at.isoformat()
#                     })
        
#         logger.info(f"🔍 Scanned {scanned_count} messages in group {group_id}, found {len(violations)} violations")
#         return {
#             "status": "completed",
#             "scanned_count": scanned_count,
#             "violation_count": len(violations),
#             "violations": violations[:50],  # Limit to 50 for response size
#             "time_range": f"Last {hours} hours"
#         }
#     except Exception as e:
#         logger.error(f"❌ Failed to scan messages for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to scan messages")

# @app.get("/api/groups/{group_id}/stats")
# async def get_group_stats(
#     group_id: int,
#     days: int = Field(30, ge=1, le=365, description="Number of days for statistics"),
#     db: AsyncSession = Depends(get_db)
# ):
#     """Get comprehensive group statistics"""
#     try:
#         since = datetime.utcnow() - timedelta(days=days)
        
#         # Get message counts by day
#         stmt = select(
#             func.date(ChatMessage.created_at).label('date'),
#             func.count().label('count')
#         ).where(
#             ChatMessage.group_id == group_id,
#             ChatMessage.created_at >= since
#         ).group_by(func.date(ChatMessage.created_at)).order_by(func.date(ChatMessage.created_at))
        
#         result = await db.execute(stmt)
#         daily_messages = [{"date": r.date.isoformat(), "count": r.count} for r in result.all()]
        
#         # Get active users count
#         active_users = (await db.execute(
#             select(func.count(func.distinct(ChatMessage.user_id))).where(
#                 ChatMessage.group_id == group_id,
#                 ChatMessage.created_at >= since
#             )
#         )).scalar() or 0
        
#         # Get moderation actions
#         ban_count = (await db.execute(
#             select(func.count()).where(
#                 Ban.group_id == group_id,
#                 Ban.banned_at >= since
#             )
#         )).scalar() or 0
        
#         warn_count = (await db.execute(
#             select(func.count()).where(
#                 Warning.group_id == group_id,
#                 Warning.created_at >= since
#             )
#         )).scalar() or 0
        
#         # Get growth statistics
#         stmt_members = select(
#             func.date(Member.join_date).label('date'),
#             func.count().label('count')
#         ).where(
#             Member.group_id == group_id,
#             Member.join_date >= since
#         ).group_by(func.date(Member.join_date)).order_by(func.date(Member.join_date))
        
#         result = await db.execute(stmt_members)
#         daily_joins = [{"date": r.date.isoformat(), "count": r.count} for r in result.all()]
        
#         # Get top active members
#         stmt_top = select(
#             ChatMessage.user_id,
#             ChatMessage.user_name,
#             func.count().label('message_count')
#         ).where(
#             ChatMessage.group_id == group_id,
#             ChatMessage.created_at >= since
#         ).group_by(ChatMessage.user_id, ChatMessage.user_name).order_by(func.count().desc()).limit(10)
        
#         result = await db.execute(stmt_top)
#         top_members = [{"user_id": r.user_id, "user_name": r.user_name, "message_count": r.message_count} for r in result.all()]
        
#         logger.info(f"📊 Retrieved stats for group {group_id} ({days} days)")
#         return {
#             "period": f"Last {days} days",
#             "message_stats": {
#                 "total": sum(item["count"] for item in daily_messages),
#                 "daily": daily_messages
#             },
#             "member_stats": {
#                 "active": active_users,
#                 "daily_joins": daily_joins
#             },
#             "moderation_stats": {
#                 "bans": ban_count,
#                 "warnings": warn_count
#             },
#             "top_members": top_members
#         }
#     except Exception as e:
#         logger.error(f"❌ Failed to get stats for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to get statistics")

# # --- Report Management Endpoints ---
# @app.get("/api/groups/{group_id}/reports")
# async def get_reports(
#     group_id: int,
#     status: Optional[str] = None,
#     limit: int = Field(20, ge=1, le=100),
#     offset: int = 0,
#     db: AsyncSession = Depends(get_db)
# ):
#     """Get reported messages for a group"""
#     try:
#         stmt = select(Report).where(Report.group_id == group_id)
        
#         if status:
#             stmt = stmt.where(Report.status == status)
        
#         stmt = stmt.order_by(Report.created_at.desc()).offset(offset).limit(limit)
#         result = await db.execute(stmt)
#         reports = result.scalars().all()
        
#         # Get total count for pagination
#         count_stmt = select(func.count()).where(Report.group_id == group_id)
#         if status:
#             count_stmt = count_stmt.where(Report.status == status)
#         total = (await db.execute(count_stmt)).scalar()
        
#         logger.info(f"📊 Retrieved {len(reports)} reports for group {group_id}")
#         return {
#             "reports": [
#                 {
#                     "id": r.id,
#                     "message_id": r.message_id,
#                     "reported_user_id": r.reported_user_id,
#                     "reported_user_name": r.reported_user_name,
#                     "reporter_id": r.reporter_id,
#                     "reporter_name": r.reporter_name,
#                     "reason": r.reason,
#                     "status": r.status,
#                     "created_at": r.created_at.isoformat(),
#                     "handled_at": r.handled_at.isoformat() if r.handled_at else None,
#                     "handled_by": r.handled_by
#                 } for r in reports
#             ],
#             "pagination": {
#                 "total": total,
#                 "limit": limit,
#                 "offset": offset,
#                 "has_more": offset + limit < total
#             }
#         }
#     except Exception as e:
#         logger.error(f"❌ Failed to get reports for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to get reports")

# @app.post("/api/groups/{group_id}/reports/{report_id}/handle")
# async def handle_report(
#     group_id: int,
#     report_id: int,
#     action: str = Field(..., description="Action to take: 'ban', 'warn', 'delete', 'ignore'"),
#     reason: str = Field("No reason provided", description="Reason for action"),
#     db: AsyncSession = Depends(get_db),
#     bot: Bot = Depends(get_bot)
# ):
#     """Handle a user report with moderation action"""
#     try:
#         stmt = select(Report).where(Report.id == report_id, Report.group_id == group_id)
#         result = await db.execute(stmt)
#         report = result.scalar_one_or_none()
        
#         if not report:
#             raise HTTPException(status_code=404, detail="Report not found")
        
#         if report.status != "pending":
#             raise HTTPException(status_code=400, detail="Report already handled")
        
#         # Take action based on type
#         if action == "ban":
#             await bot.ban_chat_member(chat_id=group_id, user_id=report.reported_user_id)
#             report.status = "banned"
#         elif action == "warn":
#             # Add warning to database
#             warning = Warning(
#                 group_id=group_id,
#                 user_id=report.reported_user_id,
#                 reason=f"Report handling: {reason}",
#                 admin_id=0  # System
#             )
#             db.add(warning)
#             report.status = "warned"
#         elif action == "delete":
#             try:
#                 await bot.delete_message(chat_id=group_id, message_id=report.message_id)
#                 report.status = "deleted"
#             except Exception as e:
#                 logger.warning(f"⚠️ Could not delete message {report.message_id}: {str(e)}")
#         elif action == "ignore":
#             report.status = "ignored"
#         else:
#             raise HTTPException(status_code=400, detail="Invalid action")
        
#         # Update report
#         report.handled_at = datetime.utcnow()
#         report.handled_by = 0  # System
#         report.handling_notes = reason
        
#         await db.commit()
        
#         # Log action
#         group_stmt = select(Group).where(Group.id == group_id)
#         group = (await db.execute(group_stmt)).scalar_one_or_none()
#         if group and group.log_channel_id:
#             try:
#                 action_text = {
#                     "ban": "🔨 Banned User",
#                     "warn": "⚠️ Warned User",
#                     "delete": "🧹 Deleted Message",
#                     "ignore": "✅ Ignored Report"
#                 }.get(action, action)
                
#                 log_text = (
#                     f"<b>{action_text}</b>\n"
#                     f"• <b>Group:</b> {group.group_name}\n"
#                     f"• <b>Report ID:</b> {report_id}\n"
#                     f"• <b>Reported User:</b> {report.reported_user_name} ({report.reported_user_id})\n"
#                     f"• <b>Reporter:</b> {report.reporter_name} ({report.reporter_id})\n"
#                     f"• <b>Reason:</b> {reason}\n"
#                     f"• <b>Time:</b> {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')}"
#                 )
#                 await bot.send_message(group.log_channel_id, log_text, parse_mode="HTML")
#             except Exception as e:
#                 logger.warning(f"⚠️ Failed to log report handling: {str(e)}")
        
#         logger.info(f"✅ Handled report {report_id} for group {group_id} with action: {action}")
#         return {
#             "status": "handled",
#             "report_id": report_id,
#             "action": action,
#             "reason": reason
#         }
#     except Exception as e:
#         await db.rollback()
#         logger.error(f"❌ Failed to handle report {report_id} for group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to handle report")

# # --- Improved Logs Endpoint ---
# @app.get("/api/groups/{group_id}/logs")
# async def get_moderation_logs(
#     group_id: int,
#     action_type: Optional[str] = None,
#     days: int = Field(30, ge=1, le=90),
#     page: int = Field(1, ge=1),
#     page_size: int = Field(20, ge=1, le=100),
#     db: AsyncSession = Depends(get_db)
# ):
#     """Get real moderation logs for the group with filtering and pagination"""
#     try:
#         since = datetime.utcnow() - timedelta(days=days)
        
#         # Create aliases for Member table to avoid ambiguity
#         TargetMember = aliased(Member)
#         AdminMember = aliased(Member)
        
#         # Base query for logs
#         base_query = select(
#             func.coalesce(Ban.banned_at, Warning.created_at).label('timestamp'),
#             func.coalesce(
#                 literal_column("'BAN'"), 
#                 literal_column("'WARN'")
#             ).label('action'),
#             func.coalesce(
#                 AdminMember.full_name,
#                 literal_column("'System'")
#             ).label('admin_name'),
#             TargetMember.full_name.label('target_name'),
#             func.coalesce(Ban.reason, Warning.reason).label('reason')
#         ).outerjoin(
#             TargetMember, 
#             (Ban.user_id == TargetMember.user_id) & (Ban.group_id == TargetMember.group_id) | 
#             (Warning.user_id == TargetMember.user_id) & (Warning.group_id == TargetMember.group_id)
#         ).outerjoin(
#             AdminMember,
#             (Ban.admin_id == AdminMember.user_id) & (Ban.group_id == AdminMember.group_id) | 
#             (Warning.admin_id == AdminMember.user_id) & (Warning.group_id == AdminMember.group_id)
#         ).where(
#             (Ban.group_id == group_id) | (Warning.group_id == group_id)
#         ).where(
#             (Ban.banned_at >= since) | (Warning.created_at >= since)
#         )
        
#         # Apply action type filter
#         if action_type:
#             if action_type.upper() == 'BAN':
#                 base_query = base_query.where(Ban.id.isnot(None))
#             elif action_type.upper() == 'WARN':
#                 base_query = base_query.where(Warning.id.isnot(None))
#             else:
#                 raise HTTPException(status_code=400, detail="Invalid action type")
        
#         # Get total count
#         count_query = select(func.count()).select_from(base_query.subquery())
#         total = (await db.execute(count_query)).scalar()
        
#         # Apply pagination and ordering
#         logs_query = base_query.order_by(
#             func.coalesce(Ban.banned_at, Warning.created_at).desc()
#         ).offset((page-1) * page_size).limit(page_size)
        
#         result = await db.execute(logs_query)
#         rows = result.all()
        
#         # Format results
#         logs = []
#         for row in rows:
#             logs.append({
#                 'timestamp': row.timestamp.isoformat() if hasattr(row.timestamp, 'isoformat') else str(row.timestamp),
#                 'action': row.action,
#                 'admin_name': row.admin_name,
#                 'target_name': row.target_name,
#                 'reason': row.reason
#             })
        
#         logger.info(f"📜 Retrieved {len(logs)} logs for group {group_id} (page {page})")
#         return {
#             "logs": logs,
#             "pagination": {
#                 "page": page,
#                 "page_size": page_size,
#                 "total": total,
#                 "total_pages": (total + page_size - 1) // page_size
#             },
#             "filters": {
#                 "action_type": action_type,
#                 "days": days
#             }
#         }
#     except Exception as e:
#         logger.error(f"❌ Error fetching logs for group {group_id}: {str(e)}")
#         logger.exception(e)  # Log full exception for debugging
#         raise HTTPException(status_code=500, detail=f"Failed to fetch logs: {str(e)}")

# # --- User Profile Endpoint ---
# @app.get("/api/groups/{group_id}/members/{user_id}/profile")
# async def get_user_profile(
#     group_id: int,
#     user_id: int,
#     db: AsyncSession = Depends(get_db)
# ):
#     """Get detailed profile information for a member"""
#     try:
#         # Get member data
#         stmt = select(Member).where(Member.group_id == group_id, Member.user_id == user_id)
#         result = await db.execute(stmt)
#         member = result.scalar_one_or_none()
        
#         if not member:
#             raise HTTPException(status_code=404, detail="Member not found in group")
        
#         # Get warning count
#         warn_count = (await db.execute(
#             select(func.count()).where(
#                 Warning.group_id == group_id,
#                 Warning.user_id == user_id
#             )
#         )).scalar() or 0
        
#         # Get ban status
#         is_banned = (await db.execute(
#             select(func.count()).where(
#                 Ban.group_id == group_id,
#                 Ban.user_id == user_id
#             )
#         )).scalar() or 0 > 0
        
#         # Get message count
#         msg_count = (await db.execute(
#             select(func.count()).where(
#                 ChatMessage.group_id == group_id,
#                 ChatMessage.user_id == user_id
#             )
#         )).scalar() or 0
        
#         # Get recent messages
#         recent_msgs = (await db.execute(
#             select(ChatMessage).where(
#                 ChatMessage.group_id == group_id,
#                 ChatMessage.user_id == user_id
#             ).order_by(ChatMessage.created_at.desc()).limit(5)
#         )).scalars().all()
        
#         # Check if user is whitelisted
#         is_whitelisted = (await db.execute(
#             select(func.count()).where(
#                 WhitelistItem.group_id == group_id,
#                 WhitelistItem.user_id == user_id
#             )
#         )).scalar() or 0 > 0
        
#         logger.info(f"👤 Retrieved profile for user {user_id} in group {group_id}")
#         return {
#             "user_id": member.user_id,
#             "full_name": member.full_name,
#             "username": member.username,
#             "status": member.status,
#             "join_date": member.join_date.isoformat(),
#             "last_active": member.last_active.isoformat() if member.last_active else None,
#             "warnings": warn_count,
#             "is_banned": is_banned,
#             "is_whitelisted": is_whitelisted,
#             "message_count": msg_count,
#             "recent_messages": [
#                 {
#                     "id": msg.id,
#                     "text": msg.text[:100] + "..." if msg.text and len(msg.text) > 100 else msg.text,
#                     "created_at": msg.created_at.isoformat()
#                 } for msg in recent_msgs
#             ]
#         }
#     except Exception as e:
#         logger.error(f"❌ Failed to get profile for user {user_id} in group {group_id}: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to get user profile")

# # --- Bot Status Endpoint ---
# @app.get("/api/status")
# async def get_bot_status(db: AsyncSession = Depends(get_db)):
#     """Get overall bot status and health information"""
#     try:
#         # Get total groups
#         total_groups = (await db.execute(
#             select(func.count()).select_from(Group)
#         )).scalar() or 0
        
#         # Get total members
#         total_members = (await db.execute(
#             select(func.count()).select_from(Member).where(Member.status == "member")
#         )).scalar() or 0
        
#         # Get total moderation actions today
#         today = datetime.utcnow().date()
#         total_actions = (await db.execute(
#             select(func.count()).select_from(Warning).where(func.date(Warning.created_at) == today)
#         )).scalar() or 0
        
#         total_actions += (await db.execute(
#             select(func.count()).select_from(Ban).where(func.date(Ban.banned_at) == today)
#         )).scalar() or 0
        
#         # Check bot connectivity
#         bot_status = "operational"
#         bot_latency = -1
#         try:
#             bot = Bot(token=settings.BOT_TOKEN)
#             start_time = datetime.utcnow()
#             await bot.get_me()
#             bot_latency = (datetime.utcnow() - start_time).total_seconds() * 1000  # ms
#         except Exception as e:
#             logger.error(f"❌ Bot connectivity check failed: {str(e)}")
#             bot_status = "degraded"
#         finally:
#             await bot.session.close()
        
#         # Get system uptime (simplified)
#         import time
#         uptime_seconds = time.time() - start_time.timestamp() if 'start_time' in globals() else 0
        
#         logger.info("📈 Retrieved bot status information")
#         return {
#             "status": "healthy",
#             "timestamp": datetime.utcnow().isoformat(),
#             "version": "2.1.0",
#             "bot": {
#                 "status": bot_status,
#                 "latency_ms": round(bot_latency, 2),
#                 "uptime_seconds": round(uptime_seconds)
#             },
#             "statistics": {
#                 "total_groups": total_groups,
#                 "total_members": total_members,
#                 "actions_today": total_actions
#             },
#             "database": {
#                 "status": "connected",
#                 "latency_ms": -1  # Would need to implement DB ping
#             }
#         }
#     except Exception as e:
#         logger.error(f"❌ Failed to get bot status: {str(e)}")
#         raise HTTPException(status_code=500, detail="Failed to retrieve status")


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
    AsyncSessionLocal, get_group_config, update_welcome,
    get_members, get_bans, get_rules, get_chat_history, add_chat_message, seed_dummy_data
)
from src.models.group import Group, Member, Ban, ChatMessage, Warning, BlacklistedItem, Log, Rule
from src.models.pydantic_models import (
    GroupConfig, MemberSchema, BanSchema, RuleSchema, ChatMessageSchema, AntiSpamConfig
)
from src.config.settings import settings

class ChatMessageRequest(BaseModel):
    user_id: int = Field(..., description="ID of the user sending the message")
    user_name: str = Field(..., description="Name of the user")
    text: str = Field(..., description="Message text")


# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Guardian Bot Admin API",
    description="API for managing Telegram group moderation",
    version="2.1.0"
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
    """Get database session with proper cleanup"""
    session = AsyncSessionLocal()
    try:
        yield session
    finally:
        await session.close()

# Dependency to get Bot instance
async def get_bot() -> Bot:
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
async def get_group(group_id: int, db: AsyncSession = Depends(get_db)):
    """Get group configuration and statistics"""
    try:
        # Get group config
        stmt = select(Group).where(Group.id == group_id)
        result = await db.execute(stmt)
        group = result.scalar_one_or_none()
        
        if not group:
            logger.info(f"🆕 Creating new group entry for ID: {group_id}")
            group = Group(id=group_id, group_name="New Group")
            db.add(group)
            await db.commit()
            await db.refresh(group)
        
        # Calculate statistics
        member_count = (await db.execute(
            select(func.count()).where(Member.group_id == group_id, Member.status == "member")
        )).scalar() or 0
        
        ban_count = (await db.execute(
            select(func.count()).where(Ban.group_id == group_id)
        )).scalar() or 0
        
        today = datetime.utcnow().date()
        msg_count = (await db.execute(
            select(func.count()).where(
                ChatMessage.group_id == group_id, 
                func.date(ChatMessage.created_at) == today
            )
        )).scalar() or 0
        
        # Prepare response
        resp = group.to_pydantic().model_dump()
        resp["stats"] = {
            "members": member_count,
            "bans": ban_count,
            "messages_today": msg_count,
            "last_updated": datetime.utcnow().isoformat()
        }
        
        logger.info(f"📊 Retrieved group data for ID: {group_id}")
        return resp
        
    except SQLAlchemyError as e:
        logger.error(f"❌ Database error getting group {group_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Database error")
    except Exception as e:
        logger.error(f"❌ Unexpected error getting group {group_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")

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
        raise HTTPException(status_code=500, detail=f"Failed to get statistics: {str(e)}")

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
        await seed_dummy_data(db, group_id)
        logger.info(f"🌱 Seeded dummy data for group {group_id}")
        return {"status": "seeded", "group_id": group_id}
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