# In utils.py

import re

def sanitize_input(text: str) -> str:
    # ... your existing function
    if not isinstance(text, str):
        return ""
    return text.replace('\x00', '').strip()

def escape_markdown_v2(text: str) -> str:
    """
    Escapes characters for Telegram's MarkdownV2 parser.
    """
    # Characters to escape are: _ * [ ] ( ) ~ ` > # + - = | { } . !
    escape_chars = r'_*[]()~`>#+-=|{}.!'
    # Prepend a backslash to every special character
    return re.sub(f'([{re.escape(escape_chars)}])', r'\\\1', text)