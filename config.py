# config.py
import os
from dotenv import load_dotenv

# --- Load .env file BEFORE anything else ---
# This is the most important step.
load_dotenv()

# --- Live Debugging ---
# This line will print the value right after loading, confirming it's working.
# You can remove this once you confirm the fix.
print(f"[DEBUG] Attempting to load ADMIN_CHAT_ID from .env: '{os.getenv('ADMIN_CHAT_ID')}'")

# --- Load all environment variables into constants ---
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
SENDER_EMAIL = os.getenv("SENDER_EMAIL")
SENDER_PASSWORD = os.getenv("SENDER_PASSWORD")
RECIPIENT_EMAIL = os.getenv("RECIPIENT_EMAIL")

# --- Special handling for ADMIN_CHAT_ID (validation and type casting) ---
ADMIN_CHAT_ID_STR = os.getenv("ADMIN_CHAT_ID")
ADMIN_CHAT_ID = None
if ADMIN_CHAT_ID_STR and ADMIN_CHAT_ID_STR.isdigit():
    ADMIN_CHAT_ID = int(ADMIN_CHAT_ID_STR)
else:
    print(f"[WARNING] ADMIN_CHAT_ID is not set or is not a valid number. Admin commands will be disabled.")

# --- Derived Configuration ---
GEMINI_API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_API_KEY}"