from aiogram import Router, F
from aiogram.types import Message, ChatMemberUpdated
from aiogram.filters import ChatMemberUpdatedFilter, IS_MEMBER, IS_NOT_MEMBER
from datetime import datetime
import re
import asyncio

from src.services.database import AsyncSessionLocal, add_chat_message, get_group_config
from src.models.group import Member, Group, Ban, Warning, BlacklistedItem
from sqlalchemy import select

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
    member = await msg.chat.get_member(msg.from_user.id)
    if member.status in ("administrator", "creator"):
        return False

    async with AsyncSessionLocal() as session:
        # Fetch Group Config
        stmt = select(Group).where(Group.id == msg.chat.id)
        result = await session.execute(stmt)
        group = result.scalar_one_or_none()
        
        if not group:
            return False
            
        # Check Whitelist
        stmt_member = select(Member).where(Member.user_id == msg.from_user.id, Member.group_id == msg.chat.id)
        res_member = await session.execute(stmt_member)
        db_member = res_member.scalar_one_or_none()
        
        if db_member and db_member.is_whitelisted:
            return False # Bypass checks

        log_channel = group.log_channel_id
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
            # Check individual item blacklist
            stmt_bl = select(BlacklistedItem).where(
                BlacklistedItem.group_id == msg.chat.id,
                BlacklistedItem.file_unique_id == file_id
            )
            blacklisted = (await session.execute(stmt_bl)).scalar_one_or_none()
            if blacklisted:
                violation = "Blacklisted Item"
            
            # Check sticker pack blacklist
            if not violation and pack_name:
                stmt_pack = select(BlacklistedItem).where(
                    BlacklistedItem.group_id == msg.chat.id,
                    BlacklistedItem.pack_name == pack_name,
                    BlacklistedItem.type == "sticker_pack"
                )
                pack_blacklisted = (await session.execute(stmt_pack)).scalar_one_or_none()
                if pack_blacklisted:
                    violation = "Blacklisted Pack"

        # 2. Night Mode
        if not violation and group.night_mode_enabled:
            current_hour = datetime.now().hour
            is_night = False
            if group.night_mode_start < group.night_mode_end:
                is_night = group.night_mode_start <= current_hour < group.night_mode_end
            else:
                is_night = current_hour >= group.night_mode_start or current_hour < group.night_mode_end
                
            if is_night:
                violation = "Night Mode"

        # 3. Media Blocking
        if not violation:
            if msg.sticker and group.block_stickers: violation = "Stickers Locked"
            elif msg.animation and group.block_gifs: violation = "GIFs Locked"
            elif msg.voice and group.block_voice: violation = "Voice Locked"
            
        # 4. Link Blocking
        if not violation and group.block_links and msg.text:
            url_pattern = r"(https?://\S+|www\.\S+)"
            if re.search(url_pattern, msg.text):
                violation = "Links Locked"

        # Execute Action
        if violation:
            try:
                await msg.delete()
                
                # Send Warning (Auto-delete)
                if violation == "Blacklisted Item":
                    warning = await msg.answer(f"? That item is blacklisted!")
                    await asyncio.sleep(3)
                    await warning.delete()
                elif violation == "Links Locked":
                    warning = await msg.answer(f"? {msg.from_user.mention_html()}, links are not allowed!", parse_mode="HTML")
                    await asyncio.sleep(3)
                    await warning.delete()
                
                # Log to Channel
                if log_channel:
                    try:
                        log_text = (
                            f"?? <b>Moderation Action</b>\n"
                            f"‚Ä¢ <b>Group:</b> {msg.chat.title}\n"
                            f"‚Ä¢ <b>User:</b> {msg.from_user.mention_html()} (`{msg.from_user.id}`)\n"
                            f"‚Ä¢ <b>Reason:</b> {violation}\n"
                            f"‚Ä¢ <b>Time:</b> {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')}"
                        )
                        await msg.bot.send_message(log_channel, log_text, parse_mode="HTML")
                    except Exception:
                        pass # Log channel might be inaccessible
                        
                return True
            except Exception:
                pass # Failed to delete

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

    # Run Moderation Checks
    if await check_moderation(msg):
        return

    # --- Auto-Moderation (Bad Words) ---
    BAD_WORDS = ["badword", "scam", "spam"] # In real app, fetch from DB
    if any(word in msg.text.lower() for word in BAD_WORDS):
        try:
            await msg.delete()
            await msg.answer(f"? {msg.from_user.mention_html()}, that language is not allowed here!", parse_mode="HTML")
            
            # Log Warning
            async with AsyncSessionLocal() as session:
                session.add(Warning(
                    group_id=msg.chat.id,
                    user_id=msg.from_user.id,
                    reason="Auto-Mod: Bad Language",
                    admin_id=0 # System
                ))
                await session.commit()
            return # Stop processing
        except Exception:
            pass # Failed to delete (maybe no permissions)

    async with AsyncSessionLocal() as session:
        # Ensure group exists (Lazy Load)
        stmt = select(Group).where(Group.id == msg.chat.id)
        result = await session.execute(stmt)
        if not result.scalar_one_or_none():
            session.add(Group(id=msg.chat.id, group_name=msg.chat.title or "Unknown"))
            await session.commit()
            
        # Add message
        await add_chat_message(
            session, 
            group_id=msg.chat.id,
            user_id=msg.from_user.id,
            user_name=msg.from_user.full_name,
            text=msg.text,
            is_admin=False
        )
        
        # Update/Add Member
        stmt = select(Member).where(Member.user_id == msg.from_user.id, Member.group_id == msg.chat.id)
        result = await session.execute(stmt)
        member = result.scalar_one_or_none()
        
        if not member:
            member = Member(
                group_id=msg.chat.id,
                user_id=msg.from_user.id,
                full_name=msg.from_user.full_name,
                username=msg.from_user.username,
                status="member",
                join_date=datetime.utcnow()
            )
            session.add(member)
        else:
            # Update info if changed
            member.full_name = msg.from_user.full_name
            member.username = msg.from_user.username
            
        await session.commit()

@router.chat_member(ChatMemberUpdatedFilter(IS_NOT_MEMBER >> IS_MEMBER))
async def on_member_join(event: ChatMemberUpdated):
    """Capture new members & Send Smart Welcome"""
    async with AsyncSessionLocal() as session:
        # Add Member
        member = Member(
            group_id=event.chat.id,
            user_id=event.new_chat_member.user.id,
            full_name=event.new_chat_member.user.full_name,
            username=event.new_chat_member.user.username,
            status="member",
            join_date=datetime.utcnow()
        )
        session.add(member)
        
        # Get Welcome Message
        stmt = select(Group).where(Group.id == event.chat.id)
        result = await session.execute(stmt)
        group = result.scalar_one_or_none()
        
        if group and group.welcome_msg:
            # Smart Replacement
            welcome_text = group.welcome_msg.format(
                name=event.new_chat_member.user.full_name,
                username=f"@{event.new_chat_member.user.username}" if event.new_chat_member.user.username else "",
                group=event.chat.title
            )
            try:
                await event.answer(welcome_text)
            except Exception:
                pass # Bot might not have permission to send messages
        
        await session.commit()

@router.chat_member(ChatMemberUpdatedFilter(IS_MEMBER >> IS_NOT_MEMBER))
async def on_member_leave(event: ChatMemberUpdated):
    """Mark members as left"""
    async with AsyncSessionLocal() as session:
        stmt = select(Member).where(Member.user_id == event.old_chat_member.user.id, Member.group_id == event.chat.id)
        result = await session.execute(stmt)
        member = result.scalar_one_or_none()
        
        if member:
            member.status = "left"
            await session.commit()
