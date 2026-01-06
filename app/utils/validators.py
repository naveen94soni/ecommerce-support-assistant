import re
from typing import Tuple


def validate_email(email: str) -> bool:
    pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
    return bool(re.match(pattern, email))


def validate_order_id(order_id: str) -> bool:
    # Example: ORD-2024-001234
    pattern = r"^ORD-\d{4}-\d{6}$"
    return bool(re.match(pattern, order_id))


def sanitize_input(text: str) -> str:
    dangerous_keywords = ["drop", "delete", "insert", "update", "exec", "script"]
    for keyword in dangerous_keywords:
        if keyword.lower() in text.lower():
            return ""
    return text.strip()


def detect_pii(text: str) -> Tuple[bool, list]:
    pii_patterns = {
        "email": r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}",
        "phone": r"\b\d{3}[-.]?\d{3}[-.]?\d{4}\b",
        "credit_card": r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b",
    }
    found = []
    for t, pattern in pii_patterns.items():
        if re.search(pattern, text):
            found.append(t)
    return len(found) > 0, found


def mask_pii(text: str) -> str:
    text = re.sub(
        r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", "[EMAIL]", text
    )
    text = re.sub(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b", "[CARD]", text)
    text = re.sub(r"\b\d{3}[-.]?\d{3}[-.]?\d{4}\b", "[PHONE]", text)
    return text
