# utils.py
import re

def sanitize_input(text: str) -> str:
    """
    Sanitizes user input to remove potentially harmful characters
    and control characters, except for standard whitespace.
    """
    if not isinstance(text, str):
        return ""
    # Remove null bytes
    text = text.replace('\x00', '')
    # Remove characters in the C0 and C1 control blocks, except for tab, newline, and carriage return
    text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]', '', text)
    return text.strip()