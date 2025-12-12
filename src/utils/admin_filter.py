from aiogram.filters import BaseFilter
from aiogram.types import Message, CallbackQuery, Update
from typing import Union, Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)

class IsAdminFilter(BaseFilter):
    """
    Aiogram v3 filter that checks if a user is an admin before allowing handler execution
    """
    async def __call__(self, event: Union[Message, CallbackQuery, Update], **kwargs) -> bool:
        # Extract message from event
        msg = None
        if isinstance(event, Message):
            msg = event
        elif isinstance(event, CallbackQuery) and event.message:
            msg = event.message
        elif hasattr(event, 'message') and event.message:
            msg = event.message
            
        if not msg or not msg.from_user or not msg.chat:
            logger.warning("Could not extract valid message/user from event")
            return False
        
        # For private chats, always consider user as admin
        if msg.chat.type == "private":
            logger.debug(f"Private chat - granting admin access to user {msg.from_user.id}")
            return True
            
        try:
            bot = msg.bot
            if not bot:
                logger.error("No bot instance available in message")
                return False
                
            # Check if bot has admin permissions first
            bot_member = await bot.get_chat_member(msg.chat.id, bot.id)
            if bot_member.status not in ("administrator", "creator"):
                logger.warning(f"Bot is not admin in chat {msg.chat.id}. Cannot check permissions.")
                return False
                
            # Get admins list
            admins = await bot.get_chat_administrators(msg.chat.id)
            admin_ids = [a.user.id for a in admins]
            is_admin = msg.from_user.id in admin_ids
            
            logger.debug(
                f"Admin check for user {msg.from_user.id} in chat {msg.chat.id}: "
                f"{'✅ ADMIN' if is_admin else '❌ NOT ADMIN'} "
                f"(Admin IDs: {admin_ids})"
            )
            
            # Update admin status in database
            try:
                from src.handlers.events import update_admin_status
                await update_admin_status(msg.chat.id, msg.from_user.id, is_admin, bot)
            except Exception as e:
                logger.debug(f"Could not update admin status in database: {e}")
                
            return is_admin
            
        except Exception as e:
            logger.error(f"Error in admin filter: {e}", exc_info=True)
            return False