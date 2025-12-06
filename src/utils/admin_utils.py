from aiogram.types import Message

async def is_admin(msg: Message) -> bool:
    if not msg.from_user: return False
    try:
        admins = await msg.chat.get_administrators()
        return any(a.user.id == msg.from_user.id for a in admins)
    except:
        return False
