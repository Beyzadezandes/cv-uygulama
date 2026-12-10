"""İlanın süresi geçmiş mi?

Kaynak son başvuru tarihini veriyorsa (Kariyer Kapısı) o kullanılır; vermiyorsa ilan
metnindeki "Son başvuru tarihi: 15.12.2026" gibi ifadelerden okunur. Tarih hiç yoksa
ilanın yaşı ve kaynakta en son ne zaman görüldüğü "süresi geçmiş olabilir" uyarısı için
kullanılır.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Optional, Tuple

#: Kaynakta bu kadar gündür görünmeyen ilan muhtemelen kaldırılmıştır.
STALE_UNSEEN_DAYS = 10
#: Tarih bilgisi olmayan ilan bu kadar gün sonra "süresi geçmiş olabilir" sayılır.
STALE_AGE_DAYS = 45

_DATE = r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})"
_ISO = r"(\d{4})-(\d{2})-(\d{2})"
_LABELS = (
    r"son\s+ba[sş]vuru(?:\s+tarihi)?",
    r"ba[sş]vuru\s+biti[sş](?:\s+tarihi)?",
    r"ilan\s+biti[sş](?:\s+tarihi)?",
    r"application\s+deadline",
    r"deadline",
    r"apply\s+by",
    r"closing\s+date",
)
_TEXT_PATTERNS = [
    re.compile(rf"(?:{label})\s*[:\-–]?\s*(?:{_DATE}|{_ISO})", re.IGNORECASE) for label in _LABELS
]
# Kariyer Kapısı açıklaması: "Başvuru: 01.12.2026 – 15.12.2026"
_RANGE = re.compile(rf"ba[sş]vuru\s*:\s*{_DATE}\s*[–-]\s*{_DATE}", re.IGNORECASE)


def _iso(day: int, month: int, year: int) -> str:
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return ""


def normalize_date(value: str) -> str:
    """"2026-12-06T23:59:00", "06.12.2026" → "2026-12-06"; tanınmazsa ""."""
    text = (value or "").strip()
    match = re.match(_ISO, text)
    if match:
        return _iso(int(match.group(3)), int(match.group(2)), int(match.group(1)))
    match = re.match(_DATE, text)
    if match:
        return _iso(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    return ""


def deadline_from_text(text: str) -> str:
    """İlan metninden son başvuru tarihini (YYYY-AA-GG) çıkarır; yoksa ""."""
    if not text:
        return ""
    match = _RANGE.search(text)
    if match:
        return _iso(int(match.group(4)), int(match.group(5)), int(match.group(6)))
    for pattern in _TEXT_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        if match.group(1):
            return _iso(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        return _iso(int(match.group(6)), int(match.group(5)), int(match.group(4)))
    return ""


def is_expired(expires_at: str, today: Optional[str] = None) -> bool:
    day = normalize_date(expires_at)
    return bool(day) and day < (today or date.today().isoformat())


def _days_since(stamp: str, now: datetime) -> Optional[float]:
    if not stamp:
        return None
    try:
        moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return (now - moment) / timedelta(days=1)


def expiry_state(
    expires_at: str, created_at: str = "", last_seen_at: str = "", now: Optional[datetime] = None
) -> Tuple[str, str]:
    """("active" | "expired" | "stale", açıklama)."""
    now = now or datetime.now(timezone.utc)
    day = normalize_date(expires_at)
    if day:
        if day < now.date().isoformat():
            return "expired", f"Son başvuru tarihi geçti ({day})."
        return "active", f"Son başvuru: {day}"
    unseen = _days_since(last_seen_at, now)
    if unseen is not None and unseen >= STALE_UNSEEN_DAYS:
        return "stale", f"{int(unseen)} gündür kaynakta görünmüyor; kaldırılmış olabilir."
    age = _days_since(created_at, now)
    if age is not None and age >= STALE_AGE_DAYS:
        return "stale", f"{int(age)} gün önce eklendi; süresi geçmiş olabilir."
    return "active", ""
