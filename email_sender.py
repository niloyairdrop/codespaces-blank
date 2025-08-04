# email_sender.py
import yagmail
import logging
import os
from datetime import datetime

logger = logging.getLogger(__name__)

def send_summary_email(subject: str, body: str, recipient_email: str):
    """Sends an email using configured credentials."""
    sender_email = os.environ.get("SENDER_EMAIL")
    sender_password = os.environ.get("SENDER_PASSWORD")

    if not all([sender_email, sender_password, recipient_email]):
        logger.error("Email credentials or recipient not configured. Cannot send email.")
        return False

    try:
        yag = yagmail.SMTP(sender_email, sender_password)
        yag.send(
            to=recipient_email,
            subject=subject,
            contents=body
        )
        logger.info(f"Email with subject '{subject}' sent successfully to {recipient_email}.")
        return True
    except Exception as e:
        logger.error(f"Failed to send email: {e}")
        return False