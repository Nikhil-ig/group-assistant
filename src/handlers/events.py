# src/handlers/events.py

from aiogram import Router, F, Bot
from aiogram.types import Message, ChatMemberUpdated
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import ChatMemberUpdatedFilter, IS_MEMBER, IS_NOT_MEMBER
from datetime import datetime, timezone
import re
import asyncio
import logging

from src.services.database import (
    add_chat_message, get_group_config, add_warning, get_member,
    add_or_update_member, get_bans, log_action, add_log
)
from src.models.group import ChatMessageSchema, WarningSchema, MemberSchema


logger = logging.getLogger("guardian_bot")
router = Router()
# --- Moderation Logic ---

# async def check_moderation(msg: Message) -> bool:
#     """Checks if the message violates any moderation rules."""
#     if not msg.chat.id or msg.chat.type == "private":
#         return False
#     # Skip for Admins
#     try:
#         member = await msg.chat.get_member(msg.from_user.id)
#         if member.status in ("administrator", "creator"):
#             return False  # ✅ Correct: skip auto-moderation for admins
#     except Exception:
#         pass

#     # Fetch Group Config
#     group_config = await get_group_config(msg.chat.id)
    
#     if not group_config:
#         return False
        
#     violation = None
    
#     # 1. Blacklist Check (Specific Items & Packs)
#     file_id = None
#     pack_name = None
    
#     if msg.sticker:
#         file_id = msg.sticker.file_unique_id
#         pack_name = msg.sticker.set_name
#     elif msg.animation:
#         file_id = msg.animation.file_unique_id
    
#     if file_id:
#         blacklist = await get_bans(msg.chat.id)
#         for item in blacklist:
#             if item.get("file_unique_id") == file_id:
#                 violation = "Blacklisted Item"
#                 break
#             if pack_name and item.get("pack_name") == pack_name and item.get("type") == "sticker_pack":
#                 violation = "Blacklisted Pack"
#                 break

#     # 2. Night Mode
#     if not violation and group_config.get("night_mode_enabled"):
#         current_hour = datetime.now().hour
#         start = group_config.get("night_mode_start", 0)
#         end = group_config.get("night_mode_end", 7)
        
#         is_night = False
#         if start < end:
#             is_night = start <= current_hour < end
#         else:
#             is_night = current_hour >= start or current_hour < end
            
#         if is_night:
#             violation = "Night Mode"

#     # 3. Media Blocking
#     if not violation:
#         if msg.sticker and group_config.get("block_stickers"): 
#             violation = "Stickers Locked"
#         elif msg.animation and group_config.get("block_gifs"): 
#             violation = "GIFs Locked"
#         elif msg.voice and group_config.get("block_voice"): 
#             violation = "Voice Locked"
            
#     # 4. Link Blocking
#     if not violation and group_config.get("block_links") and msg.text:
#         url_pattern = r"(https?://\S+|www\.\S+)"
#         if re.search(url_pattern, msg.text):
#             violation = "Links Locked"

#     # Execute Action
#     if violation:
#         try:
#             await msg.delete()
            
#             # Send Warning (Auto-delete)
#             if violation == "Blacklisted Item":
#                 warning = await msg.answer("This item is blacklisted!")
#                 await asyncio.sleep(3)
#                 await warning.delete()
#             elif violation == "Links Locked":
#                 warning = await msg.answer(f"{msg.from_user.mention_html()}, links are not allowed!", parse_mode="HTML")
#                 await asyncio.sleep(3)
#                 await warning.delete()
            
#             # Log to Channel
#             log_channel = group_config.get("log_channel_id")
#             if log_channel:
#                 try:
#                     log_text = (
#                         f"Moderation Action\n"
#                         f"Group: {msg.chat.title}\n"
#                         f"User: {msg.from_user.full_name} ({msg.from_user.id})\n"
#                         f"Reason: {violation}\n"
#                         f"Time: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')}"
#                     )
#                     await msg.bot.send_message(log_channel, log_text)
#                 except Exception:
#                     pass
                    
#             return True
#         except Exception:
#             pass

#     return False# Add this function to handle admin status updates

# In src/handlers/events.py
async def check_moderation(msg: Message) -> bool:
    """Checks if the message violates any moderation rules including user-specific restrictions."""
    if not msg.chat.id or msg.chat.type == "private":
        return False
    
    # Skip for Admins
    try:
        member = await msg.chat.get_member(msg.from_user.id)
        if member.status in ("administrator", "creator"):
            return False
    except Exception:
        pass
    
    # Fetch Group Config
    group_config = await get_group_config(msg.chat.id)
    if not group_config:
        return False
    
    # Get member-specific restrictions
    member_data = await get_member(msg.chat.id, msg.from_user.id)
    user_restricted_features = member_data.get("restricted_features", []) if member_data else []
    
    violation = None
    violation_type = "group"
    
    # 1. Check User-Specific Restrictions
    if msg.text:
        # Check for links in text
        url_pattern = r"(https?://\S+|www\.\S+)"
        if re.search(url_pattern, msg.text) and "links" in user_restricted_features:
            violation = "Links Restricted for User"
            violation_type = "user"
        
        # Check for links in user bio (requires fetching user profile)
        if "bio_links" in user_restricted_features:
            try:
                user = await msg.bot.get_chat(msg.from_user.id)
                if user.bio and re.search(url_pattern, user.bio):
                    violation = "Bio Links Restricted for User"
                    violation_type = "user"
            except Exception:
                pass
    
    # Check media restrictions
    if msg.sticker and "stickers" in user_restricted_features:
        violation = "Stickers Restricted for User"
        violation_type = "user"
    elif msg.animation and "gifs" in user_restricted_features:
        violation = "GIFs Restricted for User"
        violation_type = "user"
    elif msg.voice and "voice" in user_restricted_features:
        violation = "Voice Messages Restricted for User"
        violation_type = "user"
    
    # 2. Group-wide restrictions (only if no user-specific violation found)
    if not violation:
        # Blacklist Check
        file_id = None
        pack_name = None
        if msg.sticker:
            file_id = msg.sticker.file_unique_id
            pack_name = msg.sticker.set_name
        elif msg.animation:
            file_id = msg.animation.file_unique_id
        
        if file_id:
            blacklist = await get_blacklist(msg.chat.id)
            for item in blacklist:
                if item.get("file_unique_id") == file_id:
                    violation = "Blacklisted Item"
                    break
                if pack_name and item.get("pack_name") == pack_name and item.get("type") == "sticker_pack":
                    violation = "Blacklisted Pack"
                    break
        
        # Night Mode
        if not violation and group_config.get("night_mode_enabled"):
            current_hour = datetime.now().hour
            start = group_config.get("night_mode_start", 0)
            end = group_config.get("night_mode_end", 7)
            is_night = False
            if start < end:
                is_night = start <= current_hour < end
            else:
                is_night = current_hour >= start or current_hour < end
            if is_night:
                violation = "Night Mode"
        
        # Media Blocking
        if not violation:
            if msg.sticker and group_config.get("block_stickers"): 
                violation = "Stickers Locked"
            elif msg.animation and group_config.get("block_gifs"): 
                violation = "GIFs Locked"
            elif msg.voice and group_config.get("block_voice"): 
                violation = "Voice Locked"
        
        # Link Blocking
        if not violation and (group_config.get("block_links") or "links" in user_restricted_features) and msg.text:
            url_pattern = r"(https?://\S+|www\.\S+)"
            if re.search(url_pattern, msg.text):
                violation = "Links Locked"
    
    # Execute Action
    if violation:
        try:
            await msg.delete()
            
            # Send appropriate warning message
            warning_text = ""
            if violation_type == "user":
                warning_text = f"{msg.from_user.mention_html()}, {violation.lower()}!"
            elif violation == "Blacklisted Item":
                warning_text = "This item is blacklisted!"
            elif violation == "Links Locked":
                warning_text = f"{msg.from_user.mention_html()}, links are not allowed in this group!"
            else:
                warning_text = f"{msg.from_user.mention_html()}, {violation.lower()} is not allowed at this time!"
            
            warning = await msg.answer(warning_text, parse_mode="HTML")
            await asyncio.sleep(5)
            await warning.delete()
            
            # Log to channel if configured
            log_channel = group_config.get("log_channel_id")
            if log_channel:
                try:
                    log_text = (
                        f"⚠️ Moderation Action\n"
                        f"• Group: {msg.chat.title}\n"
                        f"• User: {msg.from_user.full_name} ({msg.from_user.id})\n"
                        f"• Reason: {violation}\n"
                        f"• Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
                    )
                    await msg.bot.send_message(log_channel, log_text)
                except Exception:
                    pass
                    
            # Add warning to user if it's a repeated offense
            if violation_type == "user":
                warning = WarningSchema(
                    user_id=msg.from_user.id,
                    admin_id=msg.bot.id,
                    reason=f"Automatic warning: {violation}",
                    created_at=datetime.now(timezone.utc)
                )
                await add_warning(msg.chat.id, warning)
                
            return True
        except Exception as e:
            logger.error(f"Error executing moderation action: {e}")
    
    return False


async def update_admin_status(group_id: int, user_id: int, is_admin: bool, bot: Bot = None):
    """Update admin status for a user in a group"""
    try:
        # Get or create the member
        member = await get_member(group_id, user_id)
        full_name = "Unknown User"
        username = "unknown"
        
        # Get current user info if bot instance is provided
        if bot:
            try:
                chat_member = await bot.get_chat_member(group_id, user_id)
                user = chat_member.user
                full_name = user.full_name or user.first_name
                username = user.username or "no_username"
            except Exception as e:
                logger.debug(f"Could not get user details: {e}")
        
        if not member:
            # Create member if doesn't exist
            logger.debug(f"Creating new member record for user {user_id} in group {group_id}")
            member_data = {
                "user_id": user_id,
                "full_name": full_name,
                "username": username,
                "status": "admin" if is_admin else "member",
                "is_whitelisted": is_admin,
                "join_date": datetime.now(timezone.utc),  # FIX: Use timezone-aware datetime
                "last_active": datetime.now(timezone.utc),  # FIX: Use timezone-aware datetime
                "message_count": 1
            }
        else:
            # Update existing member
            member_data = dict(member)
            member_data["status"] = "admin" if is_admin else "member"
            if is_admin:
                member_data["is_whitelisted"] = True
            member_data["full_name"] = full_name
            member_data["username"] = username
            member_data["last_active"] = datetime.now(timezone.utc)  # FIX: Use timezone-aware datetime
            member_data["message_count"] = member_data.get("message_count", 0) + 1
        
        # Convert to MemberSchema and update
        member_obj = MemberSchema(**member_data)
        success = await add_or_update_member(group_id, member_obj)
        
        if success:
            logger.debug(f"Successfully updated admin status for user {user_id} in group {group_id}: {'admin' if is_admin else 'member'}")
        else:
            logger.warning(f"Failed to update admin status for user {user_id} in group {group_id}")
            
        return success
    except Exception as e:
        logger.error(f"Error updating admin status: {e}", exc_info=True)
        return False        


# Add this new function to backfill admin data for existing groups
async def backfill_admin_data(group_id: int, bot: Bot):
    """Backfill admin data for a group by fetching current admins"""
    try:
        logger.info(f"Starting admin backfill for group {group_id}")
        chat = await bot.get_chat(group_id)
        admins = await chat.get_administrators()
        
        success_count = 0
        for admin in admins:
            user = admin.user
            full_name = user.full_name or user.first_name
            username = user.username or "no_username"
            
            member_data = {
                "user_id": user.id,
                "full_name": full_name,
                "username": username,
                "status": "admin",
                "is_whitelisted": True,
                "join_date": datetime.now(timezone.utc),
                "last_active": datetime.now(timezone.utc),
                "message_count": 0
            }
            
            try:
                member_obj = MemberSchema(**member_data)
                if await add_or_update_member(group_id, member_obj):
                    success_count += 1
                    logger.debug(f"Added/updated admin {full_name} (ID: {user.id})")
            except Exception as e:
                logger.error(f"Failed to add/update admin {user.id}: {e}")
        
        logger.info(f"Successfully backfilled {success_count}/{len(admins)} admins for group {group_id}")
        return success_count
    except Exception as e:
        logger.error(f"Error during admin backfill for group {group_id}: {e}", exc_info=True)
        return 0
    
       
# Update the is_admin function to store admin status
async def is_admin(msg: Message) -> bool:
    """Check if the user is an admin in the chat and store their status"""
    if not msg.from_user or not msg.chat:
        return False
    
    try:
        if msg.chat.type == "private":
            return True
            
        # Get chat administrators
        admins = await msg.chat.get_administrators()
        is_admin = any(a.user.id == msg.from_user.id for a in admins)
        
        # Store admin status in database
        if msg.chat.id:
            await update_admin_status(msg.chat.id, msg.from_user.id, is_admin)
            
        return is_admin
    except TelegramAPIError as e:
        if "not enough rights" in str(e).lower() or "bot was kicked" in str(e).lower():
            logger.error(f"❗ Bot is not admin in chat {msg.chat.id} — cannot check admin status")
            return False
        else:
            logger.exception(f"Telegram API error in is_admin: {e}")
            return False
    except Exception as e:
        logger.exception(f"Unexpected error in is_admin: {e}")
        return False



# --- Handlers ---

@router.message(F.sticker | F.animation | F.voice)
async def on_media(msg: Message):
    """Handle media messages for moderation"""
    if await check_moderation(msg):
        return

# @router.message(F.text)
# async def on_message(msg: Message):
#     """Capture all text messages for the dashboard & Auto-Mod"""
#     if not msg.chat.id:
#         return

#     # 🔥 Skip bot commands — let admin router handle them
#     if msg.text and msg.text.startswith("/"):
#         return  # 👈 Let other routers handle commands

#     # Check moderation first
#     if await check_moderation(msg):
#         return

#     # Detect admin status
#     is_admin = False
#     try:
#         member_info = await msg.chat.get_member(msg.from_user.id)
#         if member_info.status in ("administrator", "creator"):
#             is_admin = True
#     except Exception:
#         pass

#     # Log message (including admins)
#     try:
#         chat_msg = ChatMessageSchema(
#             user_id=msg.from_user.id,
#             user_name=msg.from_user.full_name,
#             text=msg.text,
#             is_admin=is_admin,
#             reply_to=msg.reply_to_message.message_id if msg.reply_to_message else None
#         )
#         await add_chat_message(msg.chat.id, chat_msg)
#     except Exception:
#         pass

#     # Update member info (admins and members)
#     try:
#         member = MemberSchema(
#             user_id=msg.from_user.id,
#             full_name=msg.from_user.full_name,
#             username=msg.from_user.username,
#             status="admin" if is_admin else "member",
#             is_whitelisted=False
#         )
#         await add_or_update_member(msg.chat.id, member)
#     except Exception:
#         pass

#     # Log admin actions/messages (including comments)
#     # if is_admin:
#     #     try:
#     #         from src.services.database import add_log
#     #         await add_log({
#     #             "group_id": msg.chat.id,
#     #             "admin_id": msg.from_user.id,
#     #             "action": "admin_message" if not msg.reply_to_message else "admin_comment",
#     #             "reason": msg.text,
#     #             "reply_to": msg.reply_to_message.message_id if msg.reply_to_message else None,
#     #             "timestamp": datetime.utcnow()
#     #         })
#     #     except Exception:
#     #         pass
#     # Log admin actions/messages (including comments)
#     if is_admin:
#         try:
#             from src.models.group import LogSchema
#             log_entry = LogSchema(
#                 admin_id=msg.from_user.id,
#                 user_id=0,  # No target user
#                 action="admin_message" if not msg.reply_to_message else "admin_comment",
#                 reason=msg.text,
#                 timestamp=datetime.utcnow()
#             )
#             await log_action(msg.chat.id, log_entry)
#         except Exception:
#             pass

#     # Respond to admin comments (if reply)
#     if is_admin and msg.reply_to_message:
#         try:
#             await msg.reply(f"✅ Admin comment received: {msg.text}")
#         except Exception:
#             pass

# Replace the admin log attempt with this fixed version
@router.message(F.text)
async def on_message(msg: Message):
    """Capture all text messages for the dashboard & Auto-Mod"""
    if not msg.chat.id:
        return
        
    # Skip bot commands
    # if msg.text and (msg.text.startswith("/") or msg.text.startswith("\\") or msg.text.startswith("!")):
    if msg.text and any(msg.text.startswith(prefix) for prefix in ["/", "\\", "!", "."]):
        return
        
    # Check moderation first
    if await check_moderation(msg):
        return
        
    # Detect admin status
    is_admin = False
    try:
        member_info = await msg.chat.get_member(msg.from_user.id)
        if member_info.status in ("administrator", "creator"):
            is_admin = True
            # Store admin status in database
            await update_admin_status(msg.chat.id, msg.from_user.id, True)
    except Exception as e:
        logger.error(f"Error checking admin status: {e}")
    
    # Log message (including admins)
    try:
        chat_msg = ChatMessageSchema(
            user_id=msg.from_user.id,
            user_name=msg.from_user.full_name,
            text=msg.text,
            is_admin=is_admin,
            reply_to=msg.reply_to_message.message_id if msg.reply_to_message else None
        )
        await add_chat_message(msg.chat.id, chat_msg)
    except Exception as e:
        logger.error(f"Error logging chat message: {e}")
    
    # Update member info (admins and members)
    try:
        member = MemberSchema(
            user_id=msg.from_user.id,
            full_name=msg.from_user.full_name,
            username=msg.from_user.username or "",
            status="admin" if is_admin else "member",
            is_whitelisted=False
        )
        await add_or_update_member(msg.chat.id, member)
    except Exception as e:
        logger.error(f"Error updating member info: {e}")
    
    # Log admin actions/messages (including comments)
    if is_admin:
        try:
            # Use the proper add_log function
            await add_log(msg.chat.id, {
                "admin_id": msg.from_user.id,
                "user_id": msg.reply_to_message.from_user.id if msg.reply_to_message else 0,
                "action": "admin_message" if not msg.reply_to_message else "admin_comment",
                "reason": msg.text,
                "reply_to": msg.reply_to_message.message_id if msg.reply_to_message else None,
                "timestamp": datetime.utcnow()
            })
        except Exception as e:
            logger.error(f"Error logging admin action: {e}")
    
    # Respond to admin comments (if reply)
    if is_admin and msg.reply_to_message:
        try:
            await msg.reply(f"✅ Admin comment received: {msg.text}")
        except Exception as e:
            logger.error(f"Error replying to admin comment: {e}")

@router.chat_member(ChatMemberUpdatedFilter(IS_NOT_MEMBER >> IS_MEMBER))
async def on_member_join(event: ChatMemberUpdated):
    """Capture new members & Send Smart Welcome"""
    try:
        member = MemberSchema(
            user_id=event.new_chat_member.user.id,
            full_name=event.new_chat_member.user.full_name,
            username=event.new_chat_member.user.username,
            status="member"
        )
        await add_or_update_member(event.chat.id, member)
        
        # Get Welcome Message
        group_config = await get_group_config(event.chat.id)
        
        if group_config and group_config.get("welcome_msg"):
            welcome_text = group_config["welcome_msg"].format(
                name=event.new_chat_member.user.full_name,
                username=f"@{event.new_chat_member.user.username}" if event.new_chat_member.user.username else "",
                group=event.chat.title
            )
            try:
                await event.answer(welcome_text)
            except Exception:
                pass
    except Exception:
        pass

@router.chat_member(ChatMemberUpdatedFilter(IS_MEMBER >> IS_NOT_MEMBER))
async def on_member_leave(event: ChatMemberUpdated):
    """Mark members as left"""
    try:
        member = MemberSchema(
            user_id=event.old_chat_member.user.id,
            full_name=event.old_chat_member.user.full_name,
            username=event.old_chat_member.user.username,
            status="left"
        )
        await add_or_update_member(event.chat.id, member)
    except Exception:
        pass
