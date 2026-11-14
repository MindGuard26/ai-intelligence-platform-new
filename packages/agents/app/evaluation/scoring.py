
import hashlib
import re
import unicodedata


NORMALIZATION_VERSION = "v1"


def normalize_claim(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.casefold()
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def calculate_content_hash(text: str) -> str:
    normalized = normalize_claim(text)

    return hashlib.sha256(
        normalized.encode("utf-8")
    ).hexdigest()


def is_exact_match(claim: str, stored_text: str) -> bool:
    return normalize_claim(claim) == normalize_claim(stored_text)
