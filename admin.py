# admin.py
import os
import logging
from pathlib import Path
from telegram import Update
from telegram.ext import ContextTypes

# Import from your other project modules
from config import ADMIN_CHAT_ID, RECIPIENT_EMAIL
from email_sender import send_summary_email

logger = logging.getLogger(__name__)

# Define backup dir relative to this file's location
# Assumes your project structure is flat. If not, adjust the path.
BACKUP_DIR = Path(__file__).resolve().parent / "niloy_storage" / "backups"


def is_admin(user_id: int) -> bool:
    """Securely checks if a user is the configured admin."""
    if not ADMIN_CHAT_ID:
        logger.warning("ADMIN_CHAT_ID is not set. All admin commands will be disabled.")
        return False
    return user_id == ADMIN_CHAT_ID


# --- Admin Command Handlers ---

async def logout_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """1. Confirms the user's admin status."""
    if is_admin(update.effective_user.id):
        await update.message.reply_text("You are currently authenticated as the admin.")
    else:
        await update.message.reply_text("You are not the authorized admin.")


async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """2. Shows detailed bot statistics."""
    if not is_admin(update.effective_user.id): return
    storage = context.bot_data["niloy_bot"].storage
    stats = storage.get_bot_statistics() # Assumes this method exists in database.py
    message = (
        f"📊 *Bot Statistics*\n\n"
        f"Total Messages: *{stats.get('total_messages', 0)}*\n"
        f"Total Unique Users: *{stats.get('total_users', 0)}*"
    )
    await update.message.reply_text(message, parse_mode='Markdown')


async def backup_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """3. Triggers a manual backup of the main database."""
    if not is_admin(update.effective_user.id): return
    await update.message.reply_text("Creating backup...")
    storage = context.bot_data["niloy_bot"].storage
    backup_path = storage.backup_database(BACKUP_DIR) # Assumes this method exists
    if backup_path:
        await update.message.reply_text(f"✅ Backup successful:\n`{backup_path}`", parse_mode='Markdown')
    else:
        await update.message.reply_text("❌ Backup failed. Check logs.")


async def optimize_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """4. Optimizes (VACUUMs) the databases."""
    if not is_admin(update.effective_user.id): return
    await update.message.reply_text("Optimizing databases...")
    storage = context.bot_data["niloy_bot"].storage
    if storage.optimize_databases(): # Assumes this method exists
        await update.message.reply_text("✅ Databases optimized.")
    else:
        await update.message.reply_text("❌ Optimization failed. Check logs.")


async def summary_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """6. Generates and emails a daily summary on demand."""
    if not is_admin(update.effective_user.id): return
    await update.message.reply_text("Generating on-demand daily summary...")
    bot = context.bot_data["niloy_bot"]
    conversations = bot.storage.get_daily_conversations_for_report()
    if not conversations:
        await update.message.reply_text("No conversations recorded in the daily database today.")
        return

    summary_text = await bot.get_gemini_daily_summary(conversations)
    if send_summary_email("On-Demand Daily Summary", summary_text, RECIPIENT_EMAIL):
        await update.message.reply_text("Summary sent to your email.")
    else:
        await update.message.reply_text("Generated summary, but failed to send the email.")


async def userinfo_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """5. Fetches a full user profile."""
    if not is_admin(update.effective_user.id): return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Usage: `/userinfo <user_id>`")
        return

    user_id_to_fetch = int(context.args[0])
    storage = context.bot_data["niloy_bot"].storage
    profile = storage.get_full_user_profile(user_id_to_fetch) # Assumes this method exists
    if profile:
        message = f"👤 *Profile for {user_id_to_fetch}*\n\n"
        # Dynamically create the message from the profile dictionary
        for key, value in profile.items():
            message += f"*{key.replace('_', ' ').title()}*: {value}\n"
        await update.message.reply_text(message, parse_mode='Markdown')
    else:
        await update.message.reply_text(f"No profile found for user ID {user_id_to_fetch}.")


async def block_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """7. Blocks a user from interacting with the bot."""
    if not is_admin(update.effective_user.id): return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Usage: `/block <user_id>`")
        return

    user_id_to_block = int(context.args[0])
    storage = context.bot_data["niloy_bot"].storage
    if storage.set_block_status(user_id_to_block, is_blocked=True): # Assumes this method exists
        await update.message.reply_text(f"User `{user_id_to_block}` has been blocked.", parse_mode='Markdown')
    else:
        await update.message.reply_text(f"Could not block user `{user_id_to_block}`. They may not exist in the database.", parse_mode='Markdown')


async def unblock_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """8. Unblocks a user."""
    if not is_admin(update.effective_user.id): return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Usage: `/unblock <user_id>`")
        return

    user_id_to_unblock = int(context.args[0])
    storage = context.bot_data["niloy_bot"].storage
    if storage.set_block_status(user_id_to_unblock, is_blocked=False): # Assumes this method exists
        await update.message.reply_text(f"User `{user_id_to_unblock}` has been unblocked.", parse_mode='Markdown')
    else:
        await update.message.reply_text(f"Could not unblock user `{user_id_to_unblock}`.", parse_mode='Markdown')


async def note_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """9. Adds or updates an admin note for a user."""
    if not is_admin(update.effective_user.id): return
    if len(context.args) < 2 or not context.args[0].isdigit():
        await update.message.reply_text("Usage: `/note <user_id> <text of note>`")
        return

    user_id_to_note = int(context.args[0])
    note_text = " ".join(context.args[1:])
    storage = context.bot_data["niloy_bot"].storage
    if storage.update_user_note(user_id_to_note, note_text): # Assumes this method exists
        await update.message.reply_text(f"Note updated for user `{user_id_to_note}`.", parse_mode='Markdown')
    else:
        await update.message.reply_text(f"Failed to add note. User `{user_id_to_note}` may not exist.", parse_mode='Markdown')


async def top_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """10. Lists the top 5 most active users by message count."""
    if not is_admin(update.effective_user.id): return
    storage = context.bot_data["niloy_bot"].storage
    top_users = storage.get_top_users(5) # Assumes this method exists
    if not top_users:
        await update.message.reply_text("No user data available to rank.")
        return

    message = "🏆 *Top 5 Most Active Users*\n\n"
    for i, user in enumerate(top_users, 1):
        name = user.get('username') or user.get('first_name') or 'Unknown'
        user_id = user.get('user_id')
        count = user.get('total_messages')
        message += f"*{i}.* {name} (`{user_id}`) - {count} messages\n"
    
    await update.message.reply_text(message, parse_mode='Markdown')