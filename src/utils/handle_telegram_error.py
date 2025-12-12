# Add this utility function for better error handling
async def handle_telegram_error(e: TelegramAPIError, msg: Message, action: str):
    """Handle common Telegram API errors with user-friendly messages"""
    error_text = str(e).lower()
    
    if "not enough rights" in error_text:
        return f"❌ I don't have sufficient permissions to {action}. Please make me an admin with appropriate rights."
    elif "user is an administrator" in error_text:
        return f"❌ Cannot {action} an admin user."
    elif "user not found" in error_text or "user_id_invalid" in error_text:
        return f"❌ User not found. They may have left the group or blocked the bot."
    elif "bot was kicked" in error_text or "bot is not a member" in error_text:
        return f"❌ I was removed from this group and cannot perform actions here."
    elif "message to delete not found" in error_text:
        return None  # No need to notify for this error
    else:
        logger.error(f"Unhandled Telegram error for {action}: {e}")
        return f"❌ Error performing {action}: {str(e)}"