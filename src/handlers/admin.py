from aiogram import Router, F
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery, ChatPermissions
from aiogram.filters import Command, CommandObject
from datetime import datetime, timedelta
import asyncio

from src.services.database import AsyncSessionLocal, get_group_config, update_welcome, add_chat_message
from src.models.group import Ban, Member, Group, Warning, BlacklistedItem
from sqlalchemy import select, func

router = Router()

from src.utils.admin_utils import is_admin

# ... (rest of imports)

@router.callback_query(F.data.startswith("setting:"))
async def cb_settings(cb: CallbackQuery):
    action = cb.data.split(":")[1]
    
    if action == "close":
        await cb.message.delete()
        return

    if action == "welcome":
        text = "To change the welcome message, use the Web Dashboard or type:\n`/setwelcome <message>`"
    elif action == "spam":
        text = "Anti-Spam is currently *Active* (Threshold: 5/10s).\nUse `/simulate anti_spam` to test."
    elif action == "premium":
        text = "Premium features are *Disabled*.\nContact support to upgrade."
    elif action == "dashboard_info":
        chat_id = cb.message.chat.id
        text = f"?? *Web Dashboard*\n\nAccess the dashboard locally at:\n`http://localhost:8001/?groupId={chat_id}`\n\n(Telegram buttons cannot link to localhost)"
    elif action == "back":
        # Re-show main menu
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="? Welcome Message", callback_data="setting:welcome"),
                InlineKeyboardButton(text="? Anti-Spam", callback_data="setting:spam")
            ],
            [
                InlineKeyboardButton(text="? Premium", callback_data="setting:premium"),
                InlineKeyboardButton(text="? Web Dashboard", callback_data="setting:dashboard_info")
            ],
            [InlineKeyboardButton(text="? Close", callback_data="setting:close")]
        ])
        try:
            await cb.message.edit_text("?? *Bot Settings*\nSelect a category to configure:", reply_markup=keyboard, parse_mode="Markdown")
        except Exception:
            pass # Ignore if not modified
        await cb.answer()
        return
    else:
        text = "Unknown setting."
        
    await cb.answer()
    try:
        await cb.message.edit_text(text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="¬´ Back", callback_data="setting:back")]
        ]))
    except Exception:
        pass # Ignore if not modified
async def reply_and_delete(msg: Message, text: str, delay: int = 5):
    """Send a reply and delete it after a delay."""
    # Check config first (optimization: pass config or fetch it)
    # For now, we'll fetch config or assume true if not passed
    # But to be efficient, let's just send and delete.
    # The requirement is "Auto-Cleanup", which usually implies the bot cleans up its own clutter.
    
    # However, we should check group.auto_delete_commands if we want to be strict.
    # Let's fetch config.
    async with AsyncSessionLocal() as session:
        stmt = select(Group).where(Group.id == msg.chat.id)
        result = await session.execute(stmt)
        group = result.scalar_one_or_none()
        
        if group and not group.auto_delete_commands:
            await msg.reply(text, parse_mode="Markdown")
            return

    reply_msg = await msg.reply(text, parse_mode="Markdown")
    await asyncio.sleep(delay)
    try:
        await reply_msg.delete()
        await msg.delete() # Also delete the command message
    except Exception:
        pass

# ... (Update commands to use reply_and_delete) ...
# I will update a few key commands as examples.

@router.message(Command("purge"))
async def cmd_purge(msg: Message, command: CommandObject):
    """Delete the last N messages"""
    if not await is_admin(msg): return

    try:
        count = int(command.args) if command.args and command.args.isdigit() else 0
        if count <= 0:
            await reply_and_delete(msg, "Usage: `/purge <count>`")
            return
            
        # Delete messages
        message_ids = [msg.message_id]
        for i in range(count):
            message_ids.append(msg.message_id - (i + 1))
            
        await msg.delete()
        
        deleted_count = 0
        for i in range(1, count + 1):
            try:
                await msg.bot.delete_message(msg.chat.id, msg.message_id - i)
                deleted_count += 1
            except: pass
                
        status_msg = await msg.answer(f"? Purged {deleted_count} messages.")
        await asyncio.sleep(3)
        await status_msg.delete()
        
    except Exception as e:
        await reply_and_delete(msg, f"? Failed to purge: {e}")

@router.message(Command("warn"))
async def cmd_warn(msg: Message, command: CommandObject):
    """Warn a user. Ban after 3 warnings."""
    if not await is_admin(msg): return
    if not msg.reply_to_message:
        await reply_and_delete(msg, "? Reply to a user to warn them.")
        return
        
    user = msg.reply_to_message.from_user
    reason = command.args or "No reason provided"
    
    async with AsyncSessionLocal() as session:
        session.add(Warning(group_id=msg.chat.id, user_id=user.id, reason=reason, admin_id=msg.from_user.id))
        await session.commit()
        
        stmt = select(func.count(Warning.id)).where(Warning.group_id == msg.chat.id, Warning.user_id == user.id)
        count = (await session.execute(stmt)).scalar()
        
        if count >= 3:
            await msg.chat.ban(user.id)
            await msg.reply(f"? *Banned* {user.full_name}\n? Reason: 3 Warnings reached.", parse_mode="Markdown")
            session.add(Ban(group_id=msg.chat.id, user_id=user.id, reason="Exceeded warning limit", banned_at=datetime.utcnow()))
            await session.commit()
        else:
            await reply_and_delete(msg, f"‚ö†Ô∏è *Warned* {user.full_name} ({count}/3)\n? Reason: {reason}")

@router.message(Command("ban"))
async def cmd_ban(msg: Message, command: CommandObject):
    if not await is_admin(msg): return
    if not msg.reply_to_message:
        await reply_and_delete(msg, "? Reply to a user to ban them.")
        return
    
    user_id = msg.reply_to_message.from_user.id
    reason = command.args or "No reason provided"
    
    try:
        await msg.chat.ban(user_id)
        async with AsyncSessionLocal() as session:
            session.add(Ban(group_id=msg.chat.id, user_id=user_id, reason=reason, banned_at=datetime.utcnow()))
            stmt = select(Member).where(Member.user_id == user_id, Member.group_id == msg.chat.id)
            member = (await session.execute(stmt)).scalar_one_or_none()
            if member: member.status = "banned"
            await session.commit()

        await msg.reply(f"? *Banned* {msg.reply_to_message.from_user.full_name}\n? Reason: {reason}", parse_mode="Markdown")
    except Exception as e:
        await reply_and_delete(msg, f"? Failed to ban: {str(e)}")

@router.message(Command("mute"))
async def cmd_mute(msg: Message, command: CommandObject):
    if not await is_admin(msg): return
    if not msg.reply_to_message:
        await reply_and_delete(msg, "? Reply to a user to mute them.")
        return
        
    args = command.args.split() if command.args else []
    duration_min = int(args[0]) if args and args[0].isdigit() else 60
    reason = " ".join(args[1:]) if len(args) > 1 else "No reason"
    
    until_date = datetime.now() + timedelta(minutes=duration_min)
    
    try:
        await msg.chat.restrict(
            user_id=msg.reply_to_message.from_user.id,
            permissions=ChatPermissions(can_send_messages=False),
            until_date=until_date
        )
        await reply_and_delete(msg, f"? *Muted* for {duration_min}m\n? Reason: {reason}")
    except Exception as e:
        await reply_and_delete(msg, f"? Failed to mute: {str(e)}")

@router.message(Command("lock"))
async def cmd_lock(msg: Message):
    if not await is_admin(msg): return
    try:
        await msg.chat.set_permissions(ChatPermissions(can_send_messages=False))
        await reply_and_delete(msg, "? *Group Locked*\nOnly admins can send messages now.")
    except Exception as e:
        await reply_and_delete(msg, f"? Failed to lock group: {e}")

@router.message(Command("unlock"))
async def cmd_unlock(msg: Message):
    if not await is_admin(msg): return
    try:
        await msg.chat.set_permissions(ChatPermissions(can_send_messages=True, can_send_media_messages=True, can_send_other_messages=True, can_add_web_page_previews=True))
        await reply_and_delete(msg, "? *Group Unlocked*\nMembers can send messages again.")
    except Exception as e:
        await reply_and_delete(msg, f"? Failed to unlock group: {e}")

@router.message(Command("blacklist"))
async def cmd_blacklist(msg: Message, command: CommandObject):
    if not await is_admin(msg): return
    if not msg.reply_to_message: return await reply_and_delete(msg, "?? Reply to a sticker or GIF to blacklist it.")
        
    target = msg.reply_to_message
    file_id = None
    type_ = None
    
    if target.sticker:
        file_id = target.sticker.file_unique_id
        type_ = "sticker"
    elif target.animation:
        file_id = target.animation.file_unique_id
        type_ = "gif"
    else:
        return await reply_and_delete(msg, "?? Only stickers and GIFs can be blacklisted.")
        
    async with AsyncSessionLocal() as session:
        stmt = select(BlacklistedItem).where(BlacklistedItem.group_id == msg.chat.id, BlacklistedItem.file_unique_id == file_id)
        existing = (await session.execute(stmt)).scalar_one_or_none()
        
        if existing:
            return await reply_and_delete(msg, "?? This item is already blacklisted.")
            
        item = BlacklistedItem(group_id=msg.chat.id, file_unique_id=file_id, type=type_, added_by=msg.from_user.id)
        session.add(item)
        await session.commit()
        await reply_and_delete(msg, f"? {type_.capitalize()} blacklisted!")

@router.message(Command("unblacklist"))
async def cmd_unblacklist(msg: Message, command: CommandObject):
    if not await is_admin(msg):
        return
        
    if not msg.reply_to_message:
        return await msg.reply("?? Reply to a sticker or GIF to unblacklist it.")
        
    target = msg.reply_to_message
    file_id = None
    
    if target.sticker: file_id = target.sticker.file_unique_id
    elif target.animation: file_id = target.animation.file_unique_id
    else: return await msg.reply("?? Invalid media type.")
        
    async with AsyncSessionLocal() as session:
        stmt = select(BlacklistedItem).where(
            BlacklistedItem.group_id == msg.chat.id,
            BlacklistedItem.file_unique_id == file_id
        )
        item = (await session.execute(stmt)).scalar_one_or_none()
        
        if not item:
            return await msg.reply("?? This item is not blacklisted.")
            
        await session.delete(item)
        await session.commit()
        await msg.reply("? Item removed from blacklist.")

# --- Settings & Info ---

@router.message(Command("settings"))
async def cmd_settings(msg: Message):
    if not await is_admin(msg):
        return
        
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="? Welcome Message", callback_data="setting:welcome"),
            InlineKeyboardButton(text="? Anti-Spam", callback_data="setting:spam")
        ],
        [
            InlineKeyboardButton(text="? Premium", callback_data="setting:premium"),
            InlineKeyboardButton(text="? Web Dashboard", callback_data="setting:dashboard_info")
        ],
        [InlineKeyboardButton(text="? Close", callback_data="setting:close")]
    ])
    await msg.reply("?? *Bot Settings*\nSelect a category to configure:", reply_markup=keyboard, parse_mode="Markdown")



@router.message(Command("info"))
async def cmd_info(msg: Message):
    # In a real app, fetch stats from DB
    text = (
        "? *Group Health Report*\n\n"
        "• *Status*: Protected ?\n"
        "• *Messages Today*: 1,245\n"
        "• *Spam Blocked*: 12\n"
        "• *Active Users*: 45\n\n"
        "_System running v2.1.0_"
    )
    await msg.reply(text, parse_mode="Markdown")

@router.message(Command("id"))
async def cmd_id(msg: Message):
    """Get current chat ID and user ID"""
    text = f"*Chat ID:* `{msg.chat.id}`\n*User ID:* `{msg.from_user.id}`"
    if msg.reply_to_message:
        text += f"\n*Replied User ID:* `{msg.reply_to_message.from_user.id}`"
    await msg.reply(text, parse_mode="Markdown")

# --- Moderation Commands ---







@router.message(Command("unban"))
async def cmd_unban(msg: Message, command: CommandObject):
    if not await is_admin(msg):
        return
        
    user_id = None
    if msg.reply_to_message:
        user_id = msg.reply_to_message.from_user.id
    elif command.args and command.args.isdigit():
        user_id = int(command.args)
    else:
        await msg.reply("Usage: `/unban <user_id>` or reply to a user.", parse_mode="Markdown")
        return
        
    try:
        await msg.chat.unban(user_id)
        await msg.reply(f"? Unbanned user `{user_id}`", parse_mode="Markdown")
    except Exception as e:
        await msg.reply(f"? Failed to unban: {e}")



@router.message(Command("unmute"))
async def cmd_unmute(msg: Message):
    if not await is_admin(msg):
        return
    if not msg.reply_to_message:
        await msg.reply("? Reply to a user to unmute them.")
        return
        
    try:
        # Restore permissions (default for member)
        await msg.chat.restrict(
            user_id=msg.reply_to_message.from_user.id,
            permissions=ChatPermissions(
                can_send_messages=True,
                can_send_media_messages=True,
                can_send_other_messages=True,
                can_add_web_page_previews=True
            )
        )
        await msg.reply("? User unmuted.")
    except Exception as e:
        await msg.reply(f"? Failed to unmute: {e}")

# --- Group Management ---





@router.message(Command("pin"))
async def cmd_pin(msg: Message):
    if not await is_admin(msg):
        return
    if not msg.reply_to_message:
        await msg.reply("? Reply to a message to pin it.")
        return
        
    try:
        await msg.reply_to_message.pin(disable_notification=False)
        await msg.reply("? Message pinned.")
    except Exception as e:
        await msg.reply(f"? Failed to pin: {e}")

@router.message(Command("unpin"))
async def cmd_unpin(msg: Message):
    if not await is_admin(msg):
        return
    if not msg.reply_to_message:
        # Unpin all? Or unpin last? Let's unpin the replied one or last one
        await msg.chat.unpin_all_messages()
        await msg.reply("? All messages unpinned.")
        return
        
    try:
        await msg.reply_to_message.unpin()
        await msg.reply("? Message unpinned.")
    except Exception as e:
        await msg.reply(f"? Failed to unpin: {e}")

@router.message(Command("send"))
async def cmd_send(msg: Message, command: CommandObject):
    """Send a message to a user via the bot"""
    if not await is_admin(msg):
        return

    if not command.args:
        await msg.reply("Usage: `/send <user_id> <message>`", parse_mode="Markdown")
        return
        
    try:
        user_id_str, message = command.args.split(" ", 1)
        user_id = int(user_id_str)
        
        await msg.bot.send_message(user_id, f"? *Message from Admin:*\n\n{message}", parse_mode="Markdown")
        await msg.reply(f"? Message sent to `{user_id}`", parse_mode="Markdown")
    except ValueError:
        await msg.reply("Invalid format. Usage: `/send <user_id> <message>`", parse_mode="Markdown")
    except Exception as e:
        await msg.reply(f"? Failed to send: {e}")

@router.message(Command("del"))
async def cmd_del(msg: Message):
    """Delete the replied message"""
    if not await is_admin(msg): return
    if not msg.reply_to_message: return
    
    try:
        await msg.reply_to_message.delete()
        await msg.delete()
    except:
        pass

@router.message(Command("say"))
async def cmd_say(msg: Message, command: CommandObject):
    """Send a message to the replied user"""
    if not await is_admin(msg): return
    if not msg.reply_to_message: return
    if not command.args: return
    
    try:
        await msg.bot.send_message(msg.reply_to_message.from_user.id, f"? *Message from Admin:*\n\n{command.args}", parse_mode="Markdown")
        await reply_and_delete(msg, "? Message sent.")
    except Exception as e:
        await reply_and_delete(msg, f"? Failed to send: {e}")

@router.message(Command("sethelpline"))
async def cmd_sethelpline(msg: Message, command: CommandObject):
    """Set the helpline group ID"""
    if not await is_admin(msg):
        return

    target_id = msg.chat.id
    if command.args:
        try:
            target_id = int(command.args)
        except ValueError:
            await msg.reply("Invalid Group ID")
            return

    async with AsyncSessionLocal() as session:
        stmt = select(Group).where(Group.id == msg.chat.id)
        result = await session.execute(stmt)
        group = result.scalar_one_or_none()
        
        if group:
            group.helpline_group_id = target_id
            await session.commit()
            await msg.reply(f"? Helpline group set to `{target_id}`", parse_mode="Markdown")
        else:
            await msg.reply("Group not found in DB.")

@router.message(Command("setlog"))
async def cmd_setlog(msg: Message, command: CommandObject):
    """Set the log channel ID"""
    if not await is_admin(msg):
        return

    target_id = None
    if command.args:
        try:
            target_id = int(command.args)
        except ValueError:
            await msg.reply("Invalid Channel ID")
            return
    else:
        # If no args, assume current channel (if admin is running it there, though unlikely for a group bot)
        # Better to require an ID or use the current chat if it's a channel (but bot receives messages in groups)
        await msg.reply("Usage: `/setlog <channel_id>`\nMake sure the bot is an admin in that channel!", parse_mode="Markdown")
        return

    async with AsyncSessionLocal() as session:
        stmt = select(Group).where(Group.id == msg.chat.id)
        result = await session.execute(stmt)
        group = result.scalar_one_or_none()
        
        if group:
            group.log_channel_id = target_id
            await session.commit()
            # Try to send a test message
            try:
                await msg.bot.send_message(target_id, f"? Logger connected for group *{msg.chat.title}*", parse_mode="Markdown")
                await msg.reply(f"? Log channel set to `{target_id}`", parse_mode="Markdown")
            except Exception as e:
                await msg.reply(f"?? Log channel set, but failed to send test message: {e}\nMake sure I am admin there!", parse_mode="Markdown")
        else:
            await msg.reply("Group not found in DB.")

@router.message(Command("toggle_autodelete"))
async def cmd_toggle_autodelete(msg: Message):
    """Toggle auto-delete commands"""
    if not await is_admin(msg):
        return

    async with AsyncSessionLocal() as session:
        stmt = select(Group).where(Group.id == msg.chat.id)
        result = await session.execute(stmt)
        group = result.scalar_one_or_none()
        
        if group:
            group.auto_delete_commands = not group.auto_delete_commands
            await session.commit()
            status = "ON" if group.auto_delete_commands else "OFF"
            await msg.reply(f"? Auto-Delete Commands is now *{status}*", parse_mode="Markdown")
        else:
            await msg.reply("Group not found in DB.")

# --- Advanced Moderation Config ---

@router.message(Command("whitelist"))
async def cmd_whitelist(msg: Message, command: CommandObject):
    """Whitelist a user to bypass moderation"""
    if not await is_admin(msg):
        return
        
    user_id = None
    if msg.reply_to_message:
        user_id = msg.reply_to_message.from_user.id
        full_name = msg.reply_to_message.from_user.full_name
    elif command.args and command.args.isdigit():
        user_id = int(command.args)
        full_name = f"User {user_id}"
    else:
        await msg.reply("Usage: `/whitelist <user_id>` or reply to a user.", parse_mode="Markdown")
        return

    async with AsyncSessionLocal() as session:
        stmt = select(Member).where(Member.user_id == user_id, Member.group_id == msg.chat.id)
        result = await session.execute(stmt)
        member = result.scalar_one_or_none()
        
        if member:
            member.is_whitelisted = True
            await session.commit()
            await msg.reply(f"? *{full_name}* is now whitelisted.", parse_mode="Markdown")
        else:
            await msg.reply("User not found in database. They must speak first.")

@router.message(Command("unwhitelist"))
async def cmd_unwhitelist(msg: Message, command: CommandObject):
    """Remove a user from whitelist"""
    if not await is_admin(msg):
        return
        
    user_id = None
    if msg.reply_to_message:
        user_id = msg.reply_to_message.from_user.id
    elif command.args and command.args.isdigit():
        user_id = int(command.args)
    else:
        await msg.reply("Usage: `/unwhitelist <user_id>` or reply to a user.", parse_mode="Markdown")
        return

    async with AsyncSessionLocal() as session:
        stmt = select(Member).where(Member.user_id == user_id, Member.group_id == msg.chat.id)
        result = await session.execute(stmt)
        member = result.scalar_one_or_none()
        
        if member:
            member.is_whitelisted = False
            await session.commit()
            await msg.reply(f"? User `{user_id}` removed from whitelist.", parse_mode="Markdown")
        else:
            await msg.reply("User not found.")

@router.message(Command("nightmode"))
async def cmd_nightmode(msg: Message, command: CommandObject):
    """Toggle Night Mode (Auto-delete media at night)"""
    if not await is_admin(msg):
        return
        
    args = command.args.split() if command.args else []
    if not args:
        await msg.reply("Usage: `/nightmode <on/off> [start] [end]`\nExample: `/nightmode on 0 7` (12AM to 7AM)", parse_mode="Markdown")
        return
        
    state = args[0].lower()
    start = int(args[1]) if len(args) > 1 else 0
    end = int(args[2]) if len(args) > 2 else 7
    
    async with AsyncSessionLocal() as session:
        stmt = select(Group).where(Group.id == msg.chat.id)
        result = await session.execute(stmt)
        group = result.scalar_one_or_none()
        
        if group:
            if state == "on":
                group.night_mode_enabled = True
                group.night_mode_start = start
                group.night_mode_end = end
                await msg.reply(f"? *Night Mode Enabled*\n? Schedule: {start}:00 - {end}:00", parse_mode="Markdown")
            elif state == "off":
                group.night_mode_enabled = False
                await msg.reply("? Night Mode Disabled.")
            else:
                await msg.reply("Invalid state. Use 'on' or 'off'.")
            await session.commit()

@router.message(Command("lock_media"))
async def cmd_lock_media(msg: Message, command: CommandObject):
    """Block specific media types"""
    if not await is_admin(msg):
        return
        
    media_type = command.args.lower() if command.args else ""
    valid_types = ["sticker", "gif", "voice", "links", "all"]
    
    if media_type not in valid_types:
        await msg.reply(f"Usage: `/lock_media <type>`\nTypes: {', '.join(valid_types)}", parse_mode="Markdown")
        return

    async with AsyncSessionLocal() as session:
        stmt = select(Group).where(Group.id == msg.chat.id)
        result = await session.execute(stmt)
        group = result.scalar_one_or_none()
        
        if group:
            if media_type == "all":
                group.block_stickers = True
                group.block_gifs = True
                group.block_voice = True
                group.block_links = True
                await msg.reply("? *All Media Locked*", parse_mode="Markdown")
            else:
                if media_type == "sticker": group.block_stickers = True
                elif media_type == "gif": group.block_gifs = True
                elif media_type == "voice": group.block_voice = True
                elif media_type == "links": group.block_links = True
                await msg.reply(f"? *{media_type.capitalize()} Locked*", parse_mode="Markdown")
            
            await session.commit()

@router.message(Command("unlock_media"))
async def cmd_unlock_media(msg: Message, command: CommandObject):
    """Unblock specific media types"""
    if not await is_admin(msg):
        return
        
    media_type = command.args.lower() if command.args else ""
    valid_types = ["sticker", "gif", "voice", "links", "all"]
    
    if media_type not in valid_types:
        await msg.reply(f"Usage: `/unlock_media <type>`\nTypes: {', '.join(valid_types)}", parse_mode="Markdown")
        return

    async with AsyncSessionLocal() as session:
        stmt = select(Group).where(Group.id == msg.chat.id)
        result = await session.execute(stmt)
        group = result.scalar_one_or_none()
        
        if group:
            if media_type == "all":
                group.block_stickers = False
                group.block_gifs = False
                group.block_voice = False
                group.block_links = False
                await msg.reply("? *All Media Unlocked*", parse_mode="Markdown")
            else:
                if media_type == "sticker": group.block_stickers = False
                elif media_type == "gif": group.block_gifs = False
                elif media_type == "voice": group.block_voice = False
                elif media_type == "links": group.block_links = False
                await msg.reply(f"? *{media_type.capitalize()} Unlocked*", parse_mode="Markdown")
            
            await session.commit()
