# main.py
"""
Niloy Bot - Secure & Modular Version

This bot uses Google's Gemini AI to provide persona-based responses.
It features a secure admin system, data persistence with SQLite, and custom
rate-limiting.
"""
# --- The config import MUST be the first application import ---
import config

import logging
import asyncio
import aiohttp
import time
from pathlib import Path
from collections import defaultdict

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
)

# Import your custom modules
from database import TwoTierChatStorage
from utils import sanitize_input
from admin import (
    stats_command, backup_command, optimize_command, summary_command,
    userinfo_command, block_command, unblock_command, note_command,
    top_command, logout_command
)

# --- Configuration & Logging ---
BASE_DIR = Path(__file__).parent
STORAGE_DIR = BASE_DIR / "niloy_storage"
MAIN_DB_PATH = STORAGE_DIR / "niloy_main.db"
DAILY_DB_PATH = STORAGE_DIR / "niloy_daily.db"

STORAGE_DIR.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(STORAGE_DIR / "bot.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


# --- Core Bot Class ---
class AdvancedNiloyBot:
    def __init__(self, db_storage: TwoTierChatStorage):
        self.session = None
        self.storage = db_storage
    
    async def init_session(self):
        if not self.session or self.session.closed:
            self.session = aiohttp.ClientSession()

    async def close_session(self):
        if self.session and not self.session.closed:
            await self.session.close()

    def build_persona_prompt(self, message: str, user_profile: dict) -> str:
        user_context = ""
        if user_profile:
            relationship = user_profile.get('relationship_level', 'stranger')
            user_context = f"\nUSER CONTEXT: Your relationship with this user is '{relationship}'. Adapt your tone."
        return f"""You are Niloy, a cold, focused individual. Reply to the message.
        RULES: 2-6 words. No emotion. No questions. No emojis.{user_context}
        Message: "{message}"
        Reply:"""
    
    async def get_gemini_response(self, text: str, chat_id: int, user_id: int) -> str:
        user_profile = self.storage.get_user_profile(user_id, chat_id)
        if user_profile and user_profile.get('is_blocked'):
             return "..." # Return a silent, dismissive response if user is blocked
             
        prompt = self.build_persona_prompt(text, user_profile)
        payload = {"contents": [{"parts": [{"text": prompt}]}]}
        
        try:
            async with self.session.post(config.GEMINI_API_URL, json=payload, timeout=20) as response:
                if response.status == 200:
                    data = await response.json()
                    if data.get('candidates'):
                        return data['candidates'][0]['content']['parts'][0]['text'].strip()
                logger.error(f"Gemini API error: {response.status} - {await response.text()}")
                return "..."
        except Exception as e:
            logger.error(f"Error calling Gemini API: {e}")
            return "Error."

    async def get_gemini_daily_summary(self, conversations: list) -> str:
        formatted_convos = "\n".join([f"User: {c[0]}\nBot: {c[1]}" for c in conversations])
        prompt = f"You are an analyst. Briefly summarize the key topics from these conversations:\n\n{formatted_convos}"
        payload = {"contents": [{"parts": [{"text": prompt}]}]}
        
        async with self.session.post(config.GEMINI_API_URL, json=payload) as response:
            if response.status == 200:
                data = await response.json()
                return data['candidates'][0]['content']['parts'][0]['text'].strip()
            return "Could not generate summary."

# --- Bot Handlers & Lifecycle ---
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not (user and update.message and update.message.text): return

    user_id = user.id
    current_time = time.time()
    user_timestamps: list = context.bot_data['user_timestamps'][user_id]
    user_timestamps[:] = [ts for ts in user_timestamps if current_time - ts < 60]
    
    if len(user_timestamps) >= 10:
        logger.warning(f"User {user_id} was rate-limited.")
        return
    
    user_timestamps.append(current_time)
    
    niloy_bot: AdvancedNiloyBot = context.bot_data['niloy_bot']
    sanitized_text = sanitize_input(update.message.text)
    if not sanitized_text: return

    bot_response = await niloy_bot.get_gemini_response(sanitized_text, update.effective_chat.id, user_id)
    await update.message.reply_text(bot_response)

    niloy_bot.storage.save_conversation(
        update.effective_chat.id, user_id,
        sanitize_input(user.username), sanitize_input(user.first_name),
        sanitize_input(user.last_name), sanitized_text, bot_response
    )

async def post_init(application: Application) -> None:
    db_storage = TwoTierChatStorage(MAIN_DB_PATH, DAILY_DB_PATH)
    bot_instance = AdvancedNiloyBot(db_storage)
    await bot_instance.init_session()
    application.bot_data['niloy_bot'] = bot_instance
    application.bot_data['user_timestamps'] = defaultdict(list)
    logger.info("Bot instance and rate-limiter data initialized.")

async def post_shutdown(application: Application) -> None:
    if 'niloy_bot' in application.bot_data:
        logger.info("Closing bot session...")
        await application.bot_data['niloy_bot'].close_session()

def main() -> None:
    if not all([config.TELEGRAM_BOT_TOKEN, config.GEMINI_API_KEY, config.ADMIN_CHAT_ID]):
        logger.critical("FATAL: A required environment variable is missing. Check .env file.")
        return

    application = (
        Application.builder()
        .token(config.TELEGRAM_BOT_TOKEN)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )

    admin_handlers = [
        CommandHandler("stats", stats_command), CommandHandler("backup", backup_command),
        CommandHandler("optimize", optimize_command), CommandHandler("summary", summary_command),
        CommandHandler("userinfo", userinfo_command), CommandHandler("block", block_command),
        CommandHandler("unblock", unblock_command), CommandHandler("note", note_command),
        CommandHandler("top", top_command), CommandHandler("logout", logout_command)
    ]
    for handler in admin_handlers:
        application.add_handler(handler)
    
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message), group=1)

    logger.info("Bot started with all command handlers registered.")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()