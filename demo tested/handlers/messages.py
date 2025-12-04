import re
from time import time
from telegram.ext import MessageHandler, Filters
from utils.helpers import is_admin
from config.settings_manager import load_group_settings

# Global spam tracker (in-memory only)
SPAM_TRACKER = {}

def welcome_new_member(update, context):
    for member in update.message.new_chat_members:
        if member.is_bot:
            continue
        
        chat_id = update.message.chat.id
        settings = load_group_settings(chat_id)
        msg = settings["welcome_msg"].format(user=member.first_name)
        
        try:
            context.bot.send_message(chat_id, msg, parse_mode='HTML')
        except Exception as e:
            print(f"Welcome failed: {e}")

def handle_messages(update, context):
    message = update.message
    if not message or not message.text:
        return
        
    chat_id = message.chat.id
    user_id = message.from_user.id
    text = message.text
    
    settings = load_group_settings(chat_id)
    
    # Handle custom commands
    if text.startswith('/'):
        cmd = text.split()[0][1:].lower()
        if cmd in settings["custom_commands"]:
            message.reply_text(settings["custom_commands"][cmd])
            return
    
    # Delete links if enabled
    if settings["delete_links"] and re.search(r'http[s]?://', text):
        if not is_admin(context.bot, chat_id, user_id):
            try:
                message.delete()
                context.bot.send_message(
                    chat_id, 
                    f"? @{message.from_user.username or message.from_user.first_name}, links aren't allowed!"
                )
                return
            except:
                pass
    
    # Spam protection
    if settings["delete_spam"]:
        now = time()
        if user_id not in SPAM_TRACKER:
            SPAM_TRACKER[user_id] = []
        
        # Clean old messages
        SPAM_TRACKER[user_id] = [t for t in SPAM_TRACKER[user_id] if now - t < 30]
        SPAM_TRACKER[user_id].append(now)
        
        # Check threshold
        if len(SPAM_TRACKER[user_id]) > settings["spam_threshold"]:
            if not is_admin(context.bot, chat_id, user_id):
                try:
                    message.delete()
                    context.bot.send_message(
                        chat_id,
                        f"?? @{message.from_user.username or message.from_user.first_name} "
                        f"please slow down!"
                    )
                    SPAM_TRACKER[user_id] = []
                except:
                    pass

def register_message_handlers(dp):
    dp.add_handler(MessageHandler(Filters.status_update.new_chat_members, welcome_new_member))
    dp.add_handler(MessageHandler(Filters.text, handle_messages))