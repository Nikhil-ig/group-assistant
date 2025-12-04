def is_admin(bot, chat_id, user_id):
    """Check if user is admin/creator"""
    try:
        member = bot.get_chat_member(chat_id, user_id)
        return member.status in ['creator', 'administrator']
    except:
        return False