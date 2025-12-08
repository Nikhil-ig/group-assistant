from aiogram import Router, F
from aiogram.types import Message, ChatMemberUpdated
from aiogram.filters import ChatMemberUpdatedFilter, IS_MEMBER, IS_NOT_MEMBER
from datetime import datetime
import re
import asyncio

from src.services.database import (
    add_chat_message, get_group_config, add_warning, 
    add_or_update_member, get_bans
)
from src.models.group import ChatMessageSchema, WarningSchema, MemberSchema

router = Router()

# --- Moderation Logic ---

async def check_moderation(msg: Message) -> bool:
    """
    Checks if the message violates any moderation rules.
    Returns True if message was deleted/handled, False otherwise.
    """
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
        
    violation = None
    
    # 1. Blacklist Check (Specific Items & Packs)
    file_id = None
    pack_name = None
    
    if msg.sticker:
        file_id = msg.sticker.file_unique_id
        pack_name = msg.sticker.set_name
    elif msg.animation:
        file_id = msg.animation.file_unique_id
    
    if file_id:
        blacklist = await get_bans(msg.chat.id)
        for item in blacklist:
            if item.get("file_unique_id") == file_id:
                violation = "Blacklisted Item"
                break
            if pack_name and item.get("pack_name") == pack_name and item.get("type") == "sticker_pack":
                violation = "Blacklisted Pack"
                break

    # 2. Night Mode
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

    # 3. Media Blocking
    if not violation:
        if msg.sticker and group_config.get("block_stickers"): 
            violation = "Stickers Locked"
        elif msg.animation and group_config.get("block_gifs"): 
            violation = "GIFs Locked"
        elif msg.voice and group_config.get("block_voice"): 
            violation = "Voice Locked"
            
    # 4. Link Blocking
    if not violation and group_config.get("block_links") and msg.text:
        url_pattern = r"(https?://\S+|www\.\S+)"
        if re.search(url_pattern, msg.text):
            violation = "Links Locked"

    # Execute Action
    if violation:
        try:
            await msg.delete()
            
            # Send Warning (Auto-delete)
            if violation == "Blacklisted Item":
                warning = await msg.answer("This item is blacklisted!")
                await asyncio.sleep(3)
                await warning.delete()
            elif violation == "Links Locked":
                warning = await msg.answer(f"{msg.from_user.mention_html()}, links are not allowed!", parse_mode="HTML")
                await asyncio.sleep(3)
                await warning.delete()
            
            # Log to Channel
            log_channel = group_config.get("log_channel_id")
            if log_channel:
                try:
                    log_text = (
                        f"Moderation Action\n"
                        f"Group: {msg.chat.title}\n"
                        f"User: {msg.from_user.full_name} ({msg.from_user.id})\n"
                        f"Reason: {violation}\n"
                        f"Time: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')}"
                    )
                    await msg.bot.send_message(log_channel, log_text)
                except Exception:
                    pass
                    
            return True
        except Exception:
            pass

    return False

# --- Handlers ---

@router.message(F.sticker | F.animation | F.voice)
async def on_media(msg: Message):
    """Handle media messages for moderation"""
    if await check_moderation(msg):
        return

@router.message(F.text)
async def on_message(msg: Message):
    """Capture all text messages for the dashboard & Auto-Mod"""
    if not msg.chat.id:
        return
    
    # Check moderation first
    if await check_moderation(msg):
        return
    
    # Log message
    try:
        chat_msg = ChatMessageSchema(
            user_id=msg.from_user.id,
            user_name=msg.from_user.full_name,
            text=msg.text,
            is_admin=False
        )
        await add_chat_message(msg.chat.id, chat_msg)
    except Exception:
        pass
    
    # Update member info
    try:
        member = MemberSchema(
            user_id=msg.from_user.id,
            full_name=msg.from_user.full_name,
            username=msg.from_user.username,
            status="member",
            is_whitelisted=False
        )
        await add_or_update_member(msg.chat.id, member)
    except Exception:
        pass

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
