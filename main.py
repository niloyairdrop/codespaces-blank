# main.py
"""
Niloy Bot - Secure & Modular Version

This bot uses Google's Gemini AI to provide persona-based responses.
It features a secure admin system, data persistence with SQLite, and daily
conversation summaries.

--- 🛠️ HOW TO DEPLOY ---

1.  Create a `.env` file in the same directory and fill it with the
    variables listed in the `.env.example` file.

2.  Install dependencies:
    pip install python-telegram-bot==21.0.1 python-dotenv aiohttp yagmail

3.  Run the bot:
    python main.py
"""
import os
import logging
import asyncio
import aiohttp
import time
from pathlib import Path
from dotenv import load_dotenv
from collections import defaultdict

from telegram import Update
from telegram.ext import (
    Application, CommandHandler, MessageHandler, filters, ContextTypes
)

from database import TwoTierChatStorage
from utils import sanitize_input
from admin import summary_command, stats_command, backup_command, optimize_command

# Load environment variables from .env file for local development
load_dotenv()

# --- Configuration ---
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
GEMINI_API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_API_KEY}"
BASE_DIR = Path(__file__).parent
STORAGE_DIR = BASE_DIR / "niloy_storage"
MAIN_DB_PATH = STORAGE_DIR / "niloy_main.db"
DAILY_DB_PATH = STORAGE_DIR / "niloy_daily.db"

# Create directories if they don't exist
STORAGE_DIR.mkdir(exist_ok=True)

# --- Logging Setup ---
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class AdvancedNiloyBot:
    """The core class for the bot's AI and business logic."""
    def __init__(self, db_storage: TwoTierChatStorage):
        self.session = None
        self.storage = db_storage
    
    async def init_session(self):
        if not self.session or self.session.closed:
            self.session = aiohttp.ClientSession()

    async def close_session(self):
        if self.session:
            await self.session.close()

    def build_persona_prompt(self, message: str, user_profile: dict) -> str:
        # This is where your detailed persona prompt logic goes.
        # For example:
        user_context = ""
        if user_profile:
            user_context = f"\nUSER CONTEXT: Name: {user_profile.get('first_name', 'Unknown')}, Relationship: {user_profile.get('relationship_level', 'stranger')}"

        return f"""You are Niloy, a cold, distant, and focused individual. Reply to the following message.
        RULES: 2-6 words. No emotion. No questions. {user_context}
        
        Message: "{message}"
        """
    
    async def get_gemini_response(self, text: str, chat_id: int, user_id: int) -> str:
        user_profile = self.storage.get_user_profile(user_id, chat_id)
        prompt = self.build_persona_prompt(text, user_profile)
        payload = {"contents": [{"parts": [{"text": prompt}]}]}
        
        try:
            async with self.session.post(GEMINI_API_URL, json=payload, timeout=15) as response:
                if response.status == 200:
                    data = await response.json()
                    return data['candidates'][0]['content']['parts'][0]['text'].strip()
                else:
                    logger.error(f"Gemini API error: {response.status} - {await response.text()}")
                    return "..."
        except asyncio.TimeoutError:
            logger.error("Gemini API request timed out.")
            return "Busy now."
        except Exception as e:
            logger.error(f"Error calling Gemini API: {e}")
            return "Error."

    async def get_gemini_daily_summary(self, conversations: list) -> str:
        formatted_convos = "\n".join([f"User: {c[0]}\nBot: {c[1]}" for c in conversations])
        prompt = f"You are an analyst. Briefly summarize the key topics and user sentiment from these conversations:\n\n{formatted_convos}"
        payload = {"contents": [{"parts": [{"text": prompt}]}]}
        
        async with self.session.post(GEMINI_API_URL, json=payload) as response:
            if response.status == 200:
                data = await response.json()
                return data['candidates'][0]['content']['parts'][0]['text'].strip()
            return "Could not generate summary."

# --- Bot Handlers ---
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    text = update.message.text
    
    # 🚦 Custom Rate Limiting Logic
    user_id = user.id
    current_time = time.time()
    
    # Get user's message timestamps from bot_data
    user_timestamps: list = context.bot_data['user_timestamps'][user_id]
    
    # Remove timestamps older than 60 seconds
    user_timestamps[:] = [ts for ts in user_timestamps if current_time - ts < 60]
    
    # Check if user has exceeded the limit
    if len(user_timestamps) >= 10:
        logger.warning(f"User {user_id} is rate-limited.")
        # Optionally send a warning message on the first offense
        # if len(user_timestamps) == 10:
        #     await update.message.reply_text("You're sending messages too quickly. Please wait a moment.")
        return # Ignore the message
    
    # Record the new message timestamp
    user_timestamps.append(current_time)
    
    # --- Main Message Handling ---
    niloy_bot: AdvancedNiloyBot = context.bot_data['niloy_bot']
    sanitized_text = sanitize_input(text)

    if not sanitized_text:
        return

    bot_response = await niloy_bot.get_gemini_response(sanitized_text, user.id, user.id)
    await update.message.reply_text(bot_response)

    niloy_bot.storage.save_conversation(
        update.effective_chat.id, user.id,
        sanitize_input(user.username), sanitize_input(user.first_name),
        sanitize_input(user.last_name), sanitized_text, bot_response
    )

async def post_init(application: Application) -> None:
    """Initialize bot instance and data after application starts."""
    db_storage = TwoTierChatStorage(MAIN_DB_PATH, DAILY_DB_PATH)
    bot_instance = AdvancedNiloyBot(db_storage)
    await bot_instance.init_session()
    application.bot_data['niloy_bot'] = bot_instance
    # Use defaultdict to automatically create a list for new users
    application.bot_data['user_timestamps'] = defaultdict(list)
    logger.info("Bot instance and rate-limiter data initialized.")

async def post_shutdown(application: Application) -> None:
    """Clean up resources before bot stops."""
    logger.info("Closing bot session...")
    await application.bot_data['niloy_bot'].close_session()

def main() -> None:
    """Starts the bot."""
    if not all([TELEGRAM_BOT_TOKEN, GEMINI_API_KEY]):
        logger.critical("FATAL: Bot Token or Gemini API Key is not configured in .env file.")
        return

    application = Application.builder().token(TELEGRAM_BOT_TOKEN)\
        .post_init(post_init)\
        .post_shutdown(post_shutdown)\
        .build()

    # Register Admin handlers
    application.add_handler(CommandHandler("summary", summary_command))
    application.add_handler(CommandHandler("stats", stats_command))
    application.add_handler(CommandHandler("backup", backup_command))
    application.add_handler(CommandHandler("optimize", optimize_command))
    
    # Register Message handler
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    logger.info("Bot started...")
    application.run_polling()

if __name__ == "__main__":
    main()