from telegram.ext import CommandHandler
from utils.helpers import is_admin
from config.settings_manager import (
    load_group_settings, 
    update_group_setting,
    load_default_settings
)

def start(update, context):
    update.message.reply_text(
        "?? Hi! I'm your group assistant.\n"
        "Add me to a group and make me admin!"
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
    
    new_msg = " ".join(context.args)
    update_group_setting(chat_id, "welcome_msg", new_msg)
    update.message.reply_text("? Welcome message updated!")

def togglelinks(update, context):
    chat_id = update.message.chat.id
    user_id = update.message.from_user.id
    
    if not is_admin(context.bot, chat_id, user_id):
        update.message.reply_text("? Admins only!")
        return
    
    current = load_group_settings(chat_id)["delete_links"]
    new_value = not current
    update_group_setting(chat_id, "delete_links", new_value)
    
    status = "ON" if new_value else "OFF"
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
    
    settings = load_group_settings(chat_id)
    settings["custom_commands"][cmd] = response
    update_group_setting(chat_id, "custom_commands", settings["custom_commands"])
    
    update.message.reply_text(f"? Custom command /{cmd} added!")

def listcmds(update, context):
    chat_id = update.message.chat.id
    cmds = load_group_settings(chat_id)["custom_commands"]
    
    if not cmds:
        update.message.reply_text("No custom commands set.")
        return
    
    text = "?? Custom Commands:\n"
    for cmd, response in cmds.items():
        preview = response[:30] + "..." if len(response) > 30 else response
        text += f"/{cmd} ? {preview}\n"
    
    update.message.reply_text(text)

def reset_settings(update, context):
    """Reset group to default settings"""
    chat_id = update.message.chat.id
    user_id = update.message.from_user.id
    
    if not is_admin(context.bot, chat_id, user_id):
        update.message.reply_text("? Admins only!")
        return
    
    defaults = load_default_settings()
    for key, value in defaults.items():
        update_group_setting(chat_id, key, value)
    
    update.message.reply_text("?? All settings reset to defaults!")

# Register all command handlers
def register_commands(dp):
    dp.add_handler(CommandHandler("start", start))
    dp.add_handler(CommandHandler("setwelcome", setwelcome, pass_args=True))
    dp.add_handler(CommandHandler("togglelinks", togglelinks))
    dp.add_handler(CommandHandler("addcmd", addcmd, pass_args=True))
    dp.add_handler(CommandHandler("listcmds", listcmds))
    dp.add_handler(CommandHandler("reset", reset_settings))