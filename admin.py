# admin.py
import logging
from pathlib import Path
from telegram import Update
from telegram.ext import ContextTypes

from config import ADMIN_CHAT_ID, RECIPIENT_EMAIL
from email_sender import send_summary_email
from utils import escape_markdown_v2

logger = logging.getLogger(__name__)
BACKUP_DIR = Path(__file__).resolve().parent / "niloy_storage" / "backups"

def is_admin(user_id: int) -> bool:
    if not ADMIN_CHAT_ID: return False
    return user_id == ADMIN_CHAT_ID

# --- Admin Command Handlers ---
async def logout_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if is_admin(update.effective_user.id):
        await update.message.reply_text("You are authenticated as the admin.")
    else:
        await update.message.reply_text("You are not the authorized admin.")

async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id): return
    storage = context.bot_data["niloy_bot"].storage
    stats = storage.get_bot_statistics()
    message = f"📊 *Bot Statistics*\n\nTotal Messages: *{stats['total_messages']}*\nTotal Unique Users: *{stats['total_users']}*"
    await update.message.reply_text(message, parse_mode='MarkdownV2')

async def backup_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id): return
    await update.message.reply_text("Creating backup...")
    storage = context.bot_data["niloy_bot"].storage
    backup_path = storage.backup_database(BACKUP_DIR)
    if backup_path:
        await update.message.reply_text(f"✅ Backup successful:\n`{escape_markdown_v2(backup_path)}`", parse_mode='MarkdownV2')
    else:
        await update.message.reply_text("❌ Backup failed. Check logs.")

async def optimize_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id): return
    await update.message.reply_text("Optimizing databases...")
    if context.bot_data["niloy_bot"].storage.optimize_databases():
        await update.message.reply_text("✅ Databases optimized.")
    else:
        await update.message.reply_text("❌ Optimization failed. Check logs.")

async def summary_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id): return
    await update.message.reply_text("Generating on-demand daily summary...")
    bot = context.bot_data["niloy_bot"]
    conversations = bot.storage.get_daily_conversations_for_report()
    if not conversations:
        await update.message.reply_text("No conversations recorded today.")
        return
    
    summary_text = await bot.get_gemini_daily_summary(conversations)
    if send_summary_email("On-Demand Daily Summary", summary_text, RECIPIENT_EMAIL):
        await update.message.reply_text("Summary sent to your email.")
    else:
        await update.message.reply_text("Generated summary, but failed to send email.")

async def userinfo_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id): return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Usage: `/userinfo <user_id>`")
        return
        
    user_id_to_fetch = int(context.args[0])
    profile = context.bot_data["niloy_bot"].storage.get_full_user_profile(user_id_to_fetch)
    if profile:
        message = f"👤 *Profile for {user_id_to_fetch}*\n\n"
        for key, value in profile.items():
            key_formatted = escape_markdown_v2(str(key).replace('_', ' ').title())
            value_formatted = escape_markdown_v2(str(value))
            message += f"*{key_formatted}*: `{value_formatted}`\n"
        await update.message.reply_text(message, parse_mode='MarkdownV2')
    else:
        await update.message.reply_text(f"No profile found for user ID {user_id_to_fetch}.")

async def block_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id): return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Usage: `/block <user_id>`")
        return
    user_id_to_block = int(context.args[0])
    if context.bot_data["niloy_bot"].storage.set_block_status(user_id_to_block, is_blocked=True):
        await update.message.reply_text(f"User `{user_id_to_block}` has been blocked.")
    else:
        await update.message.reply_text(f"Could not block user `{user_id_to_block}`. They may not exist.")

async def unblock_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id): return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Usage: `/unblock <user_id>`")
        return
    user_id_to_unblock = int(context.args[0])
    if context.bot_data["niloy_bot"].storage.set_block_status(user_id_to_unblock, is_blocked=False):
        await update.message.reply_text(f"User `{user_id_to_unblock}` has been unblocked.")
    else:
        await update.message.reply_text(f"Could not unblock user `{user_id_to_unblock}`.")

async def note_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id): return
    if len(context.args) < 2 or not context.args[0].isdigit():
        await update.message.reply_text("Usage: `/note <user_id> <text of note>`")
        return
    user_id_to_note = int(context.args[0])
    note_text = " ".join(context.args[1:])
    if context.bot_data["niloy_bot"].storage.update_user_note(user_id_to_note, note_text):
        await update.message.reply_text(f"Note updated for user `{user_id_to_note}`.")
    else:
        await update.message.reply_text(f"Failed to add note. User may not exist.")

async def top_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id): return
    top_users = context.bot_data["niloy_bot"].storage.get_top_users(5)
    if not top_users:
        await update.message.reply_text("No user data is available to rank.")
        return
        
    message_lines = ["🏆 *Top 5 Most Active Users*\n"]
    for i, user in enumerate(top_users, 1):
        name = user['username'] or user['first_name'] or 'Unknown'
        escaped_name = escape_markdown_v2(name)
        message_lines.append(f"*{i}\\.* @{escaped_name} \\(`{user['user_id']}`\\) \\- *{user['total_messages']}* messages")
    
    await update.message.reply_text("\n".join(message_lines), parse_mode='MarkdownV2')