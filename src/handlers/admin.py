from aiogram import Router, F, Bot
from aiogram.types import (
    Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery,
    ChatPermissions, Update
)
from aiogram.filters import Command, CommandObject
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError, TelegramBadRequest
from datetime import datetime, timedelta, timezone
import html
import re
import asyncio
import logging
import time
import json
from typing import Optional, Union, Dict, List, Tuple, Any
from functools import wraps

from src.services.database import (
    get_group_config, update_group_config, update_welcome,
    get_members, get_bans, get_warnings, add_ban, remove_ban,
    add_warning, remove_warnings, log_action, add_rule, get_rules,
    create_group_if_missing, get_member, add_or_update_member, add_log,
    get_logs, get_chat_history, health_check, get_welcome, get_admin_members
)
from src.models.group import (
    GroupConfig, MemberSchema, BanSchema, WarningSchema, LogSchema, RuleSchema,
    ChatMessageSchema, AntiSpamConfig
)
from src.utils.admin_filter import IsAdminFilter
from src.config.settings import settings
from src.utils.formatting import format_time_difference
from src.handlers.events import update_admin_status, backfill_admin_data

# Initialize router and logger
router = Router()
logger = logging.getLogger(__name__)

# ==================== DECORATORS & UTILITIES ====================

def rate_limit(limit: int = 5, period: int = 60):
    """Rate limiting decorator to prevent command spam"""
    timestamps = {}
    
    def decorator(func):
        @wraps(func)
        async def wrapper(msg: Message, *args, **kwargs):
            user_id = msg.from_user.id
            now = time.time()
            
            # Initialize user timestamps if not exists
            if user_id not in timestamps:
                timestamps[user_id] = []
            
            # Remove timestamps outside the period
            timestamps[user_id] = [ts for ts in timestamps[user_id] if now - ts < period]
            
            # Check if user exceeded the limit
            if len(timestamps[user_id]) >= limit:
                await msg.reply(f"⚠️ Command rate limit exceeded. Please wait {period} seconds before trying again.", parse_mode="Markdown")
                return
            
            # Add current timestamp and call the function
            timestamps[user_id].append(now)
            return await func(msg, *args, **kwargs)
        return wrapper
    return decorator


async def safe_delete_message(bot: Bot, chat_id: int, message_id: int) -> bool:
    """Safely delete a message with error handling"""
    try:
        await bot.delete_message(chat_id, message_id)
        return True
    except (TelegramForbiddenError, TelegramBadRequest) as e:
        logger.debug(f"Could not delete message {message_id} in chat {chat_id}: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error deleting message {message_id}: {e}", exc_info=True)
        return False


async def cleanup_messages(bot: Bot, chat_id: int, message_ids: List[int], delay: int = 3):
    """Clean up multiple messages after a delay"""
    await asyncio.sleep(delay)
    for msg_id in message_ids:
        await safe_delete_message(bot, chat_id, msg_id)


async def get_target_user(msg: Message, command: CommandObject) -> Optional[int]:
    """Get target user ID from reply or command arguments"""
    if msg.reply_to_message:
        return msg.reply_to_message.from_user.id
    
    if command.args and command.args.strip().isdigit():
        return int(command.args.strip())
    
    return None


async def ensure_group_initialized(chat_id: int, chat_title: str) -> bool:
    """Ensure group exists in database, create if missing"""
    try:
        group_config = await get_group_config(chat_id)
        if not group_config:
            await create_group_if_missing(chat_id, chat_title)
        return True
    except Exception as e:
        logger.error(f"Error initializing group {chat_id}: {e}", exc_info=True)
        return False


async def log_admin_action(
    group_id: int, 
    admin_id: int, 
    action: str, 
    target_id: int = 0, 
    reason: str = "No reason provided", 
    details: dict = None
) -> bool:
    """Log an admin action to the database and optionally to a log channel"""
    start_time = time.time()
    success = False
    
    try:
        log_entry = {
            "admin_id": admin_id,
            "user_id": target_id,
            "action": action.upper(),
            "reason": reason,
            "timestamp": datetime.now(timezone.utc)
        }
        
        if details:
            log_entry.update(details)
        
        # Add to database
        success = await add_log(group_id, log_entry)
        
        # Get bot instance and group config in a single batch
        bot = Bot(token=settings.BOT_TOKEN)
        group_config = await get_group_config(group_id)
        
        # Send to log channel if configured
        if success and group_config and group_config.get("log_channel_id"):
            try:
                log_channel_id = group_config["log_channel_id"]
                emoji_map = {
                    "BAN": "🔨", "KICK": "👢", "WARN": "⚠️", "MUTE": "🔇",
                    "UNBAN": "✅", "UNMUTE": "🔊", "PURGE": "🧹", "SCAN": "🔍",
                    "LOCKDOWN": "🔒", "SLOWMODE": "🐢", "ANTISPAM": "🛡️",
                    "SET_WELCOME": "👋", "SET_RULES": "📜", "SET_LOG_CHANNEL": "📲",
                    "REFRESH_ADMINS": "🔄", "SAVE_ADMINS": "💾", "USER_INFO": "👤",
                    "ADD_BLACKLIST": "🚫", "SET_NIGHTMODE": "🌙"
                }
                emoji = emoji_map.get(action.upper(), "📝")
                action_text = f"{emoji} *{action.replace('_', ' ').title()}*"
                log_text = (
                    f"{action_text}\n"
                    f"• *Group:* {html.escape(group_config.get('group_name', 'Unknown Group'))}\n"
                    f"• *Admin:* `{admin_id}`\n"
                    f"• *Target:* `{target_id}`\n"
                    f"• *Reason:* {html.escape(reason)}"
                )
                
                if details and 'duration' in details:
                    log_text += f"\n• *Duration:* {details['duration']} minutes"
                
                await bot.send_message(log_channel_id, log_text, parse_mode="Markdown")
            except (TelegramForbiddenError, TelegramBadRequest) as e:
                logger.warning(f"Could not send log to channel {log_channel_id}: {e}")
            except Exception as e:
                logger.error(f"Error sending log to channel: {e}", exc_info=True)
        
        logger.debug(f"Admin action logged successfully in {time.time() - start_time:.2f}s")
        return success
    
    except Exception as e:
        logger.error(f"Error logging admin action: {e}", exc_info=True)
        return False
    
    finally:
        if 'bot' in locals():
            await bot.session.close()


async def reply_and_cleanup(
    msg: Message, 
    text: str, 
    delete_original: bool = True,
    delete_reply: bool = True,
    delay: int = 5,
    parse_mode: str = "Markdown",
    reply_markup: Optional[InlineKeyboardMarkup] = None
) -> Optional[Message]:
    """Send a reply and optionally clean up messages after delay"""
    try:
        reply_msg = await msg.reply(
            text, 
            parse_mode=parse_mode,
            reply_markup=reply_markup
        )
        
        if delete_original or delete_reply:
            message_ids = []
            if delete_original:
                message_ids.append(msg.message_id)
            if delete_reply:
                message_ids.append(reply_msg.message_id)
            
            asyncio.create_task(cleanup_messages(msg.bot, msg.chat.id, message_ids, delay))
        
        return reply_msg
    except Exception as e:
        logger.error(f"Error in reply_and_cleanup: {e}", exc_info=True)
        return None


async def resolve_user(bot: Bot, chat_id: int, user_id: int) -> Dict[str, Any]:
    """Resolve user details with caching to reduce API calls"""
    try:
        chat_member = await bot.get_chat_member(chat_id, user_id)
        user = chat_member.user
        return {
            "id": user.id,
            "full_name": user.full_name,
            "username": user.username,
            "mention": f"@{user.username}" if user.username else user.full_name,
            "status": chat_member.status,
            "is_admin": chat_member.status in ("administrator", "creator")
        }
    except Exception as e:
        logger.error(f"Error resolving user {user_id}: {e}", exc_info=True)
        return {
            "id": user_id,
            "full_name": "Unknown User",
            "username": None,
            "mention": f"`{user_id}`",
            "status": "unknown",
            "is_admin": False
        }

# ==================== COMMAND HANDLERS ====================

@router.message(Command("help"))
async def cmd_help(msg: Message):
    """Show comprehensive help message"""
    help_text = (
        "🤖 *Guardian Bot Commands*\n\n"
        "*🛡️ Admin Commands:*\n"
        "/settings - Configure group settings\n"
        "/info - Show group information\n"
        "/ban - Ban a user\n"
        "/kick - Kick a user\n"
        "/mute - Mute a user\n"
        "/warn - Warn a user\n"
        "/rules - Show or set group rules\n"
        "/logs - View recent moderation logs\n"
        "/stats - View group statistics\n"
        "/purge - Delete recent messages\n"
        "/lockdown - Restrict chat permissions\n"
        "/id - Show user/chat IDs\n\n"
        "*🔧 Advanced Admin Commands:*\n"
        "/setwelcome - Set welcome message\n"
        "/getwelcome - View current welcome message\n"
        "/setlogchannel - Set log channel for admin actions\n"
        "/setrules - Define group rules\n"
        "/banlist - View banned users\n"
        "/warnlist - View warned users\n"
        "/user - Get user details\n"
        "/health - Check bot health status\n"
        "/refresh_admins - Update admin list\n\n"
        "*ℹ️ General Commands:*\n"
        "/report - Report a message to admins\n"
        "/id - Show your ID and chat ID\n\n"
        "💡 *Tip:* Reply to a user's message to apply actions directly to them."
    )
    await msg.reply(help_text, parse_mode="Markdown")


# @router.message(Command("settings"), IsAdminFilter())
# @rate_limit(limit=3, period=30)
# async def cmd_settings(msg: Message):
#     """Show comprehensive group settings menu"""
#     start_time = time.time()
#     logger.debug(f"🔧 Processing /settings command from {msg.from_user.id} in {msg.chat.id}")
    
#     try:
#         # Ensure group exists in database
#         await ensure_group_initialized(msg.chat.id, msg.chat.title or "Unknown Group")
        
#         # Get group config
#         group_data = await get_group_config(msg.chat.id)
#         if not group_data:
#             await msg.reply("❌ Failed to load group configuration. Please try again.", parse_mode="Markdown")
#             return
        
#         group = GroupConfig(**group_data)
        
#         # Build settings keyboard with current statuses
#         stickers = "🔒" if group.block_stickers else "✅"
#         gifs = "🔒" if group.block_gifs else "✅"
#         voice = "🔒" if group.block_voice else "✅"
#         links = "🔒" if group.block_links else "✅"
#         night = "🌙 ON" if group.night_mode_enabled else "🌑 OFF"
#         automod = "🛡️ ON" if group.anti_spam.enabled else "🛡️ OFF"
        
#         keyboard = InlineKeyboardMarkup(inline_keyboard=[
#             [
#                 InlineKeyboardButton(text=f"{stickers} Stickers", callback_data="toggle:block_stickers"),
#                 InlineKeyboardButton(text=f"{gifs} GIFs", callback_data="toggle:block_gifs")
#             ],
#             [
#                 InlineKeyboardButton(text=f"{voice} Voice", callback_data="toggle:block_voice"),
#                 InlineKeyboardButton(text=f"{links} Links", callback_data="toggle:block_links")
#             ],
#             [
#                 InlineKeyboardButton(text=f"🌙 Night Mode ({night})", callback_data="toggle:night_mode_enabled"),
#                 InlineKeyboardButton(text=f"🛡️ Auto-Mod ({automod})", callback_data="toggle:anti_spam_enabled")
#             ],
#             [
#                 InlineKeyboardButton(text="🧹 Purge Messages", callback_data="cmd:purge"),
#                 InlineKeyboardButton(text="📊 Statistics", callback_data="cmd:stats")
#             ],
#             [
#                 InlineKeyboardButton(text="🐢 Slow Mode", callback_data="cmd:slowmode"),
#                 InlineKeyboardButton(text="🔍 Scan Messages", callback_data="cmd:scan")
#             ],
#             [
#                 InlineKeyboardButton(text="⚙️ Advanced", callback_data="settings:advanced"),
#                 InlineKeyboardButton(text="❌ Close", callback_data="close")
#             ]
#         ])
        
#         response = (
#             f"⚙️ *Group Settings* `{msg.chat.title}`\n\n"
#             f"• *Chat ID:* `{msg.chat.id}`\n"
#             f"• *Members:* {group.member_count or 'N/A'}\n"
#             f"• *Admins:* {len(group.admins) if group.admins else 'N/A'}\n"
#             f"• *Created:* {group.created_at.strftime('%Y-%m-%d') if group.created_at else 'N/A'}\n\n"
#             f"⏰ *Processed in {time.time() - start_time:.2f}s*"
#         )
        
#         await msg.reply(response, reply_markup=keyboard, parse_mode="Markdown")
#         await log_admin_action(msg.chat.id, msg.from_user.id, "VIEW_SETTINGS", reason="Viewed group settings")
    
#     except Exception as e:
#         logger.error(f"Error in settings command: {e}", exc_info=True)
#         await msg.reply("❌ An error occurred while loading settings. Please try again.", parse_mode="Markdown")
@router.message(Command("settings"), IsAdminFilter())
@rate_limit(limit=3, period=30)
async def cmd_settings(msg: Message):
    """Show comprehensive group settings menu"""
    start_time = time.time()
    logger.debug(f"🔧 Processing /settings command from {msg.from_user.id} in {msg.chat.id}")
    try:
        # Ensure group exists in database
        await ensure_group_initialized(msg.chat.id, msg.chat.title or "Unknown Group")
        # Get group config
        group_data = await get_group_config(msg.chat.id)
        if not group_data:
            await msg.reply("❌ Failed to load group configuration. Please try again.", parse_mode="Markdown")
            return
        group = GroupConfig(**group_data)
        
        # FIX: Get admin members from database instead of group config
        admin_members = await get_admin_members(msg.chat.id)
        admin_count = len(admin_members)
        
        # Build settings keyboard with current statuses
        stickers = "🔒" if group.block_stickers else "✅"
        gifs = "🔒" if group.block_gifs else "✅"
        voice = "🔒" if group.block_voice else "✅"
        links = "🔒" if group.block_links else "✅"
        night = "🌙 ON" if group.night_mode_enabled else "🌑 OFF"
        automod = "🛡️ ON" if group.anti_spam.enabled else "🛡️ OFF"
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text=f"{stickers} Stickers", callback_data="toggle:block_stickers"),
                InlineKeyboardButton(text=f"{gifs} GIFs", callback_data="toggle:block_gifs")
            ],
            [
                InlineKeyboardButton(text=f"{voice} Voice", callback_data="toggle:block_voice"),
                InlineKeyboardButton(text=f"{links} Links", callback_data="toggle:block_links")
            ],
            [
                InlineKeyboardButton(text=f"🌙 Night Mode ({night})", callback_data="toggle:night_mode_enabled"),
                InlineKeyboardButton(text=f"🛡️ Auto-Mod ({automod})", callback_data="toggle:anti_spam_enabled")
            ],
            [
                InlineKeyboardButton(text="🧹 Purge Messages", callback_data="cmd:purge"),
                InlineKeyboardButton(text="📊 Statistics", callback_data="cmd:stats")
            ],
            [
                InlineKeyboardButton(text="🐢 Slow Mode", callback_data="cmd:slowmode"),
                InlineKeyboardButton(text="🔍 Scan Messages", callback_data="cmd:scan")
            ],
            [
                InlineKeyboardButton(text="⚙️ Advanced", callback_data="settings:advanced"),
                InlineKeyboardButton(text="❌ Close", callback_data="close")
            ]
        ])
        
        response = (
            f"⚙️ *Group Settings* `{msg.chat.title}`"
            f"• *Chat ID:* `{msg.chat.id}`"
            f"• *Members:* {group.member_count or 'N/A'}"
            f"• *Admins:* {admin_count}"
            f"• *Created:* {group.created_at.strftime('%Y-%m-%d') if group.created_at else 'N/A'}"
            f"⏰ *Processed in {time.time() - start_time:.2f}s*"
        )
        await msg.reply(response, reply_markup=keyboard, parse_mode="Markdown")
        await log_admin_action(msg.chat.id, msg.from_user.id, "VIEW_SETTINGS", reason="Viewed group settings")
    except Exception as e:
        logger.error(f"Error in settings command: {e}", exc_info=True)
        await msg.reply("❌ An error occurred while loading settings. Please try again.", parse_mode="Markdown")



@router.message(Command("info"), IsAdminFilter())
@rate_limit(limit=5, period=60)
async def cmd_info(msg: Message):
    """Show detailed group information"""
    try:
        await ensure_group_initialized(msg.chat.id, msg.chat.title or "Unknown Group")
        group_data = await get_group_config(msg.chat.id)
        if not group_data:
            await msg.reply("❌ Could not retrieve group information.", parse_mode="Markdown")
            return
        group = GroupConfig(**group_data)
        members = await get_members(msg.chat.id)
        active_members = len([m for m in members if m.get("status") == "member"])
        bans = await get_bans(msg.chat.id)
        warnings = await get_warnings(msg.chat.id)
        
        # Calculate growth
        week_ago = datetime.now(timezone.utc) - timedelta(days=7)
        new_members = 0
        
        for m in members:
            join_date = m.get("join_date")
            if join_date:
                # Convert to timezone-aware datetime if needed
                if isinstance(join_date, str):
                    # Parse string date format
                    try:
                        join_date = datetime.fromisoformat(join_date.replace("Z", "+00:00"))
                    except ValueError:
                        try:
                            join_date = datetime.strptime(join_date, "%Y-%m-%d %H:%M:%S")
                            join_date = join_date.replace(tzinfo=timezone.utc)
                        except:
                            continue
                elif isinstance(join_date, datetime) and join_date.tzinfo is None:
                    # Make timezone-naive datetime aware
                    join_date = join_date.replace(tzinfo=timezone.utc)
                    
                if join_date > week_ago:
                    new_members += 1
        
        info = (
            f"📊 *Group Information*\n"
            f"• *Name:* {html.escape(group.group_name)}\n"
            f"• *ID:* `{group.group_id}`\n"
            f"• *Type:* {msg.chat.type.capitalize()}\n"
            f"• *Created:* {group.created_at.strftime('%Y-%m-%d') if group.created_at else 'Unknown'}\n\n"
            f"👥 *Membership*\n"
            f"• *Total Members:* {active_members}\n"
            f"• *Admins:* {len([m for m in members if m.get('status') == 'admin'])}\n"
            f"• *New (7d):* +{new_members}\n"
            f"• *Banned:* {len(bans)}\n"
            f"• *Warned:* {len(warnings)}\n\n"
            f"🛡️ *Security*\n"
            f"• *Auto-Mod:* {'✅ Enabled' if group.anti_spam.enabled else '❌ Disabled'}\n"
            f"• *Log Channel:* {'✅ Configured' if group.log_channel_id else '❌ Not set'}\n"
            f"• *Night Mode:* {'🌙 ON' if group.night_mode_enabled else '🌑 OFF'}"
        )
        await msg.reply(info, parse_mode="Markdown")
        await log_admin_action(msg.chat.id, msg.from_user.id, "VIEW_INFO", reason="Viewed group information")
    except Exception as e:
        logger.error(f"Error in info command: {e}", exc_info=True)
        await msg.reply("❌ Failed to retrieve group information.", parse_mode="Markdown")

# Fix in cmd_ban function - handle permissions correctly
@router.message(Command("ban"), IsAdminFilter())
@rate_limit(limit=10, period=60)
async def cmd_ban(msg: Message, command: CommandObject):
    """Ban a user from the group (with optional time limit)"""
    target_id = await get_target_user(msg, command)
    if not target_id:
        await reply_and_cleanup(
            msg, 
            "⚠️ *Usage:* Reply to a user's message or provide a user ID."
            "Optional: Add duration in hours (e.g., `/ban 24` for 24 hours)",
            parse_mode="Markdown"
        )
        return
    try:
        user = await resolve_user(msg.bot, msg.chat.id, target_id)
        if user["is_admin"]:
            await reply_and_cleanup(msg, f"❌ Cannot ban admin {user['mention']}.", parse_mode="Markdown")
            return
            
        # Parse duration and reason
        duration_hours = None
        reason = "No reason provided"
        
        args = command.args.split() if command.args else []
        if args:
            # Check if first argument is a number (duration)
            if args[0].isdigit():
                duration_hours = int(args[0])
                reason = " ".join(args[1:]) if len(args) > 1 else reason
            else:
                reason = " ".join(args)
                
        # Execute ban
        if duration_hours:
            until_date = datetime.now(timezone.utc) + timedelta(hours=duration_hours)
            await msg.bot.ban_chat_member(msg.chat.id, target_id, until_date=until_date)
            duration_text = f"for {duration_hours} hour(s)"
        else:
            await msg.bot.ban_chat_member(msg.chat.id, target_id)
            duration_text = "permanently"
            
        # Log ban in database
        await add_ban(msg.chat.id, BanSchema(
            user_id=target_id, 
            reason=reason, 
            banned_by=msg.from_user.id,
            banned_at=datetime.now(timezone.utc),
            duration=duration_hours
        ))
        
        # Log admin action
        await log_admin_action(
            msg.chat.id, 
            msg.from_user.id, 
            "BAN", 
            target_id, 
            reason,
            {"user_name": user['full_name'], "duration": duration_hours}
        )
        
        # Send confirmation
        confirmation = (
            f"🔨 *User Banned* {duration_text}"
            f"• *User:* {user['mention']} (`{target_id}`)"
            f"• *Reason:* {html.escape(reason)}"
            f"• *Banned by:* {msg.from_user.mention_html()}"
        )
        await msg.reply(confirmation, parse_mode="HTML")
    except TelegramAPIError as e:
        logger.error(f"Telegram API error in ban command: {e}")
        # More specific error handling
        if "user is an administrator" in str(e).lower():
            await reply_and_cleanup(msg, f"❌ Cannot ban admin {user['mention']}.", parse_mode="Markdown")
        elif "not enough rights" in str(e).lower():
            await reply_and_cleanup(msg, "❌ I don't have sufficient permissions to ban users.", parse_mode="Markdown")
        else:
            await reply_and_cleanup(msg, f"❌ Telegram error: {str(e)}. Make sure I have ban permissions.", parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Error in ban command: {e}", exc_info=True)
        await reply_and_cleanup(msg, "❌ Failed to ban user. Please check permissions and try again.", parse_mode="Markdown")

@router.message(Command("kick"), IsAdminFilter())
@rate_limit(limit=10, period=60)
async def cmd_kick(msg: Message, command: CommandObject):
    """Kick a user from the group"""
    target_id = await get_target_user(msg, command)
    if not target_id:
        await reply_and_cleanup(
            msg, 
            "⚠️ *Usage:* Reply to a user's message or provide a user ID.\n"
            "Optional: Add reason after the command.",
            parse_mode="Markdown"
        )
        return
    
    try:
        user = await resolve_user(msg.bot, msg.chat.id, target_id)
        if user["is_admin"]:
            await reply_and_cleanup(msg, f"❌ Cannot kick admin {user['mention']}.", parse_mode="Markdown")
            return
        
        reason = command.args or "No reason provided"
        
        # Kick user (ban + unban)
        await msg.bot.ban_chat_member(msg.chat.id, target_id)
        await msg.bot.unban_chat_member(msg.chat.id, target_id)
        
        # Log action
        await log_admin_action(
            msg.chat.id, 
            msg.from_user.id, 
            "KICK", 
            target_id, 
            reason,
            {"user_name": user['full_name']}
        )
        
        confirmation = (
            f"👢 *User Kicked*\n"
            f"• *User:* {user['mention']} (`{target_id}`)\n"
            f"• *Reason:* {html.escape(reason)}\n"
            f"• *Kicked by:* {msg.from_user.mention_html()}"
        )
        
        await msg.reply(confirmation, parse_mode="HTML")
    
    except TelegramAPIError as e:
        logger.error(f"Telegram API error in kick command: {e}")
        await msg.reply(f"❌ Telegram error: {str(e)}. Make sure I have kick permissions.", parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Error in kick command: {e}", exc_info=True)
        await msg.reply("❌ Failed to kick user. Please check permissions and try again.", parse_mode="Markdown")


@router.message(Command("mute"), IsAdminFilter())
@rate_limit(limit=10, period=60)
async def cmd_mute(msg: Message, command: CommandObject):
    """Mute a user for a specified duration"""
    target_id = await get_target_user(msg, command)
    if not target_id:
        await reply_and_cleanup(
            msg, 
            "⚠️ *Usage:* Reply to a user's message or provide a user ID.\n"
            "Specify duration in minutes (e.g., `/mute 60` for 1 hour).",
            parse_mode="Markdown"
        )
        return
    
    try:
        user = await resolve_user(msg.bot, msg.chat.id, target_id)
        if user["is_admin"]:
            await reply_and_cleanup(msg, f"❌ Cannot mute admin {user['mention']}.", parse_mode="Markdown")
            return
        
        # Parse duration
        args = command.args.split() if command.args else []
        duration = 60  # Default 60 minutes
        reason = "No reason provided"
        
        if args and args[0].isdigit():
            duration = int(args[0])
            if len(args) > 1:
                reason = " ".join(args[1:])
        elif command.args:
            reason = command.args
        
        if not (1 <= duration <= 1440):
            await reply_and_cleanup(msg, "⚠️ Duration must be between 1-1440 minutes (24 hours).", parse_mode="Markdown")
            return
        
        # Calculate unmute time
        until_date = datetime.now(timezone.utc) + timedelta(minutes=duration)
        
        # Restrict user permissions
        permissions = ChatPermissions(
            can_send_messages=False,
            can_send_media_messages=False,
            can_send_other_messages=False,
            can_add_web_page_previews=False
        )
        
        await msg.bot.restrict_chat_member(
            msg.chat.id,
            target_id,
            permissions=permissions,
            until_date=until_date
        )
        
        # Log action
        await log_admin_action(
            msg.chat.id, 
            msg.from_user.id, 
            "MUTE", 
            target_id, 
            reason,
            {"user_name": user['full_name'], "duration": duration}
        )
        
        confirmation = (
            f"🔇 *User Muted*\n"
            f"• *User:* {user['mention']} (`{target_id}`)\n"
            f"• *Duration:* {duration} minute(s)\n"
            f"• *Until:* {until_date.strftime('%H:%M %Y-%m-%d')}\n"
            f"• *Reason:* {html.escape(reason)}\n"
            f"• *Muted by:* {msg.from_user.mention_html()}"
        )
        
        await msg.reply(confirmation, parse_mode="HTML")
    
    except TelegramAPIError as e:
        logger.error(f"Telegram API error in mute command: {e}")
        await msg.reply(f"❌ Telegram error: {str(e)}. Make sure I have restrict permissions.", parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Error in mute command: {e}", exc_info=True)
        await msg.reply("❌ Failed to mute user. Please check permissions and try again.", parse_mode="Markdown")


@router.message(Command("warn"), IsAdminFilter())
@rate_limit(limit=15, period=60)
async def cmd_warn(msg: Message, command: CommandObject):
    """Warn a user with tracking of warning count"""
    target_id = await get_target_user(msg, command)
    if not target_id:
        await reply_and_cleanup(
            msg, 
            "⚠️ *Usage:* Reply to a user's message or provide a user ID.\n"
            "Add reason after the command.",
            parse_mode="Markdown"
        )
        return
    
    try:
        user = await resolve_user(msg.bot, msg.chat.id, target_id)
        if user["is_admin"]:
            await reply_and_cleanup(msg, f"❌ Cannot warn admin {user['mention']}.", parse_mode="Markdown")
            return
        
        reason = command.args or "No reason provided"
        
        # Add warning to database
        warning = WarningSchema(
            user_id=target_id,
            admin_id=msg.from_user.id,
            reason=reason,
            timestamp=datetime.now(timezone.utc)
        )
        await add_warning(msg.chat.id, warning)
        
        # Get current warning count
        user_warnings = await get_warnings(msg.chat.id, target_id)
        warn_count = len(user_warnings)
        
        # Check for auto-ban threshold
        auto_ban = False
        if warn_count >= 3:
            await msg.bot.ban_chat_member(msg.chat.id, target_id)
            await add_ban(msg.chat.id, BanSchema(
                user_id=target_id, 
                reason=f"Auto-banned after {warn_count} warnings", 
                banned_by=msg.bot.id
            ))
            auto_ban = True
        
        # Log action
        await log_admin_action(
            msg.chat.id, 
            msg.from_user.id, 
            "WARN", 
            target_id, 
            reason,
            {"user_name": user['full_name'], "warning_count": warn_count, "auto_ban": auto_ban}
        )
        
        # Build response
        response = (
            f"⚠️ *User Warned* ({warn_count}/3)\n"
            f"• *User:* {user['mention']} (`{target_id}`)\n"
            f"• *Reason:* {html.escape(reason)}\n"
            f"• *Warned by:* {msg.from_user.mention_html()}"
        )
        
        if auto_ban:
            response += "\n\n🔨 *Auto-banned after 3 warnings*"
        
        await msg.reply(response, parse_mode="HTML")
    
    except TelegramAPIError as e:
        logger.error(f"Telegram API error in warn command: {e}")
        await msg.reply(f"❌ Telegram error: {str(e)}. Make sure I have proper permissions.", parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Error in warn command: {e}", exc_info=True)
        await msg.reply("❌ Failed to warn user. Please try again.", parse_mode="Markdown")


@router.message(Command("unwarn"), IsAdminFilter())
@rate_limit(limit=10, period=60)
async def cmd_unwarn(msg: Message, command: CommandObject):
    """Remove warnings from a user"""
    target_id = await get_target_user(msg, command)
    if not target_id:
        await reply_and_cleanup(
            msg, 
            "⚠️ *Usage:* Reply to a user's message or provide a user ID to remove their warnings.",
            parse_mode="Markdown"
        )
        return
    
    try:
        user = await resolve_user(msg.bot, msg.chat.id, target_id)
        warnings = await get_warnings(msg.chat.id, target_id)
        
        if not warnings:
            await reply_and_cleanup(msg, f"✅ {user['mention']} has no warnings.", parse_mode="Markdown")
            return
        
        prev_count = len(warnings)
        await remove_warnings(msg.chat.id, target_id)
        
        # Log action
        await log_admin_action(
            msg.chat.id, 
            msg.from_user.id, 
            "UNWARN", 
            target_id, 
            f"Removed {prev_count} warnings",
            {"user_name": user['full_name'], "previous_count": prev_count}
        )
        
        confirmation = (
            f"↩️ *Warnings Removed*\n"
            f"• *User:* {user['mention']} (`{target_id}`)\n"
            f"• *Removed:* {prev_count} warning(s)\n"
            f"• *Action by:* {msg.from_user.mention_html()}"
        )
        
        await msg.reply(confirmation, parse_mode="HTML")
    
    except Exception as e:
        logger.error(f"Error in unwarn command: {e}", exc_info=True)
        await msg.reply("❌ Failed to remove warnings. Please try again.", parse_mode="Markdown")


@router.message(Command("unban"), IsAdminFilter())
@rate_limit(limit=10, period=60)
async def cmd_unban(msg: Message, command: CommandObject):
    """Unban a user from the group"""
    target_id = await get_target_user(msg, command)
    if not target_id:
        await reply_and_cleanup(
            msg, 
            "⚠️ *Usage:* Reply to a user's message or provide a user ID to unban them.",
            parse_mode="Markdown"
        )
        return
    
    try:
        user = await resolve_user(msg.bot, msg.chat.id, target_id)
        
        # Unban user
        await msg.bot.unban_chat_member(msg.chat.id, target_id)
        
        # Remove from ban list
        await remove_ban(msg.chat.id, target_id)
        
        # Log action
        await log_admin_action(
            msg.chat.id, 
            msg.from_user.id, 
            "UNBAN", 
            target_id, 
            "Manual unban",
            {"user_name": user['full_name']}
        )
        
        confirmation = (
            f"✅ *User Unbanned*\n"
            f"• *User:* {user['mention']} (`{target_id}`)\n"
            f"• *Unbanned by:* {msg.from_user.mention_html()}"
        )
        
        await msg.reply(confirmation, parse_mode="HTML")
    
    except TelegramAPIError as e:
        logger.error(f"Telegram API error in unban command: {e}")
        await msg.reply(f"❌ Telegram error: {str(e)}. The user might not be banned.", parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Error in unban command: {e}", exc_info=True)
        await msg.reply("❌ Failed to unban user. Please try again.", parse_mode="Markdown")


@router.message(Command("unmute"), IsAdminFilter())
@rate_limit(limit=10, period=60)
async def cmd_unmute(msg: Message, command: CommandObject):
    """Unmute a user and restore full permissions"""
    target_id = await get_target_user(msg, command)
    if not target_id:
        await reply_and_cleanup(
            msg, 
            "⚠️ *Usage:* Reply to a user's message or provide a user ID to unmute them.",
            parse_mode="Markdown"
        )
        return
    
    try:
        user = await resolve_user(msg.bot, msg.chat.id, target_id)
        
        # Restore full permissions
        permissions = ChatPermissions(
            can_send_messages=True,
            can_send_media_messages=True,
            can_send_other_messages=True,
            can_add_web_page_previews=True,
            can_send_polls=True,
            can_invite_users=True,
            can_change_info=True,
            can_pin_messages=True
        )
        
        await msg.bot.restrict_chat_member(msg.chat.id, target_id, permissions=permissions)
        
        # Log action
        await log_admin_action(
            msg.chat.id, 
            msg.from_user.id, 
            "UNMUTE", 
            target_id, 
            "Manual unmute",
            {"user_name": user['full_name']}
        )
        
        confirmation = (
            f"🔊 *User Unmuted*\n"
            f"• *User:* {user['mention']} (`{target_id}`)\n"
            f"• *Unmuted by:* {msg.from_user.mention_html()}"
        )
        
        await msg.reply(confirmation, parse_mode="HTML")
    
    except TelegramAPIError as e:
        logger.error(f"Telegram API error in unmute command: {e}")
        await msg.reply(f"❌ Telegram error: {str(e)}. The user might not be muted.", parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Error in unmute command: {e}", exc_info=True)
        await msg.reply("❌ Failed to unmute user. Please try again.", parse_mode="Markdown")


@router.message(Command("purge"), IsAdminFilter())
@rate_limit(limit=5, period=60)
async def cmd_purge(msg: Message, command: CommandObject):
    """Delete multiple messages (up to 100)"""
    try:
        count = int(command.args) if command.args and command.args.isdigit() else 10
        if not (1 <= count <= 100):
            await reply_and_cleanup(msg, "⚠️ Please specify a number between 1-100 messages to purge.", parse_mode="Markdown")
            return
        
        # Get message IDs to delete (including the command message)
        message_ids = [msg.message_id]
        current_id = msg.message_id - 1
        
        # Collect message IDs to delete
        while len(message_ids) <= count and current_id > 0:
            try:
                # Check if message exists without fetching full content
                await msg.bot.get_messages(msg.chat.id, [current_id])
                message_ids.append(current_id)
            except:
                pass
            current_id -= 1
            await asyncio.sleep(0.05)  # Rate limiting
        
        # Delete messages in batches of 100 (Telegram API limit)
        deleted_count = 0
        for i in range(0, len(message_ids), 100):
            batch = message_ids[i:i+100]
            try:
                await msg.bot.delete_messages(msg.chat.id, batch)
                deleted_count += len(batch)
                await asyncio.sleep(0.5)  # Avoid flooding
            except Exception as e:
                logger.error(f"Error deleting message batch: {e}")
        
        # Send confirmation and auto-delete
        confirmation = await msg.reply(
            f"✅ *Purged {deleted_count-1} messages* (excluding this confirmation)",
            parse_mode="Markdown"
        )
        
        # Log action
        await log_admin_action(
            msg.chat.id, 
            msg.from_user.id, 
            "PURGE", 
            0, 
            f"Purged {deleted_count-1} messages",
            {"message_count": deleted_count-1}
        )
        
        # Auto-delete confirmation after 5 seconds
        asyncio.create_task(cleanup_messages(msg.bot, msg.chat.id, [confirmation.message_id], 5))
    
    except ValueError:
        await reply_and_cleanup(msg, "⚠️ Please provide a valid number of messages to purge.", parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Error in purge command: {e}", exc_info=True)
        await reply_and_cleanup(msg, "❌ Failed to purge messages. Please check permissions.", parse_mode="Markdown")


async def perform_purge(chat_id: int, bot: Bot, count: int) -> int:
    """Purge recent messages in a chat"""
    try:
        # Get recent message IDs
        history = await get_chat_history(chat_id, limit=count+1)  # +1 for the command message
        if not history:
            return 0
            
        message_ids = [entry["message_id"] for entry in history[-count:]]
        deleted_count = 0
        
        # Delete messages in batches of 100 (Telegram API limit)
        for i in range(0, len(message_ids), 100):
            batch = message_ids[i:i+100]
            try:
                await bot.delete_messages(chat_id, batch)
                deleted_count += len(batch)
                await asyncio.sleep(0.1)  # Rate limiting
            except Exception as e:
                logger.error(f"Error deleting message batch: {e}")
                
        return deleted_count
    except Exception as e:
        logger.error(f"Error in purge operation: {e}", exc_info=True)
        return 0


@router.message(Command("scan"), IsAdminFilter())
@rate_limit(limit=3, period=120)
async def cmd_scan(msg: Message, command: CommandObject):
    """Scan recent messages for potential violations"""
    try:
        count = int(command.args) if command.args and command.args.isdigit() else 50
        if not (1 <= count <= 200):
            await reply_and_cleanup(msg, "⚠️ Please specify a number between 1-200 messages to scan.", parse_mode="Markdown")
            return
        
        processing_msg = await msg.reply("🔍 *Scanning messages...*", parse_mode="Markdown")
        
        # Get recent messages from database
        history = await get_chat_history(msg.chat.id, limit=count)
        
        if not history:
            await msg.bot.edit_message_text(
                "✅ *Scan complete: No messages found to scan.*", 
                chat_id=msg.chat.id, 
                message_id=processing_msg.message_id,
                parse_mode="Markdown"
            )
            return
        
        # Analyze messages for potential violations
        violations = []
        link_pattern = re.compile(r"https?://\S+|www\.\S+")
        spam_pattern = re.compile(r"(.+?)\1{3,}")  # Repeated characters
        
        for entry in history:
            text = entry.get("text", "")
            user_id = entry.get("user_id")
            message_id = entry.get("message_id")
            
            # Check for links if they're not allowed
            if link_pattern.search(text):
                violations.append({
                    "type": "LINK",
                    "user_id": user_id,
                    "message_id": message_id,
                    "text": text[:50] + "..." if len(text) > 50 else text
                })
            
            # Check for potential spam
            if spam_pattern.search(text):
                violations.append({
                    "type": "SPAM",
                    "user_id": user_id,
                    "message_id": message_id,
                    "text": text[:50] + "..." if len(text) > 50 else text
                })
        
        # Prepare report
        if violations:
            report = f"⚠️ *Scan Complete: {len(violations)} potential violations found*\n\n"
            for i, violation in enumerate(violations[:10], 1):  # Show first 10
                user = await resolve_user(msg.bot, msg.chat.id, violation["user_id"])
                report += (
                    f"{i}. *{violation['type']}* by {user['mention']}\n"
                    f"   `{violation['text']}`\n"
                )
            
            if len(violations) > 10:
                report += f"\n... and {len(violations) - 10} more violations."
        else:
            report = "✅ *Scan complete: No violations found.*"
        
        await msg.bot.edit_message_text(
            report,
            chat_id=msg.chat.id,
            message_id=processing_msg.message_id,
            parse_mode="Markdown"
        )
        
        # Log action
        await log_admin_action(
            msg.chat.id, 
            msg.from_user.id, 
            "SCAN", 
            0, 
            f"Scanned {count} messages, found {len(violations)} potential violations",
            {"message_count": count, "violations_found": len(violations)}
        )
    
    except Exception as e:
        logger.error(f"Error in scan command: {e}", exc_info=True)
        await reply_and_cleanup(msg, f"❌ Error scanning messages: {str(e)}", parse_mode="Markdown")


@router.message(Command("stats"), IsAdminFilter())
@rate_limit(limit=5, period=120)
async def cmd_stats(msg: Message):
    """Show comprehensive group statistics"""
    try:
        start_time = time.time()
        
        # Get all required data concurrently
        tasks = [
            get_members(msg.chat.id),
            get_bans(msg.chat.id),
            get_warnings(msg.chat.id),
            get_chat_history(msg.chat.id, limit=1000),
            get_group_config(msg.chat.id)
        ]
        
        members, bans, warnings, history, group_data = await asyncio.gather(*tasks)
        
        if not group_data:
            await ensure_group_initialized(msg.chat.id, msg.chat.title or "Unknown Group")
            group_data = await get_group_config(msg.chat.id)
        
        if not all([members, history]):
            await reply_and_cleanup(msg, "❌ Failed to retrieve statistics. Please try again later.", parse_mode="Markdown")
            return
        
        # Process statistics
        active_members = len([m for m in members if m.get("status") == "member"])
        admins = len([m for m in members if m.get("status") == "admin"])
        
        # Message statistics
        today = datetime.now(timezone.utc).date()
        today_msgs = 0
        total_chars = 0
        
        for msg_entry in history:
            msg_time = datetime.fromisoformat(msg_entry["created_at"].replace("Z", "+00:00"))
            if msg_time.date() == today:
                today_msgs += 1
            
            text = msg_entry.get("text", "")
            if text:
                total_chars += len(text)
        
        # Calculate average message length
        avg_msg_len = total_chars // len(history) if history else 0
        
        # Calculate growth statistics
        week_ago = datetime.now(timezone.utc) - timedelta(days=7)
        new_members = len([m for m in members if m.get("join_date") and datetime.fromisoformat(str(m["join_date"])) > week_ago])
        
        # Top active users (last 100 messages)
        user_activity = {}
        for msg_entry in history[-100:]:
            user_id = msg_entry.get("user_id")
            if user_id:
                user_activity[user_id] = user_activity.get(user_id, 0) + 1
        
        top_users = sorted(user_activity.items(), key=lambda x: x[1], reverse=True)[:5]
        top_users_text = ""
        for i, (user_id, count) in enumerate(top_users, 1):
            user = await resolve_user(msg.bot, msg.chat.id, user_id)
            top_users_text += f"{i}. {user['mention']}: {count} messages\n"
        
        # Prepare response
        stats = (
            f"📈 *Group Statistics*\n\n"
            f"👥 *Membership*\n"
            f"• *Total Members:* {active_members}\n"
            f"• *Admins:* {admins}\n"
            f"• *New (7d):* +{new_members}\n"
            f"• *Banned:* {len(bans)}\n"
            f"• *Warned:* {len(warnings)}\n\n"
            
            f"💬 *Activity*\n"
            f"• *Messages Today:* {today_msgs}\n"
            f"• *Total Messages:* {len(history)}\n"
            f"• *Avg. Message Length:* {avg_msg_len} chars\n"
            f"• *Database Size:* {len(str(history)) // 1024} KB\n\n"
            
            f"🏆 *Top Active Users (Last 100 msgs)*\n"
            f"{top_users_text or 'No activity data available'}\n"
            
            f"⏱️ *Processed in {time.time() - start_time:.2f} seconds*"
        )
        
        await msg.reply(stats, parse_mode="Markdown")
        await log_admin_action(msg.chat.id, msg.from_user.id, "VIEW_STATS", reason="Viewed group statistics")
    
    except Exception as e:
        logger.error(f"Error in stats command: {e}", exc_info=True)
        await reply_and_cleanup(msg, "❌ Failed to retrieve statistics. Please try again later.", parse_mode="Markdown")


@router.message(Command("lockdown"), IsAdminFilter())
@rate_limit(limit=3, period=120)
async def cmd_lockdown(msg: Message, command: CommandObject):
    """Enable or disable lockdown mode with different restrictions"""
    mode = command.args.lower() if command.args else "full"
    valid_modes = ["full", "media", "text", "off"]
    
    if mode not in valid_modes:
        await reply_and_cleanup(
            msg,
            f"⚠️ *Invalid lockdown mode.*\n"
            f"Valid modes: `full`, `media`, `text`, `off`\n"
            f"Example: `/lockdown full`",
            parse_mode="Markdown"
        )
        return
    
    try:
        if mode == "off":
            # Restore normal permissions
            permissions = ChatPermissions(
                can_send_messages=True,
                can_send_media_messages=True,
                can_send_other_messages=True,
                can_add_web_page_previews=True,
                can_send_polls=True,
                can_invite_users=True
            )
            status_text = "🔓 *Lockdown disabled.* All permissions restored."
            action = "LOCKDOWN_DISABLED"
        elif mode == "full":
            # Block all messages
            permissions = ChatPermissions(can_send_messages=False)
            status_text = "🔒 *Full lockdown enabled.* No messages allowed."
            action = "LOCKDOWN_FULL"
        elif mode == "media":
            # Block media only
            permissions = ChatPermissions(
                can_send_messages=True,
                can_send_media_messages=False,
                can_send_other_messages=False,
                can_add_web_page_previews=False
            )
            status_text = "🔒 *Media lockdown enabled.* Only text messages allowed."
            action = "LOCKDOWN_MEDIA"
        elif mode == "text":
            # Block text only
            permissions = ChatPermissions(
                can_send_messages=False,
                can_send_media_messages=True,
                can_send_other_messages=True,
                can_add_web_page_previews=True
            )
            status_text = "🔒 *Text lockdown enabled.* Only media allowed."
            action = "LOCKDOWN_TEXT"
        
        # Apply permissions
        await msg.bot.set_chat_permissions(msg.chat.id, permissions)
        
        # Log action
        await log_admin_action(
            msg.chat.id, 
            msg.from_user.id, 
            action, 
            0, 
            f"Lockdown mode: {mode}",
            {"mode": mode}
        )
        
        await msg.reply(status_text, parse_mode="Markdown")
    
    except TelegramAPIError as e:
        logger.error(f"Telegram API error in lockdown command: {e}")
        await reply_and_cleanup(msg, f"❌ Telegram error: {str(e)}. Make sure I have proper permissions.", parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Error in lockdown command: {e}", exc_info=True)
        await reply_and_cleanup(msg, "❌ Failed to set lockdown mode. Please try again.", parse_mode="Markdown")


@router.message(Command("id"))
async def cmd_id(msg: Message):
    """Show various IDs for debugging and configuration"""
    text = f"🆔 *Your ID:* `{msg.from_user.id}`\n"
    text += f"👥 *Chat ID:* `{msg.chat.id}`\n"
    
    if msg.reply_to_message:
        text += f"👤 *Replied User ID:* `{msg.reply_to_message.from_user.id}`\n"
        text += f"📨 *Message ID:* `{msg.reply_to_message.message_id}`\n"
    
    if msg.chat.type in ["group", "supergroup"]:
        text += f"🤖 *Bot ID:* `{msg.bot.id}`\n"
    
    await msg.reply(text, parse_mode="Markdown")


@router.message(Command("report"))
async def cmd_report(msg: Message):
    """Report a message to admins"""
    if not msg.reply_to_message:
        await reply_and_cleanup(msg, "⚠️ Reply to a message to report it to admins.", parse_mode="Markdown")
        return
    
    try:
        # Get group config to check for log channel
        group_config = await get_group_config(msg.chat.id)
        log_channel_id = group_config.get("log_channel_id") if group_config else None
        
        target = msg.reply_to_message.from_user
        reported_msg = msg.reply_to_message.text or "[Media message]"
        
        report_text = (
            f"🚨 *User Report*\n"
            f"• *Reported by:* {msg.from_user.mention_html()} (`{msg.from_user.id}`)\n"
            f"• *Reported user:* {target.mention_html()} (`{target.id}`)\n"
            f"• *Message:* `{reported_msg[:100] + '...' if len(reported_msg) > 100 else reported_msg}`\n"
            f"• *Chat:* {html.escape(msg.chat.title)} (`{msg.chat.id}`)"
        )
        
        # Send to log channel if available
        if log_channel_id:
            try:
                await msg.bot.send_message(log_channel_id, report_text, parse_mode="HTML")
                await msg.reply("✅ Report sent to admins successfully.", parse_mode="Markdown")
                return
            except Exception as e:
                logger.warning(f"Could not send report to log channel: {e}")
        
        # Fallback: notify group admins
        admins = await msg.bot.get_chat_administrators(msg.chat.id)
        admin_mentions = " ".join([
            admin.user.mention_html() for admin in admins 
            if not admin.user.is_bot and admin.user.id != msg.from_user.id
        ])
        
        if admin_mentions:
            await msg.reply(
                f"{admin_mentions}\n\n{report_text}",
                parse_mode="HTML"
            )
        else:
            await msg.reply("✅ Report submitted. No active admins found to notify.", parse_mode="Markdown")
    
    except Exception as e:
        logger.error(f"Error in report command: {e}", exc_info=True)
        await reply_and_cleanup(msg, "❌ Failed to submit report. Please try again.", parse_mode="Markdown")


@router.message(Command("pin"), IsAdminFilter())
@rate_limit(limit=5, period=60)
async def cmd_pin(msg: Message):
    """Pin a replied message"""
    if not msg.reply_to_message:
        await reply_and_cleanup(msg, "📌 Please reply to a message to pin it.", parse_mode="Markdown")
        return
    
    try:
        await msg.bot.pin_chat_message(
            msg.chat.id, 
            msg.reply_to_message.message_id,
            disable_notification=True
        )
        
        await log_admin_action(
            msg.chat.id, 
            msg.from_user.id, 
            "PIN_MESSAGE", 
            0, 
            "Pinned a message",
            {"message_id": msg.reply_to_message.message_id}
        )
        
        confirmation = await msg.reply("📌 *Message pinned successfully!*", parse_mode="Markdown")
        asyncio.create_task(cleanup_messages(msg.bot, msg.chat.id, [confirmation.message_id], 5))
    
    except TelegramAPIError as e:
        logger.error(f"Telegram API error in pin command: {e}")
        await reply_and_cleanup(msg, f"❌ Telegram error: {str(e)}. Make sure I have pin permissions.", parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Error in pin command: {e}", exc_info=True)
        await reply_and_cleanup(msg, "❌ Failed to pin message. Please try again.", parse_mode="Markdown")


@router.message(Command("slowmode"), IsAdminFilter())
@rate_limit(limit=5, period=60)
async def cmd_slowmode(msg: Message, command: CommandObject):
    """Set slow mode delay in seconds"""
    try:
        if not command.args or not command.args.isdigit():
            # Show current slow mode setting
            chat = await msg.bot.get_chat(msg.chat.id)
            current_delay = chat.slow_mode_delay or 0
            
            help_text = (
                f"🐢 *Current Slow Mode:* {current_delay} seconds\n\n"
                f"ℹ️ *Usage:* `/slowmode <seconds>`\n"
                f"Valid range: 0-21600 seconds (6 hours)\n"
                f"Example: `/slowmode 30`"
            )
            await msg.reply(help_text, parse_mode="Markdown")
            return
        
        seconds = int(command.args)
        if not (0 <= seconds <= 21600):
            await reply_and_cleanup(
                msg, 
                "⚠️ Slow mode must be between 0-21600 seconds (6 hours).",
                parse_mode="Markdown"
            )
            return
        
        await msg.bot.set_slow_mode(msg.chat.id, seconds)
        status = f"{seconds} seconds" if seconds > 0 else "disabled"
        
        await log_admin_action(
            msg.chat.id, 
            msg.from_user.id, 
            "SLOWMODE", 
            0, 
            f"Set to {seconds} seconds",
            {"duration": seconds}
        )
        
        await msg.reply(f"🐢 *Slow mode {status}.*", parse_mode="Markdown")
    
    except TelegramAPIError as e:
        logger.error(f"Telegram API error in slowmode command: {e}")
        await reply_and_cleanup(msg, f"❌ Telegram error: {str(e)}. Make sure I have proper permissions.", parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Error in slowmode command: {e}", exc_info=True)
        await reply_and_cleanup(msg, "❌ Failed to set slow mode. Please try again.", parse_mode="Markdown")


@router.message(Command("antispam"), IsAdminFilter())
@rate_limit(limit=5, period=60)
async def cmd_antispam(msg: Message, command: CommandObject):
    """Toggle anti-spam protection"""
    try:
        await ensure_group_initialized(msg.chat.id, msg.chat.title or "Unknown Group")
        group_data = await get_group_config(msg.chat.id)
        
        if not group_data:
            await reply_and_cleanup(msg, "❌ Failed to load group configuration.", parse_mode="Markdown")
            return
        
        group = GroupConfig(**group_data)
        new_state = not group.anti_spam.enabled
        
        # Update config
        group.anti_spam.enabled = new_state
        await update_group_config(msg.chat.id, group)
        
        status = "enabled" if new_state else "disabled"
        emoji = "✅" if new_state else "❌"
        
        await log_admin_action(
            msg.chat.id, 
            msg.from_user.id, 
            "ANTISPAM_TOGGLE", 
            0, 
            f"Anti-spam {status}",
            {"enabled": new_state}
        )
        
        await msg.reply(f"{emoji} *Anti-spam protection {status}.*", parse_mode="Markdown")
    
    except Exception as e:
        logger.error(f"Error in antispam command: {e}", exc_info=True)
        await reply_and_cleanup(msg, "❌ Failed to toggle anti-spam protection. Please try again.", parse_mode="Markdown")


@router.message(Command("restrict"), IsAdminFilter())
@rate_limit(limit=10, period=60)
async def cmd_restrict(msg: Message, command: CommandObject):
    """Restrict specific features for a user"""
    if not command.args:
        await reply_and_cleanup(
            msg,
            "⚠️ *Usage:* `/restrict <user_id> <feature1,feature2,...>`"
            "Available features: `links`, `stickers`, `gifs`, `voice`, `bio_links`"
            "Example: `/restrict 123456789 links,stickers`",
            parse_mode="Markdown"
        )
        return
    
    try:
        args = command.args.split()
        if len(args) < 2:
            await reply_and_cleanup(msg, "⚠️ Please specify user ID and at least one feature to restrict.", parse_mode="Markdown")
            return
            
        target_id = int(args[0])
        features = [f.strip().lower() for f in args[1].split(",")]
        valid_features = ["links", "stickers", "gifs", "voice", "bio_links"]
        invalid_features = [f for f in features if f not in valid_features]
        
        if invalid_features:
            await reply_and_cleanup(
                msg,
                f"❌ Invalid feature(s): {', '.join(invalid_features)}"
                f"Valid features: {', '.join(valid_features)}",
                parse_mode="Markdown"
            )
            return
        
        # Resolve user details
        user = await resolve_user(msg.bot, msg.chat.id, target_id)
        if user["is_admin"]:
            await reply_and_cleanup(msg, f"❌ Cannot restrict admin {user['mention']}.", parse_mode="Markdown")
            return
            
        # Update member restrictions
        member = await get_member(msg.chat.id, target_id)
        if not member:
            # Create member if doesn't exist
            member = {
                "user_id": target_id,
                "full_name": user["full_name"],
                "username": user["username"],
                "status": "member",
                "restricted_features": features,
                "restriction_reason": "Admin restriction",
                "restriction_set_by": msg.from_user.id,
                "restriction_set_at": datetime.now(timezone.utc)
            }
        else:
            # Update existing member
            current_restrictions = member.get("restricted_features", [])
            new_restrictions = list(set(current_restrictions + features))
            member["restricted_features"] = new_restrictions
            member["restriction_reason"] = "Admin restriction"
            member["restriction_set_by"] = msg.from_user.id
            member["restriction_set_at"] = datetime.now(timezone.utc)
        
        member_schema = MemberSchema(**member)
        success = await add_or_update_member(msg.chat.id, member_schema)
        
        if not success:
            await reply_and_cleanup(msg, "❌ Failed to update user restrictions.", parse_mode="Markdown")
            return
            
        # Prepare confirmation message
        features_text = ", ".join([f"`{f}`" for f in features])
        confirmation = (
            f"🔒 *User Restrictions Updated*"
            f"• *User:* {user['mention']} (`{target_id}`)"
            f"• *Restricted Features:* {features_text}"
            f"• *Restricted by:* {msg.from_user.mention_html()}"
        )
        
        # Log action
        await log_admin_action(
            msg.chat.id,
            msg.from_user.id,
            "RESTRICT_USER",
            target_id,
            f"Restricted features: {', '.join(features)}",
            {"restricted_features": features, "user_name": user['full_name']}
        )
        
        await msg.reply(confirmation, parse_mode="HTML")
        
    except ValueError:
        await reply_and_cleanup(msg, "❌ Invalid user ID. Please provide a numeric ID.", parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Error in restrict command: {e}", exc_info=True)
        await reply_and_cleanup(msg, f"❌ Failed to restrict user: {str(e)}", parse_mode="Markdown")


@router.message(Command("unrestrict"), IsAdminFilter())
@rate_limit(limit=10, period=60)
async def cmd_unrestrict(msg: Message, command: CommandObject):
    """Remove restrictions for a user"""
    if not command.args:
        await reply_and_cleanup(
            msg,
            "⚠️ *Usage:* `/unrestrict <user_id> [<feature1,feature2,...>]`"
            "If no features specified, removes all restrictions."
            "Example: `/unrestrict 123456789 links,stickers` or `/unrestrict 123456789`",
            parse_mode="Markdown"
        )
        return
    
    try:
        args = command.args.split()
        target_id = int(args[0])
        features = []
        if len(args) > 1:
            features = [f.strip().lower() for f in args[1].split(",")]
        
        # Resolve user details
        user = await resolve_user(msg.bot, msg.chat.id, target_id)
        member = await get_member(msg.chat.id, target_id)
        
        if not member or not member.get("restricted_features"):
            await reply_and_cleanup(msg, f"✅ {user['mention']} has no restrictions to remove.", parse_mode="Markdown")
            return
            
        current_restrictions = member.get("restricted_features", [])
        if not features:
            # Remove all restrictions
            member["restricted_features"] = []
            action_text = "all restrictions"
        else:
            # Remove specific restrictions
            updated_restrictions = [f for f in current_restrictions if f not in features]
            invalid_features = [f for f in features if f not in current_restrictions]
            
            if not updated_restrictions:
                member["restricted_features"] = []
            else:
                member["restricted_features"] = updated_restrictions
                
            if invalid_features:
                await reply_and_cleanup(
                    msg,
                    f"⚠️ Some features were not restricted: {', '.join(invalid_features)}",
                    parse_mode="Markdown",
                    delay=10
                )
            
            action_text = f"restrictions: {', '.join(features)}"
        
        # Update member
        member["restriction_reason"] = None
        member["restriction_set_by"] = None
        member["restriction_set_at"] = None
        
        member_schema = MemberSchema(**member)
        success = await add_or_update_member(msg.chat.id, member_schema)
        
        if not success:
            await reply_and_cleanup(msg, "❌ Failed to update user restrictions.", parse_mode="Markdown")
            return
            
        # Log action
        await log_admin_action(
            msg.chat.id,
            msg.from_user.id,
            "UNRESTRICT_USER",
            target_id,
            f"Removed {action_text}",
            {"removed_features": features if features else "all", "user_name": user['full_name']}
        )
        
        confirmation = (
            f"🔓 *User Restrictions Removed*"
            f"• *User:* {user['mention']} (`{target_id}`)"
            f"• *Removed:* {action_text}"
            f"• *Action by:* {msg.from_user.mention_html()}"
        )
        
        await msg.reply(confirmation, parse_mode="HTML")
        
    except ValueError:
        await reply_and_cleanup(msg, "❌ Invalid user ID. Please provide a numeric ID.", parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Error in unrestrict command: {e}", exc_info=True)
        await reply_and_cleanup(msg, f"❌ Failed to unrestrict user: {str(e)}", parse_mode="Markdown")


@router.message(Command("restrictlist"), IsAdminFilter())
@rate_limit(limit=5, period=60)
async def cmd_restrictlist(msg: Message):
    """List all users with restrictions in the group"""
    try:
        restricted_users = await get_restricted_users(msg.chat.id)
        if not restricted_users:
            await reply_and_cleanup(msg, "✅ *No users with restrictions found.*", parse_mode="Markdown")
            return
            
        response = f"🔒 *Restricted Users List* ({len(restricted_users)} total)"
        
        for i, user_data in enumerate(restricted_users[:10], 1):  # Show first 10
            user_id = user_data.get("user_id")
            user = await resolve_user(msg.bot, msg.chat.id, user_id)
            features = user_data.get("restricted_features", [])
            reason = user_data.get("restriction_reason") or "No reason provided"
            set_at = user_data.get("restriction_set_at")
            
            time_str = "Unknown"
            if set_at:
                try:
                    time_str = datetime.fromisoformat(str(set_at).replace("Z", "+00:00")).strftime("%Y-%m-%d %H:%M")
                except:
                    pass
                    
            response += (
                f"{i}. *User:* {user['mention']} (`{user_id}`)"
                f"   *Restricted:* {', '.join(features)}"
                f"   *Reason:* {html.escape(reason)}"
                f"   *Since:* {time_str}"
            )
            
        if len(restricted_users) > 10:
            response += f"... and {len(restricted_users) - 10} more restricted users."
            
        await msg.reply(response, parse_mode="Markdown")
        await log_admin_action(msg.chat.id, msg.from_user.id, "VIEW_RESTRICTLIST", reason=f"Viewed list of {len(restricted_users)} restricted users")
        
    except Exception as e:
        logger.error(f"Error in restrictlist command: {e}", exc_info=True)
        await reply_and_cleanup(msg, f"❌ Error retrieving restricted users list: {str(e)}", parse_mode="Markdown")


@router.message(Command("logs"), IsAdminFilter())
@rate_limit(limit=5, period=120)
async def cmd_logs(msg: Message):
    """Show recent moderation logs"""
    try:
        logs = await get_logs(msg.chat.id, limit=15)
        
        if not logs:
            await reply_and_cleanup(msg, "📋 *No logs found for this group.*", parse_mode="Markdown")
            return
        
        response = "📋 *Recent Moderation Logs*\n\n"
        
        for i, log in enumerate(logs, 1):
            timestamp = datetime.fromisoformat(log["timestamp"].replace("Z", "+00:00"))
            time_str = timestamp.strftime("%Y-%m-%d %H:%M")
            
            admin_info = await resolve_user(msg.bot, msg.chat.id, log["admin_id"])
            target_info = await resolve_user(msg.bot, msg.chat.id, log["user_id"]) if log["user_id"] else None
            
            action = log["action"].replace("_", " ").title()
            emoji_map = {
                "BAN": "🔨", "KICK": "👢", "WARN": "⚠️", "MUTE": "🔇",
                "UNBAN": "✅", "UNMUTE": "🔊", "PURGE": "🧹", "SCAN": "🔍",
                "LOCKDOWN": "🔒", "SLOWMODE": "🐢", "ANTISPAM": "🛡️"
            }
            emoji = emoji_map.get(log["action"], "📝")
            
            response += (
                f"{i}. {emoji} *{action}*\n"
                f"   • *Admin:* {admin_info['mention']}\n"
                f"   • *Target:* {target_info['mention'] if target_info else 'N/A'}\n"
                f"   • *Reason:* {html.escape(log['reason'])}\n"
                f"   • *Time:* {time_str}\n\n"
            )
        
        await msg.reply(response, parse_mode="Markdown")
        await log_admin_action(msg.chat.id, msg.from_user.id, "VIEW_LOGS", reason="Viewed moderation logs")
    
    except Exception as e:
        logger.error(f"Error in logs command: {e}", exc_info=True)
        await reply_and_cleanup(msg, "❌ Failed to retrieve logs. Please try again.", parse_mode="Markdown")


@router.message(Command("health"), IsAdminFilter())
@rate_limit(limit=5, period=300)
async def cmd_health(msg: Message):
    """Check bot health status"""
    start_time = time.time()
    
    try:
        # Run health checks concurrently
        db_ok = await health_check()
        
        # Check bot API connectivity
        try:
            bot_info = await msg.bot.get_me()
            api_ok = True
        except Exception as e:
            logger.error(f"Bot API health check failed: {e}")
            api_ok = False
        
        # Check group config accessibility
        try:
            group_config = await get_group_config(msg.chat.id)
            config_ok = group_config is not None
        except Exception as e:
            logger.error(f"Group config health check failed: {e}")
            config_ok = False
        
        # Build response
        response = "🩺 *Bot Health Check*\n\n"
        
        # Database status
        response += f"{'✅' if db_ok else '❌'} *Database:* {'Healthy' if db_ok else 'Unhealthy'}\n"
        
        # API status
        response += f"{'✅' if api_ok else '❌'} *Telegram API:* {'Connected' if api_ok else 'Disconnected'}\n"
        
        # Config status
        response += f"{'✅' if config_ok else '❌'} *Group Config:* {'Accessible' if config_ok else 'Inaccessible'}\n\n"
        
        # Uptime calculation
        uptime = datetime.now(timezone.utc) - datetime.fromtimestamp(settings.START_TIME, timezone.utc)
        days = uptime.days
        hours, remainder = divmod(uptime.seconds, 3600)
        minutes, _ = divmod(remainder, 60)
        
        response += (
            f"⏱️ *Uptime:* {days}d {hours}h {minutes}m\n"
            f"⚡ *Response Time:* {(time.time() - start_time) * 1000:.1f}ms\n"
            f"🤖 *Version:* {settings.VERSION}"
        )
        
        # Overall status
        overall_ok = db_ok and api_ok and config_ok
        status_emoji = "✅" if overall_ok else "⚠️" if any([db_ok, api_ok, config_ok]) else "❌"
        
        await msg.reply(f"{status_emoji} {response}", parse_mode="Markdown")
        await log_admin_action(msg.chat.id, msg.from_user.id, "HEALTH_CHECK", reason="Performed health check")
    
    except Exception as e:
        logger.error(f"Error in health command: {e}", exc_info=True)
        await reply_and_cleanup(msg, f"❌ Health check failed: {str(e)}", parse_mode="Markdown")


@router.message(Command("title"), IsAdminFilter())
@rate_limit(limit=3, period=300)
async def cmd_title(msg: Message, command: CommandObject):
    """Change group title"""
    if not command.args:
        await reply_and_cleanup(
            msg,
            "⚠️ *Usage:* `/title New Group Title`\n"
            "Changes the group title to the specified text.",
            parse_mode="Markdown"
        )
        return
    
    new_title = command.args.strip()
    if len(new_title) > 255:
        await reply_and_cleanup(msg, "⚠️ Group title cannot exceed 255 characters.", parse_mode="Markdown")
        return
    
    try:
        await msg.bot.set_chat_title(msg.chat.id, new_title)
        
        await log_admin_action(
            msg.chat.id, 
            msg.from_user.id, 
            "SET_TITLE", 
            0, 
            f"Changed title to: {new_title}",
            {"old_title": msg.chat.title, "new_title": new_title}
        )
        
        await msg.reply(f"✅ *Group title updated to:*\n{html.escape(new_title)}", parse_mode="Markdown")
    
    except TelegramAPIError as e:
        logger.error(f"Telegram API error in title command: {e}")
        await reply_and_cleanup(msg, f"❌ Telegram error: {str(e)}. Make sure I have proper permissions.", parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Error in title command: {e}", exc_info=True)
        await reply_and_cleanup(msg, "❌ Failed to update group title. Please try again.", parse_mode="Markdown")


@router.message(Command("description"), IsAdminFilter())
@rate_limit(limit=3, period=300)
async def cmd_description(msg: Message, command: CommandObject):
    """Change group description"""
    if not command.args:
        await reply_and_cleanup(
            msg,
            "⚠️ *Usage:* `/description New group description`\n"
            "Changes the group description to the specified text.",
            parse_mode="Markdown"
        )
        return
    
    new_description = command.args.strip()
    if len(new_description) > 255:
        await reply_and_cleanup(msg, "⚠️ Group description cannot exceed 255 characters.", parse_mode="Markdown")
        return
    
    try:
        await msg.bot.set_chat_description(msg.chat.id, new_description)
        
        await log_admin_action(
            msg.chat.id, 
            msg.from_user.id, 
            "SET_DESCRIPTION", 
            0, 
            "Updated group description",
            {"description_length": len(new_description)}
        )
        
        await msg.reply(f"✅ *Group description updated.*", parse_mode="Markdown")
    
    except TelegramAPIError as e:
        logger.error(f"Telegram API error in description command: {e}")
        await reply_and_cleanup(msg, f"❌ Telegram error: {str(e)}. Make sure I have proper permissions.", parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Error in description command: {e}", exc_info=True)
        await reply_and_cleanup(msg, "❌ Failed to update group description. Please try again.", parse_mode="Markdown")


@router.message(Command("refresh_admins"), IsAdminFilter())
@rate_limit(limit=2, period=600)
async def cmd_refresh_admins(msg: Message):
    """Refresh the admin list for this group"""
    processing_msg = await msg.reply("🔄 *Refreshing admin list...*", parse_mode="Markdown")
    
    try:
        count = await backfill_admin_data(msg.chat.id, msg.bot)
        
        await msg.bot.edit_message_text(
            f"✅ *Successfully refreshed admin list.*\n"
            f"Updated {count} admin(s) in the database.",
            chat_id=msg.chat.id,
            message_id=processing_msg.message_id,
            parse_mode="Markdown"
        )
        
        await log_admin_action(
            msg.chat.id, 
            msg.from_user.id, 
            "REFRESH_ADMINS", 
            0, 
            f"Manual refresh by {msg.from_user.full_name}",
            {"admin_count": count}
        )
    
    except Exception as e:
        logger.error(f"Error refreshing admins: {e}", exc_info=True)
        await msg.bot.edit_message_text(
            f"❌ *Failed to refresh admin list:*\n{str(e)}",
            chat_id=msg.chat.id,
            message_id=processing_msg.message_id,
            parse_mode="Markdown"
        )


@router.message(Command("save_admins"), IsAdminFilter())
@rate_limit(limit=2, period=600)
async def cmd_save_admins(msg: Message):
    """Command to save the current admin list to database"""
    processing_msg = await msg.reply("💾 *Saving admin list to database...*", parse_mode="Markdown")
    
    try:
        chat = await msg.bot.get_chat(msg.chat.id)
        admins = await chat.get_administrators()
        saved_count = 0
        failed_count = 0
        
        for admin in admins:
            user = admin.user
            try:
                member = MemberSchema(
                    user_id=user.id,
                    full_name=user.full_name or user.first_name,
                    username=user.username or "",
                    status="admin",
                    is_whitelisted=True,
                    join_date=datetime.now(timezone.utc),
                    last_active=datetime.now(timezone.utc),
                    message_count=0
                )
                if await add_or_update_member(msg.chat.id, member):
                    saved_count += 1
                else:
                    failed_count += 1
            except Exception as e:
                logger.error(f"Error saving admin {user.id}: {e}")
                failed_count += 1
        
        status_text = (
            f"✅ *Admin list saved successfully.*\n"
            f"✓ {saved_count} admins saved\n"
            f"✗ {failed_count} failed"
        )
        
        await msg.bot.edit_message_text(
            status_text,
            chat_id=msg.chat.id,
            message_id=processing_msg.message_id,
            parse_mode="Markdown"
        )
        
        await log_admin_action(
            msg.chat.id, 
            msg.from_user.id, 
            "SAVE_ADMINS", 
            0, 
            f"Manual save by {msg.from_user.full_name}",
            {"saved_count": saved_count, "failed_count": failed_count}
        )
    
    except Exception as e:
        logger.error(f"Error saving admins: {e}", exc_info=True)
        await msg.bot.edit_message_text(
            f"❌ *Failed to save admin list:*\n{str(e)}",
            chat_id=msg.chat.id,
            message_id=processing_msg.message_id,
            parse_mode="Markdown"
        )

# ==================== NEW ADVANCED COMMANDS ====================

# 6. Fix the welcome message command to properly save to database
@router.message(Command("setwelcome"), IsAdminFilter())
@rate_limit(limit=5, period=120)
async def cmd_setwelcome(msg: Message, command: CommandObject):
    """Set a welcome message for new members"""
    if not command.args:
        help_text = (
            "👋 *Set Welcome Message*\n"
            "Use placeholders:\n"
            "• `{name}` - User's full name\n"
            "• `{username}` - User's username\n"
            "• `{group}` - Group name\n"
            "• `{count}` - Member count\n"
            "Example: `/setwelcome Welcome {name} to {group}! Read the rules!`\n"
            "Use `/getwelcome` to view the current welcome message."
        )
        await msg.reply(help_text, parse_mode="Markdown")
        return
        
    welcome_text = command.args.strip()
    
    # Validate placeholders
    valid_placeholders = ["{name}", "{username}", "{group}", "{count}"]
    placeholders = re.findall(r"\{[^}]+\}", welcome_text)
    invalid_placeholders = [p for p in placeholders if p not in valid_placeholders]
    
    if invalid_placeholders:
        await reply_and_cleanup(
            msg,
            f"❌ Invalid placeholders: {', '.join(invalid_placeholders)}\n"
            f"Valid placeholders: {', '.join(valid_placeholders)}",
            parse_mode="Markdown"
        )
        return
    
    # Test formatting with sample values
    try:
        test_message = welcome_text.format(
            name="Test User",
            username="@testuser",
            group=msg.chat.title or "this group",
            count=100
        )
    except KeyError as e:
        await reply_and_cleanup(
            msg,
            f"❌ Invalid placeholder format: `{e}`",
            parse_mode="Markdown"
        )
        return
    except Exception as e:
        logger.error(f"Error formatting welcome message: {e}")
        await reply_and_cleanup(
            msg,
            "❌ Error formatting welcome message. Check your placeholders.",
            parse_mode="Markdown"
        )
        return
    
    # Save to database
    try:
        success = await update_welcome(msg.chat.id, welcome_text)
        if not success:
            await reply_and_cleanup(msg, "❌ Failed to save welcome message.", parse_mode="Markdown")
            return
            
        await log_admin_action(
            msg.chat.id, 
            msg.from_user.id, 
            "SET_WELCOME", 
            0, 
            "Updated welcome message",
            {"welcome_text": welcome_text[:100] + "..." if len(welcome_text) > 100 else welcome_text}
        )
        
        confirmation = (
            f"✅ *Welcome message set successfully!*\n"
            f"*Preview:*\n{test_message}"
        )
        await msg.reply(confirmation, parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Error setting welcome message: {e}", exc_info=True)
        await reply_and_cleanup(msg, f"❌ Failed to set welcome message: {str(e)}", parse_mode="Markdown")

@router.message(Command("getwelcome"), IsAdminFilter())
@rate_limit(limit=5, period=120)
async def cmd_getwelcome(msg: Message):
    """Get the current welcome message"""
    try:
        welcome_msg = await get_welcome(msg.chat.id)
        
        if not welcome_msg or not welcome_msg.strip():
            help_text = (
                "👋 *No welcome message set.*\n\n"
                "Use `/setwelcome` to create one.\n\n"
                "Available placeholders:\n"
                "• `{name}` - User's full name\n"
                "• `{username}` - User's username\n"
                "• `{group}` - Group name\n"
                "• `{count}` - Member count"
            )
            await msg.reply(help_text, parse_mode="Markdown")
            return
        
        status_text = (
            f"👋 *Current Welcome Message:*\n\n"
            f"{html.escape(welcome_msg)}\n\n"
            f"💡 *Tip:* Use `/setwelcome` to update it."
        )
        
        await msg.reply(status_text, parse_mode="Markdown")
        await log_admin_action(msg.chat.id, msg.from_user.id, "GET_WELCOME", reason="Viewed welcome message")
    
    except Exception as e:
        logger.error(f"Error getting welcome message: {e}", exc_info=True)
        await reply_and_cleanup(msg, f"❌ Error retrieving welcome message: {str(e)}", parse_mode="Markdown")


@router.message(Command("setrules"), IsAdminFilter())
@rate_limit(limit=5, period=120)
async def cmd_setrules(msg: Message, command: CommandObject):
    """Set group rules (one per line)"""
    if not command.args:
        help_text = (
            "📜 *Set Group Rules*\n\n"
            "Provide rules separated by new lines.\n"
            "Example:\n"
            "```\n"
            "/setrules\n"
            "1. Be respectful to others\n"
            "2. No spamming\n"
            "3. No NSFW content\n"
            "```\n\n"
            "Use `/rules` to view the current rules."
        )
        await msg.reply(help_text, parse_mode="Markdown")
        return
    
    rules_text = command.args.strip().split("\n")
    rules = []
    
    for i, rule_text in enumerate(rules_text, 1):
        rule = rule_text.strip()
        if rule:  # Skip empty lines
            rules.append(RuleSchema(id=i, text=rule))
    
    if not rules:
        await reply_and_cleanup(msg, "❌ No valid rules found. Please provide at least one rule.", parse_mode="Markdown")
        return
    
    try:
        # Update rules in database
        await update_group_config(msg.chat.id, {"rules": [r.dict() for r in rules]})
        
        # Format rules for display
        formatted_rules = "\n".join(f"{i}. {html.escape(r.text)}" for i, r in enumerate(rules, 1))
        
        await log_admin_action(
            msg.chat.id, 
            msg.from_user.id, 
            "SET_RULES", 
            0, 
            f"Set {len(rules)} rules",
            {"rule_count": len(rules)}
        )
        
        confirmation = (
            f"✅ *Group Rules Updated* ({len(rules)} rules)\n\n"
            f"{formatted_rules}\n\n"
            f"ℹ️ Members can view rules with `/rules` command."
        )
        
        await msg.reply(confirmation, parse_mode="Markdown")
    
    except Exception as e:
        logger.error(f"Error setting rules: {e}", exc_info=True)
        await reply_and_cleanup(msg, f"❌ Failed to set rules: {str(e)}", parse_mode="Markdown")


@router.message(Command("setlogchannel"), IsAdminFilter())
@rate_limit(limit=3, period=300)
async def cmd_setlogchannel(msg: Message, command: CommandObject):
    """Set a log channel for admin actions"""
    if not command.args:
        help_text = (
            "📲 *Set Log Channel*\n\n"
            "Provide a channel ID where admin actions will be logged.\n"
            "Get the ID by adding me to the channel and using `/id` command there.\n\n"
            "Example: `/setlogchannel -1001234567890`\n\n"
            "Use this command without arguments to remove the current log channel."
        )
        await msg.reply(help_text, parse_mode="Markdown")
        return
    
    try:
        # Handle removing log channel
        if command.args.lower() in ["remove", "clear", "none", "off"]:
            await update_group_config(msg.chat.id, {"log_channel_id": None})
            await log_admin_action(msg.chat.id, msg.from_user.id, "REMOVE_LOG_CHANNEL", reason="Removed log channel")
            await msg.reply("✅ *Log channel removed successfully.*", parse_mode="Markdown")
            return
        
        # Parse channel ID
        channel_id = int(command.args.strip())
        
        # Validate channel ID format (Telegram channel IDs start with -100)
        if not str(channel_id).startswith("-100"):
            await reply_and_cleanup(
                msg,
                "❌ Invalid channel ID format. Channel IDs should start with `-100`.",
                parse_mode="Markdown"
            )
            return
        
        # Test if bot can access the channel
        try:
            chat = await msg.bot.get_chat(channel_id)
            if chat.type != "channel":
                await reply_and_cleanup(msg, "❌ The provided ID is not a channel.", parse_mode="Markdown")
                return
            
            # Test sending a message
            test_msg = await msg.bot.send_message(
                channel_id, 
                "📡 *Guardian Bot Log Channel Test*\n\nThis channel has been configured to receive admin action logs from your group.",
                parse_mode="Markdown"
            )
            await safe_delete_message(msg.bot, channel_id, test_msg.message_id)
            
        except TelegramForbiddenError:
            await reply_and_cleanup(
                msg,
                "❌ I don't have access to this channel. Please add me as an admin first.",
                parse_mode="Markdown"
            )
            return
        except TelegramBadRequest as e:
            if "chat not found" in str(e).lower():
                await reply_and_cleanup(
                    msg,
                    "❌ Channel not found. Please check the ID is correct.",
                    parse_mode="Markdown"
                )
                return
            raise
        
        # Update group config
        await update_group_config(msg.chat.id, {"log_channel_id": channel_id})
        
        await log_admin_action(
            msg.chat.id, 
            msg.from_user.id, 
            "SET_LOG_CHANNEL", 
            0, 
            f"Set log channel to {channel_id}",
            {"channel_id": channel_id}
        )
        
        confirmation = (
            f"✅ *Log channel set successfully!*\n\n"
            f"Admin actions will now be logged to:\n"
            f"• Channel ID: `{channel_id}`\n"
            f"• Channel: {html.escape(chat.title)}"
        )
        
        await msg.reply(confirmation, parse_mode="Markdown")
    
    except ValueError:
        await reply_and_cleanup(msg, "❌ Invalid channel ID. Please provide a numeric ID.", parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Error setting log channel: {e}", exc_info=True)
        await reply_and_cleanup(msg, f"❌ Failed to set log channel: {str(e)}", parse_mode="Markdown")


@router.message(Command("banlist"), IsAdminFilter())
@rate_limit(limit=3, period=120)
async def cmd_banlist(msg: Message):
    """List all banned users in the group"""
    try:
        bans = await get_bans(msg.chat.id)
        
        if not bans:
            await reply_and_cleanup(msg, "✅ *No banned users found.*", parse_mode="Markdown")
            return
        
        # Sort by most recent first
        bans.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
        
        response = f"🔨 *Ban List* ({len(bans)} total)\n\n"
        
        for i, ban in enumerate(bans[:10], 1):  # Show first 10
            user_id = ban.get("user_id", "Unknown")
            reason = ban.get("reason", "No reason")
            banned_by = ban.get("banned_by", "Unknown")
            duration = ban.get("duration", "Permanent")
            timestamp = ban.get("timestamp", "")
            
            try:
                timestamp_dt = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00"))
                time_str = timestamp_dt.strftime("%Y-%m-%d %H:%M")
            except:
                time_str = "Unknown"
            
            response += (
                f"{i}. *User ID:* `{user_id}`\n"
                f"   *Reason:* {html.escape(reason)}\n"
                f"   *Duration:* {duration if duration else 'Permanent'}\n"
                f"   *Banned by:* `{banned_by}`\n"
                f"   *Time:* {time_str}\n\n"
            )
        
        if len(bans) > 10:
            response += f"_... and {len(bans) - 10} more banned users._"
        
        await msg.reply(response, parse_mode="Markdown")
        await log_admin_action(msg.chat.id, msg.from_user.id, "VIEW_BANLIST", reason=f"Viewed list of {len(bans)} banned users")
    
    except Exception as e:
        logger.error(f"Error in banlist command: {e}", exc_info=True)
        await reply_and_cleanup(msg, f"❌ Error retrieving ban list: {str(e)}", parse_mode="Markdown")


@router.message(Command("warnlist"), IsAdminFilter())
@rate_limit(limit=3, period=120)
async def cmd_warnlist(msg: Message):
    """List all warned users in the group"""
    try:
        warnings = await get_warnings(msg.chat.id)
        
        if not warnings:
            await reply_and_cleanup(msg, "✅ *No warnings found.*", parse_mode="Markdown")
            return
        
        # Group warnings by user
        user_warnings = {}
        for warning in warnings:
            user_id = warning.get("user_id")
            if user_id not in user_warnings:
                user_warnings[user_id] = []
            user_warnings[user_id].append(warning)
        
        # Sort users by warning count (descending)
        sorted_users = sorted(user_warnings.items(), key=lambda x: len(x[1]), reverse=True)
        
        response = f"⚠️ *Warning List* ({len(warnings)} total warnings)\n\n"
        
        for i, (user_id, user_warns) in enumerate(sorted_users[:10], 1):  # Show top 10
            user = await resolve_user(msg.bot, msg.chat.id, user_id)
            warn_count = len(user_warns)
            last_warning = user_warns[-1]
            last_reason = last_warning.get("reason", "No reason")
            
            response += (
                f"{i}. *User:* {user['mention']} (`{user_id}`)\n"
                f"   *Warnings:* {warn_count}\n"
                f"   *Last Reason:* {html.escape(last_reason)}\n"
                f"   *Last By:* `{last_warning.get('admin_id', 'Unknown')}`\n\n"
            )
        
        if len(sorted_users) > 10:
            response += f"_... and {len(sorted_users) - 10} more users with warnings._"
        
        await msg.reply(response, parse_mode="Markdown")
        await log_admin_action(msg.chat.id, msg.from_user.id, "VIEW_WARNLIST", reason=f"Viewed list of warnings for {len(sorted_users)} users")
    
    except Exception as e:
        logger.error(f"Error in warnlist command: {e}", exc_info=True)
        await reply_and_cleanup(msg, f"❌ Error retrieving warning list: {str(e)}", parse_mode="Markdown")


@router.message(Command("user"), IsAdminFilter())
@rate_limit(limit=5, period=60)
async def cmd_user(msg: Message, command: CommandObject):
    """Get detailed information about a specific user"""
    target_id = await get_target_user(msg, command)
    if not target_id:
        await reply_and_cleanup(
            msg,
            "👤 *User Information*\n\n"
            "Reply to a user's message or provide a user ID to get detailed information.\n\n"
            "Example: `/user 123456789` or reply to a message",
            parse_mode="Markdown"
        )
        return
    
    try:
        # Get user details
        user = await resolve_user(msg.bot, msg.chat.id, target_id)
        
        # Get member data from database
        member = await get_member(msg.chat.id, target_id)
        
        # Get warnings and bans
        user_warnings = await get_warnings(msg.chat.id, target_id)
        user_bans = [b for b in await get_bans(msg.chat.id) if b.get("user_id") == target_id]
        
        # Get chat permissions
        try:
            chat_member = await msg.bot.get_chat_member(msg.chat.id, target_id)
            status = chat_member.status
            
            status_map = {
                "creator": "👑 Group Creator",
                "administrator": "🛡️ Admin",
                "member": "✅ Member",
                "restricted": "🔇 Restricted",
                "left": "🚪 Left",
                "kicked": "🔨 Banned"
            }
            
            status_text = status_map.get(status, status.capitalize())
        except Exception:
            status_text = "❓ Unknown"
        
        # Build info text
        info = (
            f"👤 *User Information*\n\n"
            f"🆔 *ID:* `{target_id}`\n"
            f"📛 *Name:* {html.escape(user['full_name'])}\n"
            "👤 *Username:* {f'@{user['username']}' if user['username'] else 'None'}\n"
            f"📊 *Status:* {status_text}\n"
            f"⚠️ *Warnings:* {len(user_warnings)}\n"
            f"🚫 *Bans:* {len(user_bans)}"
        )
        
        if member:
            join_date = member.get("join_date")
            if join_date:
                try:
                    join_dt = datetime.fromisoformat(str(join_date).replace("Z", "+00:00"))
                    info += f"\n📅 *Joined:* {join_dt.strftime('%Y-%m-%d %H:%M')}"
                except Exception:
                    pass
            
            last_active = member.get("last_active")
            if last_active:
                try:
                    last_dt = datetime.fromisoformat(str(last_active).replace("Z", "+00:00"))
                    time_diff = format_time_difference(last_dt)
                    info += f"\n🕒 *Last Active:* {time_diff} ago"
                except Exception:
                    pass
            
            message_count = member.get("message_count", 0)
            info += f"\n💬 *Messages:* {message_count}"
        
        await msg.reply(info, parse_mode="Markdown")
        await log_admin_action(msg.chat.id, msg.from_user.id, "USER_INFO", target_id, reason="Viewed user details")
    
    except Exception as e:
        logger.error(f"Error in user command: {e}", exc_info=True)
        await reply_and_cleanup(msg, f"❌ Error retrieving user information: {str(e)}", parse_mode="Markdown")


@router.message(Command("addblacklist"), IsAdminFilter())
@rate_limit(limit=5, period=120)
async def cmd_addblacklist(msg: Message, command: CommandObject):
    """Add items to the blacklist (sticker IDs, GIF IDs, etc.)"""
    if not command.args:
        help_text = (
            "🚫 *Add to Blacklist*\n\n"
            "Add items to blacklist. Can be:\n"
            "• Sticker/GIF IDs\n"
            "• Words or phrases\n"
            "• User IDs\n\n"
            "Example: `/addblacklist word1, word2, sticker_id`\n\n"
            "Items will be checked against messages and media."
        )
        await msg.reply(help_text, parse_mode="Markdown")
        return
    
    items = [item.strip() for item in command.args.split(",") if item.strip()]
    
    if not items:
        await reply_and_cleanup(msg, "❌ No valid items to blacklist.", parse_mode="Markdown")
        return
    
    try:
        # In a real implementation, you would add these to your blacklist database
        # For this example, we'll log the action and simulate adding them
        
        # Update group config with blacklist items
        group_data = await get_group_config(msg.chat.id)
        if not group_data:
            await ensure_group_initialized(msg.chat.id, msg.chat.title or "Unknown Group")
            group_data = await get_group_config(msg.chat.id)
        
        group = GroupConfig(**group_data)
        
        # Merge with existing blacklist or create new one
        current_blacklist = group.blacklist or []
        new_items = [item for item in items if item not in current_blacklist]
        updated_blacklist = current_blacklist + new_items
        
        # Save updated blacklist
        group.blacklist = updated_blacklist
        await update_group_config(msg.chat.id, group)
        
        await log_admin_action(
            msg.chat.id, 
            msg.from_user.id, 
            "ADD_BLACKLIST", 
            0, 
            f"Added {len(new_items)} items to blacklist",
            {"items_added": new_items, "total_blacklist": len(updated_blacklist)}
        )
        
        if new_items:
            items_text = "\n".join([f"• `{item}`" for item in new_items[:10]])
            more_text = f"\n... and {len(new_items) - 10} more" if len(new_items) > 10 else ""
            
            confirmation = (
                f"✅ *Added {len(new_items)} items to blacklist*\n\n"
                f"*New Items:*\n{items_text}{more_text}\n\n"
                f"*Total Blacklisted Items:* {len(updated_blacklist)}"
            )
        else:
            confirmation = "ℹ️ *No new items added.* All items were already in the blacklist."
        
        await msg.reply(confirmation, parse_mode="Markdown")
    
    except Exception as e:
        logger.error(f"Error adding to blacklist: {e}", exc_info=True)
        await reply_and_cleanup(msg, f"❌ Failed to update blacklist: {str(e)}", parse_mode="Markdown")


@router.message(Command("setnightmode"), IsAdminFilter())
@rate_limit(limit=5, period=120)
async def cmd_setnightmode(msg: Message, command: CommandObject):
    """Configure night mode settings"""
    try:
        await ensure_group_initialized(msg.chat.id, msg.chat.title or "Unknown Group")
        group_data = await get_group_config(msg.chat.id)
        
        if not group_data:
            await reply_and_cleanup(msg, "❌ Failed to load group configuration.", parse_mode="Markdown")
            return
        
        group = GroupConfig(**group_data)
        
        # Show current settings if no arguments provided
        if not command.args or command.args.lower() in ["status", "info"]:
            status = "✅ *Enabled*" if group.night_mode_enabled else "❌ *Disabled*"
            start = group.night_mode_start or 0
            end = group.night_mode_end or 7
            
            info_text = (
                f"🌙 *Night Mode Settings*\n\n"
                f"• *Status:* {status}\n"
                f"• *Active Hours:* {start}:00 to {end}:00\n"
                f"• *Timezone:* UTC\n\n"
                f"ℹ️ *Usage:* `/setnightmode <on/off> <start_hour> <end_hour>`\n"
                f"Example: `/setnightmode on 23 7`"
            )
            await msg.reply(info_text, parse_mode="Markdown")
            return
        
        args = command.args.split()
        if len(args) < 3:
            await reply_and_cleanup(
                msg,
                "⚠️ *Usage:* `/setnightmode <on/off> <start_hour> <end_hour>`\n"
                "Example: `/setnightmode on 23 7`",
                parse_mode="Markdown"
            )
            return
        
        enable = args[0].lower() in ["on", "enable", "true", "1", "yes"]
        try:
            start_hour = int(args[1])
            end_hour = int(args[2])
            
            if not (0 <= start_hour <= 23 and 0 <= end_hour <= 23):
                await reply_and_cleanup(msg, "⚠️ Hours must be between 0 and 23.", parse_mode="Markdown")
                return
            
            # Update settings
            group.night_mode_enabled = enable
            group.night_mode_start = start_hour
            group.night_mode_end = end_hour
            await update_group_config(msg.chat.id, group)
            
            status = "✅ *Enabled*" if enable else "❌ *Disabled*"
            confirmation = (
                f"🌙 *Night Mode Updated*\n\n"
                f"• *Status:* {status}\n"
                f"• *Hours:* {start_hour}:00 to {end_hour}:00 UTC\n\n"
                f"ℹ️ Night mode will {'now' if enable else 'no longer'} restrict messages during these hours."
            )
            
            await log_admin_action(
                msg.chat.id, 
                msg.from_user.id, 
                "SET_NIGHTMODE", 
                0, 
                f"{'Enabled' if enable else 'Disabled'} night mode: {start_hour}:00-{end_hour}:00",
                {"enabled": enable, "start_hour": start_hour, "end_hour": end_hour}
            )
            
            await msg.reply(confirmation, parse_mode="Markdown")
        
        except ValueError:
            await reply_and_cleanup(msg, "⚠️ Start and end hours must be numbers.", parse_mode="Markdown")
    
    except Exception as e:
        logger.error(f"Error in setnightmode command: {e}", exc_info=True)
        await reply_and_cleanup(msg, f"❌ Error updating night mode: {str(e)}", parse_mode="Markdown")

# ==================== CALLBACK HANDLERS ====================

@router.callback_query(F.data == "close")
async def close_menu(cb: CallbackQuery):
    """Close the settings menu"""
    try:
        await cb.message.delete()
        await cb.answer("Menu closed")
    except Exception as e:
        logger.error(f"Error closing menu: {e}")
        try:
            await cb.answer("Error closing menu", show_alert=True)
        except:
            pass


@router.callback_query(F.data.startswith("toggle:"))
async def toggle_setting(cb: CallbackQuery):
    """Toggle a specific setting"""
    field = cb.data.split(":", 1)[1]
    valid_fields = [
        "block_stickers", "block_gifs", "block_voice", "block_links",
        "night_mode_enabled", "anti_spam_enabled"
    ]
    
    if field not in valid_fields:
        await cb.answer("❌ Invalid setting", show_alert=True)
        return
    
    try:
        group_data = await get_group_config(cb.message.chat.id)
        if not group_data:
            await cb.answer("❌ Group config not found", show_alert=True)
            return
        
        group = GroupConfig(**group_data)
        current = getattr(group, field)
        setattr(group, field, not current)
        
        # Special handling for anti_spam_enabled
        if field == "anti_spam_enabled":
            if not hasattr(group, "anti_spam"):
                group.anti_spam = AntiSpamConfig()
            group.anti_spam.enabled = not current
        
        await update_group_config(cb.message.chat.id, group)
        
        # Prepare status message
        field_name = field.replace("_", " ").title()
        status = "enabled" if not current else "disabled"
        
        await cb.answer(f"✅ {field_name} {status}", show_alert=False)
        
        # Refresh settings menu
        await cmd_settings(cb.message)
        await log_admin_action(cb.message.chat.id, cb.from_user.id, "TOGGLE_SETTING", reason=f"{field} {status}")
    
    except Exception as e:
        logger.error(f"Error toggling setting {field}: {e}", exc_info=True)
        await cb.answer("❌ Error updating setting", show_alert=True)


# src/handlers/admin.py (partial changes)

# First, add 'rules' field to GroupConfig model in src/models/group.py
# class GroupConfig(BaseModel):
#     # ... existing fields ...
#     rules: List[RuleSchema] = Field(default_factory=list)  # Add this field

# Then fix the callback handlers in admin.py:

@router.callback_query(F.data.startswith("cmd:"))
async def run_command(cb: CallbackQuery):
    """Run a command from callback data with proper response handling"""
    await cb.answer()  # Always acknowledge callback immediately
    cmd = cb.data.split(":", 1)[1]
    valid_commands = ["purge", "stats", "slowmode", "scan"]
    if cmd not in valid_commands:
        await cb.message.edit_text("❌ Invalid command selected.", reply_markup=get_back_keyboard())
        return
    try:
        # Instead of executing commands directly, show confirmation or UI
        if cmd == "purge":
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(text="🧹 Purge 10", callback_data="purge:10"),
                    InlineKeyboardButton(text="🧹 Purge 50", callback_data="purge:50")
                ],
                [
                    InlineKeyboardButton(text="⚠️ Purge 100", callback_data="purge:100"),
                    InlineKeyboardButton(text="🔙 Back", callback_data="settings:main")
                ]
            ])
            await cb.message.edit_text(
                "🧹 *Select messages to purge:*",
                reply_markup=keyboard,
                parse_mode="Markdown"
            )
        
        elif cmd == "stats":
            # Generate stats content and update current message
            stats_text = await generate_stats_text(cb.message.chat.id, cb.bot)
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Back", callback_data="settings:main")]
            ])
            await cb.message.edit_text(
                stats_text,
                reply_markup=keyboard,
                parse_mode="Markdown"
            )
        
        elif cmd == "slowmode":
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(text="⏱️ 30 sec", callback_data="slowmode:30"),
                    InlineKeyboardButton(text="⏱️ 1 min", callback_data="slowmode:60")
                ],
                [
                    InlineKeyboardButton(text="⏱️ 5 min", callback_data="slowmode:300"),
                    InlineKeyboardButton(text="⏱️ 15 min", callback_data="slowmode:900")
                ],
                [
                    InlineKeyboardButton(text="🚫 Disable", callback_data="slowmode:0"),
                    InlineKeyboardButton(text="🔙 Back", callback_data="settings:main")
                ]
            ])
            await cb.message.edit_text(
                "🐢 *Select slow mode duration:*",
                reply_markup=keyboard,
                parse_mode="Markdown"
            )
        
        elif cmd == "scan":
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(text="🔍 Scan 50", callback_data="scan:50"),
                    InlineKeyboardButton(text="🔍 Scan 100", callback_data="scan:100")
                ],
                [
                    InlineKeyboardButton(text="🔙 Back", callback_data="settings:main")
                ]
            ])
            await cb.message.edit_text(
                "🔍 *Select messages to scan for violations:*",
                reply_markup=keyboard,
                parse_mode="Markdown"
            )
    except Exception as e:
        logger.error(f"Error handling command callback {cmd}: {e}", exc_info=True)
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Back", callback_data="settings:main")]
        ])
        await cb.message.edit_text(
            f"❌ Error executing command: {str(e)}",
            reply_markup=keyboard,
            parse_mode="Markdown"
        )

# Add dedicated handlers for the confirmation callbacks
@router.callback_query(F.data.startswith("purge:"))
async def confirm_purge(cb: CallbackQuery):
    await cb.answer()
    count = int(cb.data.split(":")[1])
    try:
        # Purge implementation (simplified)
        deleted_count = await perform_purge(cb.message.chat.id, cb.bot, count)
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Back to Settings", callback_data="settings:main")]
        ])
        
        await cb.message.edit_text(
            f"✅ *Successfully purged {deleted_count} messages*",
            reply_markup=keyboard,
            parse_mode="Markdown"
        )
        await log_admin_action(cb.message.chat.id, cb.from_user.id, "PURGE", reason=f"Purged {count} messages")
    except Exception as e:
        logger.error(f"Error in purge callback: {e}", exc_info=True)
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Back", callback_data="cmd:purge")]
        ])
        await cb.message.edit_text(
            f"❌ Failed to purge messages: {str(e)}",
            reply_markup=keyboard,
            parse_mode="Markdown"
        )
        

# @router.callback_query(F.data.startswith("slowmode:"))
# async def set_slowmode(cb: CallbackQuery):
#     await cb.answer()
#     seconds = int(cb.data.split(":")[1])
#     try:
#         await cb.bot.set_slow_mode(cb.message.chat.id, seconds)
#         status = f"{seconds} seconds" if seconds > 0 else "disabled"
        
#         keyboard = InlineKeyboardMarkup(inline_keyboard=[
#             [InlineKeyboardButton(text="🔙 Back to Settings", callback_data="settings:main")]
#         ])
        
#         await cb.message.edit_text(
#             f"🐢 *Slow mode {status}.*",
#             reply_markup=keyboard,
#             parse_mode="Markdown"
#         )
#         await log_admin_action(cb.message.chat.id, cb.from_user.id, "SLOWMODE", reason=f"Set to {seconds} seconds")
#     except TelegramBadRequest as e:
#         logger.error(f"Telegram error in slowmode: {e}")
#         keyboard = InlineKeyboardMarkup(inline_keyboard=[
#             [InlineKeyboardButton(text="🔙 Back", callback_data="cmd:slowmode")]
#         ])
#         await cb.message.edit_text(
#             f"❌ Telegram error: {str(e)}. Make sure I have proper permissions.",
#             reply_markup=keyboard,
#             parse_mode="Markdown"
#         )
#     except Exception as e:
#         logger.error(f"Error in slowmode callback: {e}", exc_info=True)
#         keyboard = InlineKeyboardMarkup(inline_keyboard=[
#             [InlineKeyboardButton(text="🔙 Back", callback_data="cmd:slowmode")]
#         ])
#         await cb.message.edit_text(
#             f"❌ Failed to set slow mode: {str(e)}",
#             reply_markup=keyboard,
#             parse_mode="Markdown"
#         )
@router.callback_query(F.data.startswith("slowmode:"))
async def set_slowmode(cb: CallbackQuery):
    """Set slow mode for a chat using the correct Aiogram 3.x method"""
    await cb.answer()
    seconds = int(cb.data.split(":")[1])
    try:
        # CORRECT Aiogram 3.x implementation
        await cb.bot.set_chat_slow_mode_delay(
            chat_id=cb.message.chat.id,
            slow_mode_delay=seconds
        )
        
        status = f"{seconds} seconds" if seconds > 0 else "disabled"
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Back to Settings", callback_data="settings:main")]
        ])
        
        await cb.message.edit_text(
            f"🐢 *Slow mode {status}.*",
            reply_markup=keyboard,
            parse_mode="Markdown"
        )
        await log_admin_action(
            cb.message.chat.id,
            cb.from_user.id,
            "SLOWMODE",
            reason=f"Set to {seconds} seconds"
        )
    except Exception as e:
        logger.error(f"Error in slowmode callback: {e}", exc_info=True)
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Back", callback_data="cmd:slowmode")]
        ])
        # Use HTML instead of Markdown to avoid parsing issues with error messages
        error_msg = f"❌ Failed to set slow mode: {html.escape(str(e))}"
        await cb.message.edit_text(
            error_msg,
            reply_markup=keyboard,
            parse_mode=None  # No formatting to avoid parsing issues
        )

@router.callback_query(F.data.startswith("scan:"))
async def confirm_scan(cb: CallbackQuery):
    await cb.answer()
    count = int(cb.data.split(":")[1])
    try:
        # Show scanning in progress
        await cb.message.edit_text("🔍 *Scanning messages...*", parse_mode="Markdown")
        
        # Get recent messages from database
        history = await get_chat_history(cb.message.chat.id, limit=count)
        violations = await analyze_messages_for_violations(history, cb.message.chat.id)
        
        # Prepare report
        if violations:
            report = f"⚠️ *Scan Complete: {len(violations)} potential violations found*\n"
            for i, violation in enumerate(violations[:10], 1):
                user = await resolve_user(cb.bot, cb.message.chat.id, violation["user_id"])
                report += (
                    f"{i}. *{violation['type']}* by {user['mention']}\n"
                    f"   `{violation['text']}`\n"
                )
            if len(violations) > 10:
                report += f"\n... and {len(violations) - 10} more violations."
        else:
            report = "✅ *Scan complete: No violations found.*"
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Back to Settings", callback_data="settings:main")]
        ])
        
        await cb.message.edit_text(
            report,
            reply_markup=keyboard,
            parse_mode="Markdown"
        )
        await log_admin_action(cb.message.chat.id, cb.from_user.id, "SCAN", reason=f"Scanned {count} messages")
    except Exception as e:
        logger.error(f"Error in scan callback: {e}", exc_info=True)
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Back", callback_data="cmd:scan")]
        ])
        await cb.message.edit_text(
            f"❌ Error scanning messages: {str(e)}",
            reply_markup=keyboard,
            parse_mode="Markdown"
        )

# Helper function to generate stats text
async def generate_stats_text(chat_id: int, bot: Bot) -> str:
    """Generate formatted stats text for display"""
    try:
        members = await get_members(chat_id)
        bans = await get_bans(chat_id)
        warnings = await get_warnings(chat_id)
        history = await get_chat_history(chat_id, limit=1000)

        active_members = len([m for m in members if m.get("status") == "member"])
        admins = len([m for m in members if m.get("status") == "admin"])

        # Calculate today's messages
        today = datetime.now(timezone.utc).date()
        today_msgs = 0

        for msg in history:
            created_at = msg.get("created_at")

            # If datetime → use directly
            if isinstance(created_at, datetime):
                msg_time = created_at

            # If string → parse safely
            else:
                try:
                    msg_time = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
                except Exception:
                    # fallback for legacy format
                    try:
                        msg_time = datetime.strptime(created_at, "%Y-%m-%d %H:%M:%S")
                    except Exception:
                        continue  # skip bad timestamps

            if msg_time.date() == today:
                today_msgs += 1

        # Top active users (last 100 messages)
        user_activity = {}
        for msg in history[-100:]:
            user_id = msg.get("user_id")
            if not user_id:
                continue
            user_activity[user_id] = user_activity.get(user_id, 0) + 1

        top_users = sorted(user_activity.items(), key=lambda x: x[1], reverse=True)[:5]

        top_users_text = ""
        for i, (user_id, count) in enumerate(top_users, 1):
            try:
                user = await resolve_user(bot, chat_id, user_id)
                top_users_text += f"{i}. {user['mention']}: {count} messages\n"
            except Exception:
                top_users_text += f"{i}. User {user_id}: {count} messages\n"

        stats = (
            f"📈 *Group Statistics*\n"
            f"👥 *Membership*\n"
            f"• *Total Members:* {active_members}\n"
            f"• *Admins:* {admins}\n"
            f"• *Banned:* {len(bans)}\n"
            f"• *Warned:* {len(warnings)}\n"
            f"💬 *Activity*\n"
            f"• *Messages Today:* {today_msgs}\n"
            f"• *Total Messages:* {len(history)}\n"
            f"🏆 *Top Active Users (Last 100 msgs)*\n"
            f"{top_users_text or 'No activity data available'}"
        )
        return stats

    except Exception as e:
        logger.error(f"Error generating stats: {e}", exc_info=True)
        return "❌ Failed to retrieve statistics. Please try again later."

# Helper function to get back keyboard
def get_back_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Back", callback_data="settings:main")]
    ])

# Fix the advanced settings navigation
# 3. Update the advanced settings navigation to use proper callbacks
@router.callback_query(F.data.startswith("settings:"))
async def settings_navigation(cb: CallbackQuery):
    """Navigate settings menus"""
    await cb.answer()
    section = cb.data.split(":", 1)[1]
    try:
        group_data = await get_group_config(cb.message.chat.id)
        if not group_data:
            await cb.message.edit_text("❌ Group config not found", reply_markup=get_back_keyboard())
            return
            
        group = GroupConfig(**group_data)
        
        if section == "advanced":
            # Get current settings status
            welcome_msg = await get_welcome(cb.message.chat.id) or group.welcome_msg
            rules = await get_rules(cb.message.chat.id) or group.rules
            log_channel_id = group.log_channel_id
            blacklist = group.blacklist or []
            
            welcome_status = "✅ Set" if welcome_msg else "❌ Not set"
            rules_status = f"✅ {len(rules)} rules" if rules else "❌ Not set"
            log_status = "✅ Configured" if log_channel_id else "❌ Not set"
            blacklist_status = f"✅ {len(blacklist)} items" if blacklist else "❌ Empty"
            
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(text=f"👋 Welcome ({welcome_status})", callback_data="advanced:welcome"),
                    InlineKeyboardButton(text=f"📜 Rules ({rules_status})", callback_data="advanced:rules")
                ],
                [
                    InlineKeyboardButton(text=f"📲 Log Channel ({log_status})", callback_data="advanced:logchannel"),
                    InlineKeyboardButton(text=f"🚫 Blacklist ({blacklist_status})", callback_data="advanced:blacklist")
                ],
                [
                    InlineKeyboardButton(text="⬅️ Back", callback_data="settings:main"),
                    InlineKeyboardButton(text="❌ Close", callback_data="close")
                ]
            ])
            
            await cb.message.edit_text(
                "⚙️ *Advanced Settings*\nConfigure additional group features:",
                reply_markup=keyboard,
                parse_mode="Markdown"
            )
            
        elif section == "main":
            # Return to main settings
            await cmd_settings_edit(cb.message)
            
    except Exception as e:
        logger.error(f"Error in settings navigation: {e}", exc_info=True)
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ Close", callback_data="close")]
        ])
        await cb.message.edit_text(
            f"❌ Error loading settings: {str(e)}",
            reply_markup=keyboard,
            parse_mode="Markdown"
        )


# New function to edit the settings message instead of sending a new one
async def cmd_settings_edit(msg: Message):
    """Edit the existing message with comprehensive group settings menu"""
    try:
        # Ensure group exists in database
        await ensure_group_initialized(msg.chat.id, msg.chat.title or "Unknown Group")
        # Get group config
        group_data = await get_group_config(msg.chat.id)
        if not group_data:
            await msg.edit_text("❌ Failed to load group configuration. Please try again.", parse_mode="Markdown")
            return
        group = GroupConfig(**group_data)
        
        # Get admin count from database
        admin_members = await get_admin_members(msg.chat.id)
        admin_count = len(admin_members)
        
        # Build settings keyboard with current statuses
        stickers = "🔒" if group.block_stickers else "✅"
        gifs = "🔒" if group.block_gifs else "✅"
        voice = "🔒" if group.block_voice else "✅"
        links = "🔒" if group.block_links else "✅"
        night = "🌙 ON" if group.night_mode_enabled else "🌑 OFF"
        automod = "🛡️ ON" if group.anti_spam.enabled else "🛡️ OFF"
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text=f"{stickers} Stickers", callback_data="toggle:block_stickers"),
                InlineKeyboardButton(text=f"{gifs} GIFs", callback_data="toggle:block_gifs")
            ],
            [
                InlineKeyboardButton(text=f"{voice} Voice", callback_data="toggle:block_voice"),
                InlineKeyboardButton(text=f"{links} Links", callback_data="toggle:block_links")
            ],
            [
                InlineKeyboardButton(text=f"🌙 Night Mode ({night})", callback_data="toggle:night_mode_enabled"),
                InlineKeyboardButton(text=f"🛡️ Auto-Mod ({automod})", callback_data="toggle:anti_spam_enabled")
            ],
            [
                InlineKeyboardButton(text="🧹 Purge Messages", callback_data="cmd:purge"),
                InlineKeyboardButton(text="📊 Statistics", callback_data="cmd:stats")
            ],
            [
                InlineKeyboardButton(text="🐢 Slow Mode", callback_data="cmd:slowmode"),
                InlineKeyboardButton(text="🔍 Scan Messages", callback_data="cmd:scan")
            ],
            [
                InlineKeyboardButton(text="⚙️ Advanced", callback_data="settings:advanced"),
                InlineKeyboardButton(text="❌ Close", callback_data="close")
            ]
        ])
        
        response = (
            f"⚙️ *Group Settings* `{msg.chat.title}`\n"
            f"• *Chat ID:* `{msg.chat.id}`\n"
            f"• *Members:* {group.member_count or 'N/A'}\n"
            f"• *Admins:* {admin_count}\n"
            f"• *Created:* {group.created_at.strftime('%Y-%m-%d') if group.created_at else 'N/A'}"
        )
        await msg.edit_text(response, reply_markup=keyboard, parse_mode="Markdown")
        await log_admin_action(msg.chat.id, msg.from_user.id, "VIEW_SETTINGS", reason="Viewed group settings")
    except Exception as e:
        logger.error(f"Error updating settings menu: {e}", exc_info=True)
        await msg.edit_text("❌ An error occurred while loading settings. Please try again.", parse_mode="Markdown")

# Fix the toggle_setting function to use edit instead of send new message
@router.callback_query(F.data.startswith("toggle:"))
async def toggle_setting(cb: CallbackQuery):
    """Toggle a specific setting and update the menu"""
    await cb.answer()
    field = cb.data.split(":", 1)[1]
    valid_fields = [
        "block_stickers", "block_gifs", "block_voice", "block_links",
        "night_mode_enabled", "anti_spam_enabled"
    ]
    if field not in valid_fields:
        await cb.answer("❌ Invalid setting", show_alert=True)
        return
        
    try:
        group_data = await get_group_config(cb.message.chat.id)
        if not group_data:
            await cb.answer("❌ Group config not found", show_alert=True)
            return
            
        group = GroupConfig(**group_data)
        current = getattr(group, field)
        setattr(group, field, not current)
        
        # Special handling for anti_spam_enabled
        if field == "anti_spam_enabled":
            if not hasattr(group, "anti_spam"):
                group.anti_spam = AntiSpamConfig()
            group.anti_spam.enabled = not current
            
        await update_group_config(cb.message.chat.id, group)
        
        # Prepare status message
        field_name = field.replace("_", " ").title()
        status = "enabled" if not current else "disabled"
        
        # Refresh settings menu by editing the existing message
        await cmd_settings_edit(cb.message)
        
        await log_admin_action(cb.message.chat.id, cb.from_user.id, "TOGGLE_SETTING", reason=f"{field} {status}")
    except Exception as e:
        logger.error(f"Error toggling setting {field}: {e}", exc_info=True)
        await cb.answer("❌ Error updating setting", show_alert=True)


@router.callback_query(F.data.startswith("settings:"))
async def settings_navigation(cb: CallbackQuery):
    """Navigate settings menus"""
    section = cb.data.split(":", 1)[1]
    
    if section == "advanced":
        try:
            group_data = await get_group_config(cb.message.chat.id)
            if not group_data:
                await cb.answer("❌ Group config not found", show_alert=True)
                return
            
            group = GroupConfig(**group_data)
            
            welcome_status = "✅ Set" if group.welcome_msg else "❌ Not set"
            rules_status = "✅ Set" if group.rules else "❌ Not set"
            log_status = "✅ Configured" if group.log_channel_id else "❌ Not set"
            
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(text=f"👋 Welcome ({welcome_status})", callback_data="noop"),
                    InlineKeyboardButton(text=f"📜 Rules ({rules_status})", callback_data="noop")
                ],
                [
                    InlineKeyboardButton(text=f"📲 Log Channel ({log_status})", callback_data="noop"),
                    InlineKeyboardButton(text="🚫 Blacklist", callback_data="noop")
                ],
                [
                    InlineKeyboardButton(text="⬅️ Back", callback_data="settings:main"),
                    InlineKeyboardButton(text="❌ Close", callback_data="close")
                ]
            ])
            
            await cb.message.edit_text(
                "⚙️ *Advanced Settings*\n\nConfigure additional group features:",
                reply_markup=keyboard,
                parse_mode="Markdown"
            )
            await cb.answer()
        
        except Exception as e:
            logger.error(f"Error in advanced settings: {e}", exc_info=True)
            await cb.answer("❌ Error loading advanced settings", show_alert=True)
    
    elif section == "main":
        await cmd_settings(cb.message)
        await cb.answer()


# 2. Add proper callback handlers for advanced settings features
@router.callback_query(F.data.startswith("advanced:"))
async def advanced_settings_handler(cb: CallbackQuery):
    """Handle advanced settings buttons"""
    await cb.answer()
    action = cb.data.split(":", 1)[1]
    
    try:
        group_data = await get_group_config(cb.message.chat.id)
        if not group_data:
            await cb.message.edit_text("❌ Group config not found", reply_markup=get_back_keyboard())
            return
            
        group = GroupConfig(**group_data)
        
        if action == "welcome":
            # Show welcome message settings
            welcome_msg = await get_welcome(cb.message.chat.id) or group.welcome_msg
            status = "✅ Set" if welcome_msg else "❌ Not set"
            text = f"👋 *Welcome Message Settings*\n\n"
            if welcome_msg:
                text += f"Current message:\n{html.escape(welcome_msg[:200] + '...' if len(welcome_msg) > 200 else welcome_msg)}\n\n"
            text += "💡 *Placeholders:* `{name}`, `{username}`, `{group}`, `{count}`\n\n"
            text += "ℹ️ Use `/setwelcome` command to update the welcome message."
            
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Back", callback_data="settings:advanced")]
            ])
            await cb.message.edit_text(text, reply_markup=keyboard, parse_mode="Markdown")
            
        elif action == "rules":
            # Show rules settings
            rules = await get_rules(cb.message.chat.id) or group.rules
            status = f"✅ {len(rules)} rules" if rules else "❌ Not set"
            text = f"📜 *Rules Settings*\n\n"
            if rules:
                formatted_rules = "\n".join(f"{i}. {html.escape(r['text'] if isinstance(r, dict) else r.text)}" 
                                          for i, r in enumerate(rules, 1))
                text += f"Current rules:\n{formatted_rules}\n\n"
            text += "ℹ️ Use `/setrules` command to update the rules."
            
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Back", callback_data="settings:advanced")]
            ])
            await cb.message.edit_text(text, reply_markup=keyboard, parse_mode="Markdown")
            
        elif action == "logchannel":
            # Show log channel settings
            log_channel_id = group.log_channel_id
            status = "✅ Configured" if log_channel_id else "❌ Not set"
            
            text = f"📲 *Log Channel Settings*\n\n"
            if log_channel_id:
                try:
                    chat = await cb.bot.get_chat(log_channel_id)
                    channel_info = f"Current channel: {html.escape(chat.title)}\nID: `{log_channel_id}`\n\n"
                except Exception:
                    channel_info = f"Current channel ID: `{log_channel_id}`\n⚠️ Channel might be inaccessible\n\n"
                text += channel_info
            text += "ℹ️ Use `/setlogchannel` command to set or update the log channel."
            
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Back", callback_data="settings:advanced")]
            ])
            await cb.message.edit_text(text, reply_markup=keyboard, parse_mode="Markdown")
            
        elif action == "blacklist":
            # Show blacklist settings
            blacklist = group.blacklist or []
            status = f"✅ {len(blacklist)} items" if blacklist else "❌ Empty"
            
            text = f"🚫 *Blacklist Settings*\n\n"
            if blacklist:
                items_text = "\n".join(f"• `{item}`" for item in blacklist[:10])
                more_text = f"\n... and {len(blacklist) - 10} more items" if len(blacklist) > 10 else ""
                text += f"Current blacklist:\n{items_text}{more_text}\n\n"
            text += "ℹ️ Use `/addblacklist` command to add items to blacklist."
            
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Back", callback_data="settings:advanced")]
            ])
            await cb.message.edit_text(text, reply_markup=keyboard, parse_mode="Markdown")
            
        await log_admin_action(cb.message.chat.id, cb.from_user.id, f"VIEW_{action.upper()}", reason=f"Viewed {action} settings")
        
    except Exception as e:
        logger.error(f"Error in advanced settings handler for {action}: {e}", exc_info=True)
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Back", callback_data="settings:advanced")]
        ])
        await cb.message.edit_text(
            f"❌ Error loading {action} settings: {str(e)}",
            reply_markup=keyboard,
            parse_mode="Markdown"
        )
# ==================== EXPORT ====================

__all__ = ["router"]