# # # # src/utils/admin_utils.py
# # # from aiogram.types import Message
# # # from aiogram.exceptions import TelegramAPIError
# # # from functools import wraps
# # # from typing import Callable, Any, Optional
# # # import logging
# # # from datetime import datetime, timezone

# # # logger = logging.getLogger(__name__)

# # # async def is_admin(msg: Message) -> bool:
# # #     """
# # #     Checks if a user is an admin in the current chat.
# # #     Also updates admin status in database for tracking.
# # #     """
# # #     if not msg.from_user or not msg.chat:
# # #         logger.warning("No user or chat in message")
# # #         return False
    
# # #     try:
# # #         # For private chats, always consider user as admin
# # #         if msg.chat.type == "private":
# # #             logger.debug(f"Private chat - granting admin access to user {msg.from_user.id}")
# # #             return True
        
# # #         # Check if bot itself has admin permissions first
# # #         try:
# # #             bot_member = await msg.chat.get_member(msg.bot.id)
# # #             if bot_member.status not in ("administrator", "creator"):
# # #                 logger.warning(f"Bot is not admin in chat {msg.chat.id}. Cannot check admin status.")
# # #                 await msg.reply("⚠️ I need to be an admin in this group to check permissions!", parse_mode="Markdown")
# # #                 return False
# # #         except TelegramAPIError as e:
# # #             if "not enough rights" in str(e).lower() or "bot was kicked" in str(e).lower():
# # #                 logger.error(f"Bot lacks permissions in chat {msg.chat.id} - cannot check admin status")
# # #                 return False
# # #             raise
        
# # #         # Get admins list
# # #         admins = await msg.chat.get_administrators()
# # #         admin_ids = [a.user.id for a in admins]
# # #         is_admin = msg.from_user.id in admin_ids
        
# # #         logger.debug(
# # #             f"Admin check for user {msg.from_user.id} in chat {msg.chat.id}: "
# # #             f"{'✅ ADMIN' if is_admin else '❌ NOT ADMIN'} "
# # #             f"(Admin IDs: {admin_ids})"
# # #         )
        
# # #         # Update admin status in database
# # #         try:
# # #             from src.handlers.events import update_admin_status
# # #             await update_admin_status(msg.chat.id, msg.from_user.id, is_admin, msg.bot)
# # #         except Exception as e:
# # #             logger.debug(f"Could not update admin status in database: {e}")
        
# # #         return is_admin
# # #     except TelegramAPIError as e:
# # #         error_text = str(e).lower()
# # #         if "chat not found" in error_text or "chat does not exist" in error_text:
# # #             logger.error(f"Chat {msg.chat.id} not found or bot was removed")
# # #             return False
# # #         logger.exception(f"Telegram API error in is_admin: {e}")
# # #         return False
# # #     except Exception as e:
# # #         logger.exception(f"Unexpected error in is_admin: {e}")
# # #         return False

# # # def requires_admin(error_message: str = "⚠️ Only admins can use this command!") -> Callable:
# # #     """
# # #     Decorator that checks if the user is an admin before executing the command.
# # #     Handles command objects and messages correctly.
# # #     """
# # #     def decorator(func: Callable) -> Callable:
# # #         @wraps(func)
# # #         async def wrapper(*args, **kwargs):
# # #             # Find the Message object in args or kwargs
# # #             msg: Optional[Message] = None
            
# # #             # Check args for Message
# # #             for arg in args:
# # #                 if isinstance(arg, Message):
# # #                     msg = arg
# # #                     break
            
# # #             # Check kwargs for Message
# # #             if msg is None:
# # #                 for key, value in kwargs.items():
# # #                     if isinstance(value, Message):
# # #                         msg = value
# # #                         break
            
# # #             # If we couldn't find a message, proceed anyway
# # #             if msg is None:
# # #                 logger.warning(f"Could not find Message object in args/kwargs for {func.__name__}")
# # #                 return await func(*args, **kwargs)
            
# # #             # Check admin status with detailed logging
# # #             logger.debug(f"Checking admin status for user {msg.from_user.id} in chat {msg.chat.id}")
# # #             admin_status = await is_admin(msg)
# # #             logger.debug(f"Admin check result: {admin_status}")
            
# # #             if not admin_status:
# # #                 try:
# # #                     # Send error message
# # #                     error_reply = await msg.reply(error_message, parse_mode="Markdown")
# # #                     # Auto-delete error message after 5 seconds
# # #                     await asyncio.sleep(5)
# # #                     await error_reply.delete()
# # #                 except Exception as e:
# # #                     logger.warning(f"Failed to send admin error reply: {e}")
# # #                     # Try to send in private as fallback
# # #                     try:
# # #                         await msg.bot.send_message(
# # #                             msg.from_user.id, 
# # #                             error_message, 
# # #                             parse_mode="Markdown"
# # #                         )
# # #                     except Exception as private_e:
# # #                         logger.debug(f"Failed to send private message: {private_e}")
# # #                 return None
            
# # #             # Execute the command with error handling
# # #             try:
# # #                 logger.info(f"Executing admin command {func.__name__} for user {msg.from_user.id}")
# # #                 return await func(*args, **kwargs)
# # #             except TelegramAPIError as e:
# # #                 logger.error(f"Telegram API error in admin command {func.__name__}: {e}", exc_info=True)
# # #                 try:
# # #                     await msg.reply("❌ Telegram API error occurred. Please try again.", parse_mode="Markdown")
# # #                 except:
# # #                     pass
# # #                 raise
# # #             except Exception as e:
# # #                 logger.error(f"Error in admin command {func.__name__}: {e}", exc_info=True)
# # #                 try:
# # #                     await msg.reply("❌ An error occurred while processing your command.", parse_mode="Markdown")
# # #                 except:
# # #                     pass
# # #                 raise
# # #         return wrapper
# # #     return decorator


# # import asyncio
# # import logging
# # from functools import wraps
# # from typing import Callable, Optional, Any

# # from aiogram.types import Message, CallbackQuery
# # from aiogram.methods import GetChatMember
# # from aiogram.exceptions import TelegramAPIError

# # logger = logging.getLogger(__name__)

# # async def is_admin(msg: Message) -> bool:
# #     """
# #     Checks if a user is an admin in the current chat.
# #     Also updates admin status in database for tracking.
# #     """
# #     if not msg.from_user or not msg.chat:
# #         logger.warning("No user or chat in message")
# #         return False
    
# #     try:
# #         # For private chats, always consider user as admin
# #         if msg.chat.type == "private":
# #             logger.debug(f"Private chat - granting admin access to user {msg.from_user.id}")
# #             return True
        
# #         # Check if bot itself has admin permissions first
# #         try:
# #             bot_member = await msg.chat.get_member(msg.bot.id)
# #             if bot_member.status not in ("administrator", "creator"):
# #                 logger.warning(f"Bot is not admin in chat {msg.chat.id}. Cannot check admin status.")
# #                 await msg.reply("⚠️ I need to be an admin in this group to check permissions!", parse_mode="Markdown")
# #                 return False
# #         except TelegramAPIError as e:
# #             if "not enough rights" in str(e).lower() or "bot was kicked" in str(e).lower():
# #                 logger.error(f"Bot lacks permissions in chat {msg.chat.id} - cannot check admin status")
# #                 return False
# #             raise
        
# #         # Get admins list
# #         admins = await msg.chat.get_administrators()
# #         admin_ids = [a.user.id for a in admins]
# #         is_admin = msg.from_user.id in admin_ids
        
# #         logger.debug(
# #             f"Admin check for user {msg.from_user.id} in chat {msg.chat.id}: "
# #             f"{'✅ ADMIN' if is_admin else '❌ NOT ADMIN'} "
# #             f"(Admin IDs: {admin_ids})"
# #         )
        
# #         # Update admin status in database
# #         try:
# #             from src.handlers.events import update_admin_status
# #             await update_admin_status(msg.chat.id, msg.from_user.id, is_admin, msg.bot)
# #         except Exception as e:
# #             logger.debug(f"Could not update admin status in database: {e}")
        
# #         return is_admin
# #     except TelegramAPIError as e:
# #         error_text = str(e).lower()
# #         if "chat not found" in error_text or "chat does not exist" in error_text:
# #             logger.error(f"Chat {msg.chat.id} not found or bot was removed")
# #             return False
# #         logger.exception(f"Telegram API error in is_admin: {e}")
# #         return False
# #     except Exception as e:
# #         logger.exception(f"Unexpected error in is_admin: {e}")
# #         return False

# # async def is_admin_fallback(msg: Message) -> bool:
# #     """
# #     Fallback admin check using bot.get_chat_member.
# #     Returns True if the user is chat admin (administrator or creator).
# #     """
# #     try:
# #         # Ensure we have a message and bot
# #         bot = msg.bot
# #         chat_id = msg.chat.id
# #         user_id = msg.from_user.id
# #         res = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
# #         status = getattr(res, "status", None)
# #         # status can be "creator" or "administrator"
# #         is_admin = status in ("creator", "administrator")
# #         logger.debug("Fallback is_admin: user=%s chat=%s status=%s => %s",
# #                      user_id, chat_id, status, is_admin)
# #         return is_admin
# #     except Exception as e:
# #         logger.exception("Failed fallback admin check: %s", e)
# #         return False

# # # def requires_admin(error_message: str = "⚠️ Only admins can use this command!") -> Callable:
# # #     """
# # #     Robust decorator checking if the user is an admin before executing the handler.
# # #     Works for functions/methods that receive aiogram.types.Message or CallbackQuery.
# # #     If a module-level `is_admin` coroutine exists and accepts a Message, keep using it;
# # #     otherwise it falls back to `is_admin_fallback`.
# # #     """
# # #     def decorator(func: Callable) -> Callable:
# # #         @wraps(func)
# # #         async def wrapper(*args, **kwargs):
# # #             # Try to find a Message or CallbackQuery from args/kwargs
# # #             msg: Optional[Message] = None
# # #             cb: Optional[CallbackQuery] = None

# # #             # Search positional args (skip first arg if it's a bound method 'self')
# # #             for a in args:
# # #                 if isinstance(a, Message):
# # #                     msg = a
# # #                     break
# # #                 if isinstance(a, CallbackQuery):
# # #                     cb = a
# # #                     break

# # #             # Search kwargs
# # #             if msg is None and cb is None:
# # #                 for v in kwargs.values():
# # #                     if isinstance(v, Message):
# # #                         msg = v
# # #                         break
# # #                     if isinstance(v, CallbackQuery):
# # #                         cb = v
# # #                         break

# # #             # If we got a CallbackQuery, prefer the contained message for chat/user
# # #             if cb is not None and msg is None:
# # #                 # CallbackQuery may have from_user and message
# # #                 if cb.message:
# # #                     msg = cb.message
# # #                 else:
# # #                     # construct minimal message-like object wrapper (rare)
# # #                     class _Temp:
# # #                         bot = cb.bot
# # #                         chat = type("C", (), {"id": getattr(cb, "message", None)})
# # #                         from_user = cb.from_user
# # #                     msg = _Temp()  # type: ignore

# # #             if msg is None:
# # #                 # Could not find a Message — log and execute the function (or deny)
# # #                 logger.warning("requires_admin: could not find Message/CallbackQuery in args for %s. "
# # #                                "Allowing execution.", func.__name__)
# # #                 return await func(*args, **kwargs)

# # #             # Attempt to use project is_admin() if available, otherwise fallback
# # #             admin_status: bool = False
# # #             try:
# # #                 # If your project defines is_admin(msg) coroutine, keep using it.
# # #                 # If it doesn't exist or errors, fallback to get_chat_member
# # #                 from src.utils.admin_utils import is_admin as project_is_admin  # adjust path if needed
# # #                 try:
# # #                     admin_status = await project_is_admin(msg)
# # #                 except Exception as e:
# # #                     logger.exception("project is_admin raised error, falling back: %s", e)
# # #                     admin_status = await is_admin_fallback(msg)
# # #             except Exception:
# # #                 # project_is_admin not found — use fallback
# # #                 admin_status = await is_admin_fallback(msg)

# # #             logger.debug("Admin check for user=%s chat=%s => %s",
# # #                          getattr(msg.from_user, "id", None),
# # #                          getattr(msg.chat, "id", None),
# # #                          admin_status)

# # #             if not admin_status:
# # #                 # Try to reply and auto-delete the reply after 5s, if possible
# # #                 try:
# # #                     error_reply = await msg.reply(error_message, parse_mode="Markdown")
# # #                     await asyncio.sleep(5)
# # #                     await error_reply.delete()
# # #                 except Exception as e:
# # #                     logger.debug("Failed to send/delete admin error reply: %s", e)
# # #                     # fallback: try sending a private message
# # #                     try:
# # #                         await msg.bot.send_message(msg.from_user.id, error_message, parse_mode="Markdown")
# # #                     except Exception as e2:
# # #                         logger.debug("Failed to send private admin error message: %s", e2)
# # #                 return None

# # #             # OK: user is admin — call the handler
# # #             try:
# # #                 logger.info("Executing admin command %s for user %s", func.__name__, msg.from_user.id)
# # #                 return await func(*args, **kwargs)
# # #             except TelegramAPIError as e:
# # #                 logger.exception("Telegram API error in admin command %s: %s", func.__name__, e)
# # #                 try:
# # #                     await msg.reply("❌ Telegram API error occurred. Please try again.", parse_mode="Markdown")
# # #                 except Exception:
# # #                     pass
# # #                 raise
# # #             except Exception as e:
# # #                 logger.exception("Error in admin command %s: %s", func.__name__, e)
# # #                 try:
# # #                     await msg.reply("❌ An error occurred while processing your command.", parse_mode="Markdown")
# # #                 except Exception:
# # #                     pass
# # #                 raise

# # #         return wrapper
# # #     return decorator

# # # def requires_admin(error_message: str = "⚠️ Only admins can use this command!"):
# # #     print("it's requires_admin")
# # #     def decorator(func):
# # #         @wraps(func)
# # #         async def wrapper(*args, **kwargs):
# # #             msg = None
# # #             cb = None

# # #             # Find Message / CallbackQuery
# # #             for a in args:
# # #                 if isinstance(a, Message):
# # #                     msg = a
# # #                     break
# # #                 if isinstance(a, CallbackQuery):
# # #                     cb = a
# # #                     msg = a.message
# # #                     break

# # #             for v in kwargs.values():
# # #                 if isinstance(v, Message):
# # #                     msg = v
# # #                     break
# # #                 if isinstance(v, CallbackQuery):
# # #                     cb = v
# # #                     msg = v.message
# # #                     break

# # #             if msg is None:
# # #                 logger.warning(f"[requires_admin] Could not find message for {func.__name__}")
# # #                 return

# # #             # RUN your real is_admin()
# # #             admin_status = await is_admin(msg)

# # #             if not admin_status:
# # #                 try:
# # #                     r = await msg.reply(error_message)
# # #                     await asyncio.sleep(5)
# # #                     await r.delete()
# # #                 except:
# # #                     pass
# # #                 return

# # #             # Execute command
# # #             return await func(*args, **kwargs)

# # #         return wrapper
# # #     return decorator


# # from aiogram.types import Message
# # from functools import wraps
# # import asyncio
# # import logging
# # logger = logging.getLogger(__name__)

# # def requires_admin(error_message: str = "⚠️ Only admins can use this command!"):
# #     """
# #     Aiogram v3 safe admin decorator with fixed parameter naming
# #     """
# #     def decorator(original_handler):
# #         @wraps(original_handler)
# #         async def wrapper(msg: Message, *args, **kwargs):
# #             # Remove potential conflicting 'handler' parameter from kwargs
# #             kwargs.pop('handler', None)
            
# #             # Check if user is admin
# #             from src.utils.admin_utils import is_admin
# #             if not await is_admin(msg):
# #                 try:
# #                     r = await msg.reply(error_message)
# #                     await asyncio.sleep(5)
# #                     await r.delete()
# #                 except Exception as e:
# #                     logger.debug(f"Failed to send/delete admin message: {e}")
# #                 return
# #             # User is admin, call original handler
# #             return await original_handler(msg, *args, **kwargs)
# #         return wrapper
# #     return decorator





# import asyncio
# import logging
# from functools import wraps
# from typing import Callable, Optional
# from aiogram import Bot
# from aiogram.types import Message, CallbackQuery
# from aiogram.exceptions import TelegramAPIError

# logger = logging.getLogger(__name__)

# async def is_admin(msg: Message, bot: Optional[Bot] = None) -> bool:
#     """
#     Checks if a user is an admin in the current chat.
#     Also updates admin status in database for tracking.
#     """
#     if not msg.from_user or not msg.chat:
#         logger.warning("No user or chat in message")
#         return False
    
#     try:
#         # For private chats, always consider user as admin
#         if msg.chat.type == "private":
#             logger.debug(f"Private chat - granting admin access to user {msg.from_user.id}")
#             return True
        
#         # Use provided bot instance or message bot
#         bot_instance = bot or msg.bot
        
#         # Check if bot itself has admin permissions first
#         try:
#             bot_member = await bot_instance.get_chat_member(msg.chat.id, bot_instance.id)
#             if bot_member.status not in ("administrator", "creator"):
#                 logger.warning(f"Bot is not admin in chat {msg.chat.id}. Cannot check admin status.")
#                 await msg.reply("⚠️ I need to be an admin in this group to check permissions!", parse_mode="Markdown")
#                 return False
#         except TelegramAPIError as e:
#             error_text = str(e).lower()
#             if "not enough rights" in error_text or "bot was kicked" in error_text:
#                 logger.error(f"Bot lacks permissions in chat {msg.chat.id} - cannot check admin status")
#                 return False
#             raise
        
#         # Get admins list
#         admins = await bot_instance.get_chat_administrators(msg.chat.id)
#         admin_ids = [a.user.id for a in admins]
#         is_admin = msg.from_user.id in admin_ids
        
#         logger.debug(
#             f"Admin check for user {msg.from_user.id} in chat {msg.chat.id}: "
#             f"{'✅ ADMIN' if is_admin else '❌ NOT ADMIN'} "
#             f"(Admin IDs: {admin_ids})"
#         )
        
#         # Update admin status in database
#         try:
#             from src.handlers.events import update_admin_status
#             await update_admin_status(msg.chat.id, msg.from_user.id, is_admin, bot_instance)
#         except Exception as e:
#             logger.debug(f"Could not update admin status in database: {e}")
            
#         return is_admin
#     except TelegramAPIError as e:
#         error_text = str(e).lower()
#         if "chat not found" in error_text or "chat does not exist" in error_text:
#             logger.error(f"Chat {msg.chat.id} not found or bot was removed")
#             return False
#         logger.exception(f"Telegram API error in is_admin: {e}")
#         return False
#     except Exception as e:
#         logger.exception(f"Unexpected error in is_admin: {e}")
#         return False

# def requires_admin(error_message: str = "⚠️ Only admins can use this command!"):
#     """
#     Aiogram v3 safe admin decorator that handles parameter conflicts correctly
#     """
#     def decorator(handler_func):
#         @wraps(handler_func)
#         async def wrapper(event, *args, **kwargs):
#             # Extract Message or CallbackQuery from event
#             msg = None
#             if hasattr(event, 'message') and event.message:
#                 msg = event.message
#             elif hasattr(event, 'callback_query') and event.callback_query:
#                 msg = event.callback_query.message
#             elif isinstance(event, Message):
#                 msg = event
                
#             if not msg:
#                 logger.warning(f"Could not extract message from event in {handler_func.__name__}")
#                 return await handler_func(event, *args, **kwargs)
                
#             # Get bot instance
#             bot = kwargs.get('bot') or (args[0].bot if args and hasattr(args[0], 'bot') else None)
#             if not bot:
#                 bot = msg.bot
                
#             # Check admin status
#             if not await is_admin(msg, bot):
#                 try:
#                     error_reply = await msg.reply(error_message, parse_mode="Markdown")
#                     await asyncio.sleep(5)
#                     await error_reply.delete()
#                 except Exception as e:
#                     logger.debug(f"Failed to send/delete admin error message: {e}")
#                 return None
                
#             # Call original handler with proper arguments
#             return await handler_func(event, *args, **kwargs)
            
#         return wrapper
#     return decorator
import asyncio
import logging
from functools import wraps
from typing import Callable, Optional, Any
from aiogram.types import Message, Update
from aiogram.exceptions import TelegramAPIError

logger = logging.getLogger(__name__)

async def is_admin(msg: Message) -> bool:
    """
    Checks if a user is an admin in the current chat.
    Also updates admin status in database for tracking.
    """
    if not msg.from_user or not msg.chat:
        logger.warning("No user or chat in message")
        return False
    
    try:
        # For private chats, always consider user as admin
        if msg.chat.type == "private":
            logger.debug(f"Private chat - granting admin access to user {msg.from_user.id}")
            return True
            
        # Check if bot itself has admin permissions first
        try:
            bot_member = await msg.chat.get_member(msg.bot.id)
            if bot_member.status not in ("administrator", "creator"):
                logger.warning(f"Bot is not admin in chat {msg.chat.id}. Cannot check admin status.")
                await msg.reply("⚠️ I need to be an admin in this group to check permissions!", parse_mode="HTML")
                return False
        except TelegramAPIError as e:
            error_text = str(e).lower()
            if "not enough rights" in error_text or "bot was kicked" in error_text:
                logger.error(f"Bot lacks permissions in chat {msg.chat.id} - cannot check admin status")
                return False
            raise
            
        # Get admins list
        admins = await msg.chat.get_administrators()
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
            await update_admin_status(msg.chat.id, msg.from_user.id, is_admin, msg.bot)
        except Exception as e:
            logger.debug(f"Could not update admin status in database: {e}")
            
        return is_admin
    except TelegramAPIError as e:
        error_text = str(e).lower()
        if "chat not found" in error_text or "chat does not exist" in error_text:
            logger.error(f"Chat {msg.chat.id} not found or bot was removed")
            return False
        logger.exception(f"Telegram API error in is_admin: {e}")
        return False
    except Exception as e:
        logger.exception(f"Unexpected error in is_admin: {e}")
        return False

def requires_admin(error_message: str = "⚠️ Only admins can use this command!"):
    """
    Aiogram v3 compatible admin decorator that properly handles handler signatures
    """
    def decorator(handler_func):
        @wraps(handler_func)
        async def wrapper(event: Update, **data):
            # Extract Message object from the Update
            msg = None
            if event.message:
                msg = event.message
            elif event.callback_query and event.callback_query.message:
                msg = event.callback_query.message
            
            if not msg:
                logger.warning(f"Could not extract message from update in {handler_func.__name__}")
                # Still call the handler but let it handle the error
                return await handler_func(event, **data)
            
            # Get bot instance
            bot = data.get('bot') or (hasattr(msg, 'bot') and msg.bot)
            if not bot:
                logger.error("No bot instance available in handler data")
                return await handler_func(event, **data)
            
            # Update data with the message for the underlying handler
            data['message'] = msg
            
            # Check admin status
            if not await is_admin(msg):
                try:
                    error_reply = await msg.answer(error_message, parse_mode="HTML")
                    await asyncio.sleep(5)
                    await error_reply.delete()
                except Exception as e:
                    logger.debug(f"Failed to send/delete admin error message: {e}")
                return
            
            # User is admin - call the original handler with proper signature
            return await handler_func(event, **data)
            
        return wrapper
    return decorator