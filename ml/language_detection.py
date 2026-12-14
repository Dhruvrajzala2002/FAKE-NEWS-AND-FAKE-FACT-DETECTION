"""Multilingual language detection for English, Hindi, Gujarati, and Hinglish."""

from __future__ import annotations

import re
from typing import Optional

DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
GUJARATI_RE = re.compile(r"[\u0A80-\u0AFF]")
LATIN_WORD_RE = re.compile(r"[a-zA-Z]+")

HINGLISH_MARKERS = {
    "hai", "hain", "nahi", "nahin", "kya", "mein", "me", "aur", "par", "bhi",
    "ho", "gaya", "gayi", "gaye", "jayega", "jaega", "jayegi", "aaj", "kal",
    "sarkar", "sarkari", "paani", "pani", "rupaye", "rupaiye", "karo", "karein",
    "karenge", "bola", "boli", "maani", "mani", "farzi", "nakli", "asli", "yeh",
    "ye", "woh", "wo", "toh", "to", "agar", "bina", "sabhi", "sabko", "milta",
    "milti", "hota", "hoti", "raha", "rahi", "rahe", "karta", "karti", "karte",
    "chala", "rahega", "wali", "wale", "wala", "agle", "mahine", "se", "ko",
    "ka", "ki", "ke", "liya", "liye", "diya", "diye", "dena", "lena", "padega",
    "khabar", "khabrein", "jhoot", "sach", "beej", "nimbu", "dawa", "ilaj",
    "aapka", "aapki", "aapke", "hamara", "humara", "desh", "logo", "logon",
    "jyada", "zyada", "katega", "katenge", "bhejne", "peene", "khane", "theek",
    "hamesha", "turant", "dhamki", "anusaar", "mutabik", "bilkul", "sirf",
}

STRONG_HINGLISH_MARKERS = {
    "hai", "hain", "nahi", "nahin", "kya", "mein", "sarkar", "farzi", "nakli",
    "rupaye", "jayega", "jaega", "padega", "khabrein", "katega", "peene",
    "theek", "nimbu", "paani", "aapka", "aapki", "karo", "karein", "bola",
    "wali", "wale", "agle", "mahine", "bilkul", "hamesha", "zyada", "jyada",
}


def detect_language(text: str, user_selected: Optional[str] = None) -> dict[str, str]:
    """
    Detect whether input text is English, Hindi, Gujarati, or Hinglish.
    Respects explicit user selection when provided (not 'Auto' / empty).
    """
    selected = (user_selected or "").strip()
    if selected in {"English", "Hindi", "Gujarati", "Hinglish"}:
        return {
            "language": selected,
            "detected_language": _auto_detect_language(text),
            "source": "user_selected",
        }

    detected = _auto_detect_language(text)
    return {
        "language": detected,
        "detected_language": detected,
        "source": "auto_detected",
    }


def _auto_detect_language(text: str) -> str:
    """Rule + script-based multilingual detection for Indian languages."""
    if not text or not text.strip():
        return "English"

    dev_count = len(DEVANAGARI_RE.findall(text))
    guj_count = len(GUJARATI_RE.findall(text))
    latin_tokens = [tok.lower() for tok in LATIN_WORD_RE.findall(text)]

    if guj_count >= 2 and guj_count >= dev_count:
        return "Gujarati"
    if dev_count >= 2 and dev_count > guj_count:
        return "Hindi"

    if latin_tokens:
        marker_hits = sum(1 for tok in latin_tokens if tok in HINGLISH_MARKERS)
        strong_hits = sum(1 for tok in latin_tokens if tok in STRONG_HINGLISH_MARKERS)
        ratio = marker_hits / len(latin_tokens)
        if strong_hits >= 1 and marker_hits >= 2:
            return "Hinglish"
        if marker_hits >= 3 or (len(latin_tokens) >= 4 and ratio >= 0.25):
            return "Hinglish"

    return "English"
