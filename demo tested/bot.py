import os
import logging
from dotenv import load_dotenv
from telegram.ext import Updater

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

def main():
    # Get token from .env
    token = os.getenv('BOT_TOKEN')
    if not token:
        print("? BOT_TOKEN not found in .env!")
        print("Create .env file with: BOT_TOKEN=your_token_here")
        return
    
    # Create bot
    updater = Updater(token, use_context=True)
    dp = updater.dispatcher
    
    # Register all handlers
    from handlers.commands import register_commands
    from handlers.messages import register_message_handlers
    
    register_commands(dp)
    register_message_handlers(dp)
    
    # Start bot
    print("? Professional bot started!")
    print("?? Settings saved permanently in data/groups/")
    print("?? Customize defaults in config/default_settings.json")
    print("?? Token loaded from .env")
    print("\nPress Ctrl+C to stop")
    
    updater.start_polling()
    updater.idle()

if __name__ == '__main__':
    main()