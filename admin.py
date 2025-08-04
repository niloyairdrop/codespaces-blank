# admin.py
import os
import logging
from pathlib import Path
from telegram import Update
from telegram.ext import ContextTypes
from email_sender import send_summary_email

logger = logging.getLogger(__name__)

ADMIN_CHAT_ID = os.environ.get("ADMIN_CHAT_ID")
# Define backup dir relative to this file's location
BACKUP_DIR = Path(__file__).parent / "niloy_storage" / "backups"

def is_admin(user_id: int) -> bool:
    if not ADMIN_CHAT_ID: return False
    return str(user_id) == ADMIN_CHAT_ID

async def summary_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id): return

    await update.message.reply_text("Generating daily summary...")
    niloy_bot = context.bot_data['niloy_bot']
    conversations = niloy_bot.storage.get_daily_conversations_for_report()
    if not conversations:
        await update.message.reply_text("No conversations recorded today.")
        return

    try:
        summary_text = await niloy_bot.get_gemini_daily_summary(conversations)
        recipient = os.environ.get("RECIPIENT_EMAIL")
        subject = "On-Demand Niloy Bot Daily Summary"
        if send_summary_email(subject, summary_text, recipient):
            await update.message.reply_text("Summary sent to your email.")
        else:
            await update.message.reply_text("Failed to send email summary.")
    except Exception as e:
        logger.error(f"Failed to generate/send summary: {e}")
        await update.message.reply_text("An error occurred during summary generation.")

async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id): return
    
    stats = context.bot_data['niloy_bot'].storage.get_bot_statistics()
    message = (
        f"📊 *Bot Statistics*\n\n"
        f"Total Messages: *{stats['total_messages']}*\n"
        f"Total Unique Users: *{stats['total_users']}*\n\n"
        f"*Top 5 Users:*\n"
    )
    for i, (username, first_name, msg_count) in enumerate(stats['top_users'], 1):
        name = username or first_name or "Unknown"
        message += f"{i}. {name}: {msg_count} msgs\n"
    
    await update.message.reply_text(message, parse_mode='Markdown')

async def backup_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id): return

    await update.message.reply_text("Creating backup...")
    backup_path = context.bot_data['niloy_bot'].storage.backup_database(BACKUP_DIR)
    if backup_path:
        await update.message.reply_text(f"✅ Backup successful:\n`{backup_path}`", parse_mode='Markdown')
    else:
        await update.message.reply_text("❌ Backup failed. Check logs.")

async def optimize_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id): return

    await update.message.reply_text("Optimizing databases...")
    if context.bot_data['niloy_bot'].storage.optimize_databases():
        await update.message.reply_text("✅ Databases optimized.")
    else:
        await update.message.reply_text("❌ Optimization failed. Check logs.")