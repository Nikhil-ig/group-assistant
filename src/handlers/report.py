# src/handlers/report.py

from aiogram import Router
from aiogram.types import Message
from aiogram.filters import Command, CommandObject

from src.services.database import get_group_config

router = Router()

@router.message(Command("report"))
async def cmd_report(msg: Message, command: CommandObject):
    """Report a message to the helpline group"""
    if not msg.reply_to_message:
        await msg.reply("Please reply to the message you want to report.")
        return

    reason = command.args or "No reason provided"
    
    group_config = await get_group_config(msg.chat.id)
    
    if not group_config or not group_config.get("helpline_group_id"):
        await msg.reply("Helpline group is not configured for this chat.")
        return
        
    try:
        # Forward the reported message
        await msg.bot.forward_message(
            chat_id=group_config["helpline_group_id"],
            from_chat_id=msg.chat.id,
            message_id=msg.reply_to_message.message_id
        )
        
        # Send details
        report_text = (
            f"New Report\n"
            f"From Group: {msg.chat.title}\n"
            f"Reporter: {msg.from_user.full_name}\n"
            f"Reason: {reason}"
        )
        await msg.bot.send_message(group_config["helpline_group_id"], report_text)
        
        await msg.reply("Report sent to admins.")
    except Exception as e:
        await msg.reply(f"Failed to send report: {str(e)}")
