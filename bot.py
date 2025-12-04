import os
import logging
import re
from time import time

# NEW: Load environment variables from .env file
from dotenv import load_dotenv
load_dotenv()  # This loads the .env file automatically

try:
    from telegram.ext import Updater, CommandHandler, MessageHandler, Filters
except ImportError:
    print("? Missing library! Run: pip3 install python-telegram-bot==13.15 python-dotenv")
    exit(1)

# Configure bot settings
logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

# NEW: Get token from .env file (much safer!)
BOT_TOKEN = os.getenv('BOT_TOKEN')
if not BOT_TOKEN:
    print("? ERROR: BOT_TOKEN not found in .env file!")
    print("Please create a .env file with your bot token:")
    print("echo \"BOT_TOKEN=your_token_here\" > .env")
    exit(1)

# In-memory storage (resets when bot restarts)
GROUP_SETTINGS = {}
SPAM_TRACKER = {}

def get_default_settings():
    return {
        "welcome_msg": "?? Welcome {user}! Please read the rules.",
        "delete_links": False,
        "delete_spam": True,
        "spam_threshold": 5,
        "custom_commands": {
            "rules": "1. Be kind\n2. No spam\n3. English only",
            "help": "Use /setwelcome to customize welcome messages\n/rules to see group rules"
        }
    }

def get_group_settings(chat_id):
    if chat_id not in GROUP_SETTINGS:
        GROUP_SETTINGS[chat_id] = get_default_settings()
    return GROUP_SETTINGS[chat_id]

def is_admin(bot, chat_id, user_id):
    try:
        member = bot.get_chat_member(chat_id, user_id)
        return member.status in ['creator', 'administrator']
    except:
        return False

# ===== COMMAND HANDLERS =====

def start(update, context):
    update.message.reply_text(
        "?? Hi! I'm your group assistant.\n"
        "Add me to a group and make me admin to unlock features!"
    )

def setwelcome(update, context):
    chat_id = update.message.chat.id
    user_id = update.message.from_user.id
    
    if update.message.chat.type != 'group':
        update.message.reply_text("? Works only in groups!")
        return
    
    if not is_admin(context.bot, chat_id, user_id):
        update.message.reply_text("? Admins only!")
        return
    
    if not context.args:
        update.message.reply_text(
            "UsageId: /setwelcome Your message here\n"
            "Use {user} to mention new members."
        )
        return
    
    settings = get_group_settings(chat_id)
    settings['welcome_msg'] = " ".join(context.args)
    update.message.reply_text("? Welcome message updated!")

def toggle_links(update, context):
    chat_id = update.message.chat.id
    user_id = update.message.from_user.id
    
    if not is_admin(context.bot, chat_id, user_id):
        update.message.reply_text("? Admins only!")
        return
    
    settings = get_group_settings(chat_id)
    settings['delete_links'] = not settings['delete_links']
    status = "ON" if settings['delete_links'] else "OFF"
    update.message.reply_text(f"?? Link deletion: {status}")

def addcmd(update, context):
    chat_id = update.message.chat.id
    user_id = update.message.from_user.id
    
    if not is_admin(context.bot, chat_id, user_id):
        update.message.reply_text("? Admins only!")
        return
    
    if len(context.args) < 2:
        update.message.reply_text("UsageId: /addcmd <command> <response>")
        return
    
    cmd = context.args[0].lower()
    response = " ".join(context.args[1:])
    
    settings = get_group_settings(chat_id)
    settings['custom_commands'][cmd] = response
    update.message.reply_text(f"? Custom command /{cmd} added!")

def listcmds(update, context):
    chat_id = update.message.chat.id
    settings = get_group_settings(chat_id)
    cmds = settings['custom_commands']
    
    if not cmds:
        update.message.reply_text("No custom commands set.")
        return
    
    text = "?? Custom Commands:\n"
    for cmd, response in cmds.items():
        text += f"/{cmd} ? {response[:30]}...\n"
    
    update.message.reply_text(text)

# ===== MESSAGE HANDLERS =====

def welcome_new_member(update, context):
    for member in update.message.new_chat_members:
        if member.is_bot:
            continue
        
        chat_id = update.message.chat.id
        settings = get_group_settings(chat_id)
        msg = settings['welcome_msg'].format(user=member.first_name)
        
        try:
            context.bot.send_message(chat_id, msg, parse_mode='HTML')
        except Exception as e:
            logger.error(f"Welcome failed: {e}")

def handle_messages(update, context):
    message = update.message
    chat_id = message.chat.id
    user_id = message.from_user.id
    text = message.text or ""
    
    settings = get_group_settings(chat_id)
    
    if text.startswith('/'):
        cmd = text.split()[0][1:].lower()
        if cmd in settings['custom_commands']:
            message.reply_text(settings['custom_commands'][cmd])
            return
    
    if settings['delete_links'] and re.search(r'http[s]?://', text):
        if not is_admin(context.bot, chat_id, user_id):
            try:
                message.delete()
                context.bot.send_message(
                    chat_id, 
                    f"? @{message.from_user.username or message.from_user.first_name}, links aren't allowed here!"
                )
                return
            except:
                pass
    
    if settings['delete_spam']:
        now = time()
        if user_id not in SPAM_TRACKER:
            SPAM_TRACKER[user_id] = []
        
        SPAM_TRACKER[user_id] = [t for t in SPAM_TRACKER[user_id] if now - t < 30]
        SPAM_TRACKER[user_id].append(now)
        
        if len(SPAM_TRACKER[user_id]) > settings['spam_threshold']:
            if not is_admin(context.bot, chat_id, user_id):
                try:
                    message.delete()
                    context.bot.send_message(
                        chat_id,
                        f"?? @{message.from_user.username or message.from_user.first_name} "
                        f"slow down! Don't spam the chat."
                    )
                    SPAM_TRACKER[user_id] = []
                except:
                    pass

def error_handler(update, context):
    logger.warning('Update "%s" caused error "%s"', update, context.error)

# ===== MAIN FUNCTION =====

def main():
    # Use the BOT_TOKEN we loaded from .env
    updater = Updater(BOT_TOKEN, use_context=True)
    dp = updater.dispatcher
    
    dp.add_handler(CommandHandler("start", start))
    dp.add_handler(CommandHandler("setwelcome", setwelcome, pass_args=True))
    dp.add_handler(CommandHandler("togglelinks", toggle_links))
    dp.add_handler(CommandHandler("addcmd", addcmd, pass_args=True))
    dp.add_handler(CommandHandler("listcmds", listcmds))
    
    dp.add_handler(MessageHandler(Filters.status_update.new_chat_members, welcome_new_member))
    dp.add_handler(MessageHandler(Filters.text & ~Filters.command, handle_messages))
    dp.add_handler(MessageHandler(Filters.command, handle_messages))
    
    dp.add_error_handler(error_handler)
    
    print("? Bot started with .env file!")
    print("?? Your token is safely stored in .env")
    print("?? Add me to a group and make me admin")
    print("\nPress Ctrl+C to stop")
    
    updater.start_polling()
    updater.idle()

if __name__ == '__main__':
    main()