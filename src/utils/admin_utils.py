# src/utils/admin_utils.py
from aiogram.types import Message
from aiogram.exceptions import TelegramAPIError
from functools import wraps
from typing import Callable, Any
import asyncio

async def is_admin(msg: Message) -> bool:
    """Check if the user is an admin in the chat"""
    if not msg.from_user or not msg.chat:
        return False
    
    try:
        # For private chats, the user is considered admin
        if msg.chat.type == "private":
            return True
            
        # Get chat administrators
        admins = await msg.chat.get_administrators()
        return any(a.user.id == msg.from_user.id for a in admins)
    except TelegramAPIError:
        # If we can't get administrators, assume user is not admin
        return False
    except Exception:
        return False

def requires_admin(error_message: str = "⚠️ Only admins can use this command!") -> Callable:
    """
    Decorator that checks if the user is an admin before executing the command.
    If not an admin, sends an error message and returns None.
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Extract the Message object from args
            msg = None
            for arg in args:
                if isinstance(arg, Message):
                    msg = arg
                    break
            
            if not msg:
                # If no message found, just execute the function
                return await func(*args, **kwargs)
            
            # Check if user is admin
            if not await is_admin(msg):
                await msg.answer(error_message, parse_mode="Markdown")
                return None
            
            # Execute the original function
            return await func(*args, **kwargs)
        return wrapper
    return decorator