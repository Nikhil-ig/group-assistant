from aiogram import Router
from aiogram.types import Message
from aiogram.filters import Command, CommandObject
from sqlalchemy import select

from src.services.database import AsyncSessionLocal
from src.models.group import Group

router = Router()

@router.message(Command("report"))
async def cmd_report(msg: Message, command: CommandObject):
    """Report a message to the helpline group"""
    if not msg.reply_to_message:
        await msg.reply("? Please reply to the message you want to report.")
        return

    reason = command.args or "No reason provided"
    
    async with AsyncSessionLocal() as session:
        stmt = select(Group).where(Group.id == msg.chat.id)
        result = await session.execute(stmt)
        group = result.scalar_one_or_none()
        
        if not group or not group.helpline_group_id:
            await msg.reply("? Helpline group is not configured for this chat.")
            return
            
        try:
            # Forward the reported message
            await msg.bot.forward_message(
                chat_id=group.helpline_group_id,
                from_chat_id=msg.chat.id,
                message_id=msg.reply_to_message.message_id
            )
            
            # Send details
            report_text = (
                f"?? *New Report*\n"
                f"From Group: {msg.chat.title}\n"
                f"Reporter: {msg.from_user.mention_html()}\n"
                f"Reason: {reason}\n"
                f"[Link to Message]({msg.reply_to_message.get_url()})"
            )
            await msg.bot.send_message(group.helpline_group_id, report_text, parse_mode="Markdown")
            
            await msg.reply("? Report sent to admins.")
        except Exception as e:
            await msg.reply(f"? Failed to send report: {e}")
