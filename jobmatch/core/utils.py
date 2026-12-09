"""Metin normalizasyonu, kimlik üretimi ve zaman yardımcıları."""
from __future__ import annotations

import hashlib
import re
import unicodedata
import uuid
from datetime import datetime, timezone
from typing import Iterable, List, Set

# Türkçe büyük/küçük harf dönüşümü (Python'un varsayılanı "İ" harfini bozar).
_TR_LOWER = str.maketrans({"İ": "i", "I": "ı"})
_ASCII_FOLD = str.maketrans(
    {"ı": "i", "ş": "s", "ğ": "g", "ü": "u", "ö": "o", "ç": "c", "â": "a", "î": "i", "û": "u"}
)

_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9+#./\-]*")

# Anlamsız eşleşmeleri engelleyen küçük durak kelime listesi.
STOPWORDS: Set[str] = {
    "ve", "ile", "veya", "icin", "için", "bir", "bu", "de", "da", "ki", "mi", "ne", "olan",
    "olarak", "gibi", "ama", "fakat", "ancak", "sonra", "once", "daha", "cok", "az", "en",
    "var", "yok", "tum", "her", "bazi", "gore", "kadar", "uzere", "ilgili", "konusunda",
    "the", "and", "or", "for", "with", "from", "that", "this", "you", "our", "your", "are",
    "will", "have", "has", "not", "but", "all", "any", "can", "who", "into", "about",
    "deneyim", "deneyimi", "yil", "yili", "is", "ilan", "pozisyon", "sirket", "firma",
    "calisma", "calismak", "arıyoruz", "ariyoruz", "bekliyoruz", "sahip", "olmak", "tercih",
}


def utc_now() -> str:
    """ISO-8601 biçiminde, saniye hassasiyetinde UTC zaman damgası."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def new_id(prefix: str = "") -> str:
    return f"{prefix}{uuid.uuid4().hex[:12]}"


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


def job_fingerprint(title: str, company: str, location: str, description: str) -> str:
    """Analizi etkileyen ilan içeriğinin parmak izi (kimlik özeti `content_hash` değildir)."""
    parts = [" ".join((part or "").split()).lower() for part in (title, company, location, description)]
    return sha256_hex("|".join(parts))


def tr_lower(text: str) -> str:
    return (text or "").translate(_TR_LOWER).lower()


def ascii_fold(text: str) -> str:
    """Türkçe harfleri ASCII karşılıklarına indirger; aksanları ayırır."""
    folded = tr_lower(text).translate(_ASCII_FOLD)
    folded = unicodedata.normalize("NFKD", folded)
    return "".join(ch for ch in folded if not unicodedata.combining(ch))


def tokenize(text: str, min_len: int = 2) -> List[str]:
    return [tok for tok in (t.strip(".-/") for t in _TOKEN_RE.findall(ascii_fold(text))) if len(tok) >= min_len]


def token_set(text: str, min_len: int = 2, drop_stopwords: bool = True) -> Set[str]:
    tokens = tokenize(text, min_len=min_len)
    if drop_stopwords:
        return {t for t in tokens if t not in STOPWORDS}
    return set(tokens)


def overlap_ratio(needle: Iterable[str], haystack: Iterable[str]) -> float:
    """needle içindeki kaç token'ın haystack'te bulunduğu (0..1)."""
    ns, hs = set(needle), set(haystack)
    if not ns:
        return 0.0
    return len(ns & hs) / len(ns)


def snippet_around(text: str, start: int, end: int, width: int = 70) -> str:
    """Bir eşleşmenin çevresinden kısa, tek satırlık alıntı üretir."""
    left = max(0, start - width)
    right = min(len(text), end + width)
    piece = " ".join(text[left:right].split())
    if left > 0:
        piece = "…" + piece
    if right < len(text):
        piece = piece + "…"
    return piece


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def display_path(path) -> str:
    """Dosya yolunu proje klasörüne göre kısaltır; proje dışındaysa (ör. yayındaki /data) tam yol."""
    from jobmatch.core.config import BASE_DIR

    try:
        return str(path.relative_to(BASE_DIR))
    except ValueError:
        return str(path)
