import re

def normalize_text(s: str) -> str:
    return re.sub(r'\s+', ' ', s).strip()
