"""Referans Ana CV yönetimi.

Ana CV "değişmez referans" olarak tutulur: burada yalnızca kullanıcının panelden
yaptığı düzeltmeler ve yüklenen metin kaydedilir. AI katmanı bu kaydı okur,
asla değiştirmez.
"""
from __future__ import annotations

import re
from typing import List, Optional

from models import (
    ActivityItem,
    BaseCV,
    CertificationItem,
    ContactInfo,
    EducationItem,
    ExperienceItem,
    LanguageItem,
    ProjectItem,
)
from skills import split_skill_list
from storage import Storage

SECTION_ALIASES = {
    "education": [
        "egitim", "eğitim", "egitim bilgileri", "eğitim bilgileri", "education", "ogrenim", "öğrenim",
        "akademik", "akademik gecmis", "akademik geçmiş", "egitim gecmisi", "eğitim geçmişi",
    ],
    "experience": [
        "deneyim", "deneyimler", "is deneyimi", "iş deneyimi", "is tecrubesi", "iş tecrübesi", "tecrube",
        "tecrübe", "experience", "work experience", "work history", "employment", "calisma", "çalışma",
        "staj", "stajlar", "kariyer", "professional experience", "employment history", "internships",
        "internship",
    ],
    "projects": [
        "projeler", "proje", "project", "projects", "projelerim", "portfolio", "portfolyo",
        "personal projects", "academic projects", "selected projects",
    ],
    "skills": [
        "yetkinlikler", "yetkinlik", "teknik yetkinlikler", "skills", "technical skills", "beceriler",
        "teknik beceriler", "yetenekler", "teknik bilgiler", "bilgisayar bilgisi", "core competencies",
        "competencies", "tech stack",
    ],
    "certifications": [
        "sertifikalar", "sertifika", "certifications", "certificates", "egitimler", "kurslar",
        "sertifikasyonlar", "belgeler", "courses", "trainings", "licenses", "coursework",
        "relevant coursework",
    ],
    "languages": ["diller", "languages", "yabanci dil", "yabancı dil", "yabanci diller", "yabancı diller"],
    "activities": [
        "gonulluluk", "gönüllülük", "gonullu calismalar", "gönüllü çalışmalar", "etkinlikler", "etkinlik",
        "aktiviteler", "sosyal aktiviteler", "sosyal sorumluluk", "volunteer", "volunteering", "activities",
        "extracurricular", "odul", "ödül", "oduller", "ödüller", "basarilar", "başarılar", "awards",
        "honors", "honours", "achievements", "hackathons", "memberships", "leadership",
        "yarismalar", "yarışmalar", "katildigim programlar", "katıldığım programlar", "uyelikler", "üyelikler",
    ],
    "summary": [
        "ozet", "özet", "summary", "hakkimda", "hakkında", "profil", "profile", "about", "kariyer hedefi",
        "objective", "professional summary", "career objective", "about me", "profile summary",
    ],
    "contact": [
        "iletisim", "iletişim", "iletisim bilgileri", "iletişim bilgileri", "contact", "kisisel bilgiler",
        "kişisel bilgiler", "contact information", "personal information", "personal details",
    ],
}

#: Tanınmayan ama başlık olduğu açık bölümler (gönüllülük, hobiler, referanslar…).
OTHER_SECTION = "other"

_BULLET_RE = re.compile(r"^\s*[•●▪■◦‣►➢➤✓✔*·\-–—]\s*")
_SEPARATOR_RE = re.compile(r"^[\s_\-=*─━•.·~]{3,}$")
_HEADING_TEXT_RE = re.compile(r"^[A-Za-zÇĞİIÖŞÜçğıiöşüÂâÎîÛû\s/&()+\-]{2,60}$")
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE_RE = re.compile(r"^\+?[\d\s()\-./]{10,}$")
_URL_RE = re.compile(r"(?:https?://|www\.)\S+|\b[\w-]+\.(?:com|net|org|io|dev|me|app)(?:/\S*)?\b", re.I)

_MONTHS = (
    r"ocak|şubat|subat|mart|nisan|mayıs|mayis|haziran|temmuz|ağustos|agustos|eylül|eylul|ekim|kasım|kasim|"
    r"aralık|aralik|january|february|march|april|may|june|july|august|september|october|november|december|"
    r"jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec|oca|şub|nis|haz|tem|ağu|eyl|eki|kas|ara"
)
_POINT = (
    rf"(?:(?:{_MONTHS})\.?\s+|\d{{1,2}}\s*[./]\s*)?(?:19|20)\d{{2}}"
    r"(?:[-./](?:0?[1-9]|1[0-2])(?!\d))?"  # ISO biçimi: "2022-09"
)
_ONGOING = (
    r"devam\s*ediyor|devam|halen|hâlâ|hala|günümüz|gunumuz|şu\s*an|su\s*an|present|current|now|ongoing|"
    r"in\s*progress|to\s*date|today"
)
_DATE_RE = re.compile(
    rf"(?P<start>{_POINT})(?:\s*(?:[-–—]|to|ile)\s*(?P<end>{_POINT}|{_ONGOING}))?",
    re.I,
)
_COMPANY_HINT_RE = re.compile(
    r"\b(a\.?ş|ltd|şti|sti|şirketi|sirketi|holding|belediyesi|üniversitesi|universitesi|bakanlığı|"
    r"bakanligi|müdürlüğü|mudurlugu|bankası|bankasi|inc|llc|gmbh|corp|teknoloji|technologies|group|grup)\b",
    re.I,
)
#: Unvan sözcükleri: "Unvan — Şirket" mi "Şirket — Unvan" mı ayırt etmek için.
_TITLE_HINT_RE = re.compile(
    r"\b(intern|internship|analyst|engineer|developer|manager|specialist|consultant|assistant|designer|"
    r"scientist|lead|director|officer|coordinator|researcher|architect|administrator|technician|teacher|"
    r"associate|representative|executive|trainee|programmer|stajyer|mühendis\w*|muhendis\w*|uzman\w*|"
    r"geliştirici|gelistirici|yönetici\w*|yonetici\w*|müdür\w*|mudur\w*|asistan\w*|tasarımcı\w*|"
    r"tasarimci\w*|koordinatör\w*|koordinator\w*|araştırmacı\w*|arastirmaci\w*|danışman\w*|danisman\w*|"
    r"analist\w*|teknisyen\w*|öğretmen\w*|ogretmen\w*|sorumlu\w*|temsilci\w*|direktör\w*|direktor\w*)\b",
    re.I,
)
_INSTITUTION_HINT_RE = re.compile(
    r"\b(university|universität|università|college|school|institute|academy|polytechnic|hochschule|"
    r"üniversite\w*|universite\w*|lise\w*|okul\w*|enstitü\w*|enstitu\w*|fakülte\w*|fakulte\w*|"
    r"akademi\w*|kolej\w*)\b",
    re.I,
)
#: Açıklama cümlesi gibi başlayan satırlar ("Developed …", "Implementing …", "Geliştirdim …").
_ACTION_START_RE = re.compile(
    r"^[A-ZÇĞİÖŞÜ][a-zçğıöşü]+(?:ed|ing|dım|dim|dum|düm|tım|tim|tum|tüm)\b"
)
#: PDF'lerde "·" / "–" ayırıcıları bazen U+0001 ya da U+FFFD olarak çıkar.
_BROKEN_SEP_RE = re.compile(r"(?:(?<=\s)|^)[\x01�](?=\s|$)")
_LANGUAGE_LEVEL_RE = re.compile(
    r"^(a1|a2|b1|b2|c1|c2|başlangıç|baslangic|orta|iyi|ileri|çok iyi|cok iyi|anadil|ana dil|akıcı|akici|"
    r"mesleki|native|fluent|beginner|elementary|intermediate|upper[- ]intermediate|advanced|proficient)\b",
    re.I,
)


def _fold_tr(value: str) -> str:
    """Türkçe büyük/küçük harf farkını ve i/ı ayrımını yok sayan karşılaştırma anahtarı.

    Python'da "İ".lower() → "i̇" (birleşik nokta) olduğundan "YETKİNLİKLER" gibi
    büyük harfli başlıklar düz `lower()` ile eşleşmez.
    """
    folded = value.strip().replace("İ", "i").replace("I", "i").lower().replace("̇", "")
    return folded.translate(_TR_FOLD)


_TR_FOLD = str.maketrans("ıçğöşüâîû", "icgosuaiu")


def _letters(value: str) -> List[str]:
    return [c for c in value if c.isalpha()]


def _is_upper(value: str) -> bool:
    letters = _letters(value)
    return len(letters) >= 2 and all(c.isupper() for c in letters)


def _is_title_case(value: str) -> bool:
    connectors = {"ve", "and", "of", "ile", "&", "/"}
    words = [w for w in re.split(r"[\s/&()+\-]+", value) if w]
    return bool(words) and all(w[0].isupper() or w.lower() in connectors for w in words)


def _heading_text(line: str) -> Optional[str]:
    """Satır bir başlık olabilecek biçimdeyse sadeleştirilmiş başlığı döndürür."""
    text = re.sub(r"^#{1,6}\s*", "", line.strip()).strip("*").strip().rstrip(":").strip()
    if not text or _BULLET_RE.match(line) or not _HEADING_TEXT_RE.match(text):
        return None
    if re.search(r"\s[-–—]\s", text):  # "Şirket - Unvan" bir kayıt satırıdır, başlık değil.
        return None
    return text


def _match_section(title: str) -> str:
    """Başlığı bilinen bir bölüme eşler; en uzun eşleşen takma ad kazanır."""
    joined = " ".join(re.findall(r"[a-z]+", _fold_tr(title)))
    if not joined:
        return ""
    words = joined.split()
    # Tamamı büyük harf (≤5 kelime) ya da Baş Harfleri Büyük (≤3 kelime) satırlarda
    # başlık içinde tam kelime olarak geçen anahtar kelimeye de izin verilir
    # ("PROFESYONEL ÖZET", "Yetkinlikler & Araçlar"); "Stajyer" ≠ "staj".
    loose = (_is_upper(title) and len(words) <= 5) or (_is_title_case(title) and len(words) <= 3)
    best_key, best_len = "", 0
    for key, aliases in SECTION_ALIASES.items():
        for alias in aliases:
            folded = _fold_tr(alias)
            hit = joined == folded
            if not hit and loose:
                hit = re.search(rf"(?:^| ){re.escape(folded)}(?: |$)", joined) is not None
            if hit and len(folded) > best_len:
                best_key, best_len = key, len(folded)
    return best_key


def _normalize_heading(title: str) -> str:
    return _match_section(title)


def _is_unknown_heading(title: str) -> bool:
    words = [w for w in re.split(r"[\s/&()+\-]+", title) if w]
    return _is_upper(title) and len(_letters(title)) >= 6 and (len(words) >= 2 or "&" in title)


# --------------------------------------------------------------------------- #
# Tarih / kayıt başlığı yardımcıları
# --------------------------------------------------------------------------- #
def _find_date(text: str) -> Optional["re.Match[str]"]:
    matches = list(_DATE_RE.finditer(text))
    return matches[-1] if matches else None


def _strip_date(text: str, match: "re.Match[str]") -> str:
    rest = text[: match.start()] + " " + text[match.end():]
    rest = re.sub(r"\(\s*\)|\[\s*\]", " ", rest)
    return rest.strip(" \t|,;:-–—()[]")


def _is_date_line(text: str) -> bool:
    match = _find_date(text)
    return bool(match) and len(_letters(_strip_date(text, match))) < 2


def _is_entry_header(text: str) -> bool:
    """"Unvan | 2021 - 2024" ya da "Şirket — Unvan (2021-2024)" gibi kayıt başlıkları."""
    if not text or _BULLET_RE.match(text) or len(text.split()) > 14:
        return False
    match = _find_date(text)
    if not match or len(_letters(_strip_date(text, match))) < 2:
        return False
    if "|" in text:
        return True
    tail = text[match.end():].strip(" )]")
    return tail == ""


def _split_labels(text: str) -> tuple[List[str], str]:
    """Başlıktaki parçaları ve kullanılan ayırıcıyı döndürür."""
    for sep, pattern in (("|", r"\s*\|\s*"), ("@", r"\s+@\s+|\s+at\s+"), ("-", r"\s+[-–—]\s+"), (",", r"\s*,\s*")):
        parts = [p.strip() for p in _split_outside_parens(text, pattern) if p.strip()]
        if len(parts) > 1:
            return parts, sep
    return ([text.strip()] if text.strip() else []), ""


def _split_outside_parens(text: str, pattern: str) -> List[str]:
    """`re.split` gibi, ancak parantez içindeki ayırıcıları yok sayar."""
    parts: List[str] = []
    start = 0
    for match in re.finditer(pattern, text):
        head = text[: match.start()]
        if head.count("(") > head.count(")"):
            continue
        parts.append(text[start: match.start()])
        start = match.end()
    parts.append(text[start:])
    return parts


def _date_range(match: Optional["re.Match[str]"]) -> tuple[str, str]:
    if not match:
        return "", ""
    start = (match.group("start") or "").strip()
    end = (match.group("end") or "").strip()
    return start, end


# --------------------------------------------------------------------------- #
# Satır birleştirme: PDF'ten gelen kırık satırları tek madde/satır yapar
# --------------------------------------------------------------------------- #
def _merge_wrapped(lines: List[str]) -> List[tuple[str, bool]]:
    """Satırları (metin, madde_mi) çiftlerine çevirir; boş satır ("", False) olarak kalır."""
    out: List[tuple[str, bool]] = []
    for raw in lines:
        text = raw.strip()
        if not text:
            out.append(("", False))
            continue
        if _BULLET_RE.match(text) and len(text) > 2:
            out.append((_BULLET_RE.sub("", text, count=1).strip(), True))
            continue
        if out and out[-1][0] and not _is_entry_header(text) and not _is_date_line(text):
            prev, prev_bullet = out[-1]
            words = text.split()
            prev_words = prev.split()
            ends_sentence = bool(re.search(r"[.!?;:]$", prev))
            joinable = False
            if text[0].islower():
                joinable = True
            elif not prev_bullet and prev.endswith(":") and len(prev_words) > 3 and len(words) <= 3 and ":" not in text:
                joinable = True  # "… | Course :" / "Computer Vision"
            elif prev_bullet and not ends_sentence and (text.endswith(".") or len(words) <= 2):
                joinable = True
            elif (
                not prev_bullet
                and not _is_entry_header(prev)
                and not ends_sentence
                and len(words) <= 2
                and len(prev_words) >= 4
                and ":" not in text
                and not prev.endswith(",")
                # "Proje Adı" + "Sapienza University": iki ayrı başlık satırı birleştirilmez.
                and not (
                    _is_title_case(text)
                    and (_INSTITUTION_HINT_RE.search(text) or _COMPANY_HINT_RE.search(text))
                    and not _INSTITUTION_HINT_RE.search(prev)
                )
            ):
                joinable = True
            if joinable:
                glue = "" if prev.endswith("-") and not prev.endswith(" -") else " "
                out[-1] = (prev + glue + text, prev_bullet)
                continue
        out.append((text, False))
    return out


def _non_empty(merged: List[tuple[str, bool]]) -> List[tuple[str, bool]]:
    return [(t, b) for t, b in merged if t]


def _blocks(merged: List[tuple[str, bool]]) -> List[List[tuple[str, bool]]]:
    blocks: List[List[tuple[str, bool]]] = []
    current: List[tuple[str, bool]] = []
    for text, bullet in merged:
        if not text:
            if current:
                blocks.append(current)
                current = []
            continue
        current.append((text, bullet))
    if current:
        blocks.append(current)
    return blocks


def _entries(merged: List[tuple[str, bool]]) -> List[List[tuple[str, bool]]]:
    """Kayıt başlıklarına göre böler; başlık yoksa boş satırlarla ayrılmış bloklara düşer."""
    items = _non_empty(merged)
    if not any(not b and _is_entry_header(t) for t, b in items):
        return _blocks(merged)
    entries: List[List[tuple[str, bool]]] = []
    for text, bullet in items:
        if not bullet and _is_entry_header(text):
            entries.append([(text, bullet)])
        elif entries:
            entries[-1].append((text, bullet))
        else:
            entries.append([(text, bullet)])
    return entries


# --------------------------------------------------------------------------- #
# Bölüm ayrıştırıcıları
# --------------------------------------------------------------------------- #
def _looks_like_name(text: str) -> bool:
    """"Ayşe Örnek", "JOHN A. SMITH" gibi 2–4 kelimelik ad soyad satırı mı?"""
    words = text.split()
    if not 2 <= len(words) <= 4 or len(text) > 45 or _match_section(text):
        return False
    if _TITLE_HINT_RE.search(text) or _INSTITUTION_HINT_RE.search(text):
        return False
    return all(re.fullmatch(r"[^\W\d_][^\W\d_.'’\-]*\.?(?:[-'’][^\W\d_]+)*", w) and w[0].isupper() for w in words)


def _url_kind(value: str) -> str:
    lowered = value.lower()
    if "linkedin" in lowered:
        return "linkedin"
    if "github" in lowered:
        return "github"
    if _URL_RE.search(value) and not _EMAIL_RE.search(value):
        return "website"
    return ""


def _parse_contact(cv: BaseCV, lines: List[str], is_header: bool) -> None:
    info = cv.contact_info
    last = ""
    for raw in lines:
        line = _BULLET_RE.sub("", raw.strip(), count=1).strip() if raw.strip() else ""
        if not line or _SEPARATOR_RE.match(line):
            continue
        parts = [p.strip() for p in re.split(r"\s+[|•·◦▪–—]\s+|\s{3,}|\s*\|\s*", line) if p.strip()]
        # E-posta/telefon içeren satırdaki etiketsiz kısa parçalar konumdur ("… · İstanbul").
        has_contact = any(_EMAIL_RE.search(p) or _PHONE_RE.match(p) for p in parts)
        for part in parts:
            labelled = re.match(r"^(?P<label>[A-Za-zÇĞİIÖŞÜçğıiöşü .\-]{2,20})\s*:\s*(?P<value>(?!//).+)$", part)
            label = _fold_tr(labelled.group("label")) if labelled else ""
            value = labelled.group("value").strip() if labelled else part
            lowered = part.lower()
            email = _EMAIL_RE.search(part)
            if email:
                info.email = info.email or email.group(0)
                last = "email"
            elif _url_kind(part) in ("linkedin", "github"):
                # Yalnızca "LinkedIn" yazısı (bağlantısız) adres sayılmaz.
                kind = _url_kind(part)
                if "/" in value or "." in value:
                    setattr(info, kind, getattr(info, kind) or value)
                last = kind
            elif label.startswith(("tel", "phone", "gsm", "cep", "mobil", "mobile")) or (
                not labelled and _PHONE_RE.match(part) and len(re.sub(r"\D", "", part)) >= 10
            ):
                info.phone = info.phone or value
                last = "phone"
            elif label.startswith(("adres", "address", "konum", "location", "sehir", "şehir", "il", "ikamet")):
                info.location = value if not info.location else info.location
                last = "location"
            elif label.startswith(("web", "site", "portfolyo", "portfolio")) or (not labelled and _URL_RE.search(part)):
                info.website = info.website or value
                last = "website"
            elif not labelled and last == "location":
                info.location = f"{info.location}, {part}"
            elif is_header and not cv.full_name and _looks_like_name(part) and not has_contact:
                cv.full_name = part
                last = ""
            elif (
                not labelled
                and has_contact
                and not info.location
                and len(part.split()) <= 4
                and not re.search(r"\d", part)
            ):
                info.location = part
                last = "location"
            else:
                last = ""


def _parse_summary(merged: List[tuple[str, bool]]) -> str:
    paragraphs: List[str] = []
    current: List[str] = []
    for text, bullet in merged:
        if not text:
            if current:
                paragraphs.append(" ".join(current))
                current = []
            continue
        current.append(f"• {text}" if bullet else text)
    if current:
        paragraphs.append(" ".join(current))
    return "\n\n".join(paragraphs).strip()


def _parse_experience(merged: List[tuple[str, bool]]) -> List[ExperienceItem]:
    result: List[ExperienceItem] = []
    for entry in _entries(merged):
        if not entry:
            continue
        item = ExperienceItem(id=f"exp_{len(result) + 1}")
        header, _ = entry[0]
        date = _find_date(header) if _is_entry_header(header) else None
        item.start_date, item.end_date = _date_range(date)
        labels, sep = _split_labels(_strip_date(header, date) if date else header)
        if len(labels) >= 2:
            first, second = labels[0], labels[1]
            company_first = sep == "-" or (bool(_COMPANY_HINT_RE.search(first)) and not _COMPANY_HINT_RE.search(second))
            # İngilizce CV'lerde yaygın "Unvan — Şirket": unvan sözcüğü hangi taraftaysa o unvandır.
            if _TITLE_HINT_RE.search(first) and not _TITLE_HINT_RE.search(second):
                company_first = False
            elif _TITLE_HINT_RE.search(second) and not _TITLE_HINT_RE.search(first):
                company_first = True
            if sep == "@":
                company_first = False
            item.company, item.title = (first, second) if company_first else (second, first)
            if len(labels) > 2:
                item.location = labels[2]
            elif sep != "," and "," in item.company:
                # "Departman, Şirket, Ülke" → şirket ve konum; departman unvana eklenir.
                parts = [p.strip() for p in item.company.split(",") if p.strip()]
                if len(parts) >= 3:
                    item.location = parts[-1]
                    item.company = parts[-2]
                    item.title = f"{item.title} ({', '.join(parts[:-2])})"
                elif len(parts) == 2:
                    item.company, item.location = parts
        elif labels:
            item.title = labels[0]
        bullets: List[str] = []
        for text, bullet in entry[1:]:
            if bullet:
                bullets.append(text)
            elif _is_date_line(text) and not item.start_date:
                item.start_date, item.end_date = _date_range(_find_date(text))
            elif not item.company and not bullets:
                company, _, location = text.partition(",")
                item.company = company.strip()
                if location.strip() and not item.location:
                    item.location = location.strip()
            elif not item.location and not bullets and len(text) < 60 and "," in text:
                item.location = text
            else:
                bullets.append(text)
        item.bullets = bullets
        result.append(item)
    return result


def _parse_education(merged: List[tuple[str, bool]]) -> List[EducationItem]:
    result: List[EducationItem] = []
    for entry in _entries(merged):
        if not entry:
            continue
        header, _ = entry[0]
        date = _find_date(header) if _is_entry_header(header) else None
        labels, sep = _split_labels(_strip_date(header, date) if date else header)
        # "Derece, Bölüm — Üniversite" (İngilizce sıra): okul adını içeren parça kurumdur.
        if len(labels) > 1 and sep != "," and _INSTITUTION_HINT_RE.search(labels[1]) and not _INSTITUTION_HINT_RE.search(labels[0]):
            labels[0], labels[1] = labels[1], labels[0]
        item = EducationItem(institution=labels[0] if labels else header)
        if len(labels) > 1:
            item.degree = labels[1]
            degree, comma, field = item.degree.partition(",")
            if comma and field.strip() and re.search(
                r"degree|bachelor|master|b\.?sc|m\.?sc|ph\.?d|lisans|yüksek|doktora|önlisans|diploma|mba", degree, re.I
            ):
                item.degree, item.field = degree.strip(), field.strip()
        item.start_date, item.end_date = _date_range(date)
        for text, _bullet in entry[1:]:
            if _is_date_line(text) and not item.end_date:
                start, end = _date_range(_find_date(text))
                item.start_date, item.end_date = (start, end) if end else (item.start_date, start)
            elif not item.degree:
                item.degree = text
            elif not item.field and re.search(r"(bölüm|bolum|program|fakülte|fakulte|lisans|major)", text, re.I):
                item.field = text
            else:
                item.description = (item.description + " " + text).strip()
        result.append(item)
    return result


def _split_glued_project_headers(items: List[tuple[str, bool]]) -> List[tuple[str, bool]]:
    """"…açıklama sonu. (MSc Thesis) Proje" + "Adı | Okul" → başlık ayrı satıra alınır.

    Madde imleri kaybolmuş PDF'lerde sonraki projenin adı önceki açıklamanın
    sonuna yapışabilir.
    """
    out = list(items)
    for i in range(len(out) - 1):
        text, bullet = out[i]
        nxt, nxt_bullet = out[i + 1]
        if "|" not in nxt or nxt.rstrip().endswith("."):
            continue
        for match in reversed(list(re.finditer(r"[.!?]\s+(?=[(A-ZÇĞİÖŞÜ])", text))):
            tail = text[match.end():]
            if len(tail.split()) <= 8 and tail.count("(") == tail.count(")") and not tail.endswith("."):
                out[i] = (text[: match.start() + 1], bullet)
                out[i + 1] = (f"{tail} {nxt}", nxt_bullet)
                break
    return out


def _looks_like_description(text: str) -> bool:
    return (
        text[0].islower()
        or text[0].isdigit()
        or bool(_ACTION_START_RE.match(text))
        or text.rstrip().endswith((".", ",", ";"))
        or len(text.split()) > 12
    )


def _parse_projects(merged: List[tuple[str, bool]]) -> List[ProjectItem]:
    result: List[ProjectItem] = []
    current: Optional[ProjectItem] = None
    items = _split_glued_project_headers(_non_empty(merged))
    has_bullets = any(b for _, b in items)
    expecting_role = False
    for text, bullet in items:
        if bullet and current is not None:
            current.bullets.append(text)
            expecting_role = False
            continue
        if not bullet and current is not None and not has_bullets:
            # Madde imi yok (PDF): "Ad" → (bağlam: "Kişisel Proje") → açıklama satırları.
            if expecting_role and len(text.split()) <= 6 and not _looks_like_description(text):
                current.role = text
                expecting_role = False
                continue
            expecting_role = False
            starts_new = "|" in text and not text.rstrip().endswith(".")
            if not starts_new and (_looks_like_description(text) or not (current.bullets or current.role)):
                if _is_date_line(text) and not current.period:
                    current.period = text
                else:
                    current.bullets.append(text)
                continue
        if bullet:
            # Başlıksız madde: "Proje Adı: açıklama" → ayrı proje.
            name, sep, desc = text.partition(":")
            if not sep or len(name) > 60:
                name, desc = text, ""
            result.append(
                ProjectItem(id=f"prj_{len(result) + 1}", name=name.strip(), bullets=[desc.strip()] if desc.strip() else [])
            )
            continue
        if current is not None and _is_date_line(text) and not current.period:
            current.period = text
            continue
        date = _find_date(text) if _is_entry_header(text) else None
        labels, _ = _split_labels(_strip_date(text, date) if date else text)
        links = [p for p in labels[1:] if _URL_RE.search(p) or _fold_tr(p) in ("github", "link", "demo")]
        labels = [labels[0]] + [p for p in labels[1:] if p not in links] if labels else labels
        current = ProjectItem(id=f"prj_{len(result) + 1}", name=labels[0] if labels else text)
        if len(labels) > 1:
            current.role = " | ".join(labels[1:])
        for link in links:
            if _URL_RE.search(link):
                current.link = current.link or link
        if date:
            current.period = date.group(0).strip()
        expecting_role = len(labels) <= 1
        result.append(current)
    return result


def _split_category(text: str) -> tuple[str, str]:
    """"Yazılım: React, Python" → ("Yazılım", "React, Python")."""
    label, sep, rest = text.partition(":")
    if sep and rest.strip() and len(label) <= 30 and "," not in label and len(label.split()) <= 4:
        return label.strip(), rest.strip()
    return "", text


def _is_language_label(label: str) -> bool:
    return _fold_tr(label).startswith(("dil", "yabanci dil", "language"))


def _is_hobby_label(label: str) -> bool:
    return _fold_tr(label).startswith(("hobi", "hobby", "hobbies", "ilgi alan", "interests"))


def _parse_language_items(text: str) -> List[LanguageItem]:
    items: List[LanguageItem] = []
    for chunk in [c.strip() for c in re.split(r"[,;]", text) if c.strip()]:
        match = re.match(r"^(?P<name>[^():\-–—]+?)\s*(?:\((?P<p>[^)]*)\)|[:\-–—]\s*(?P<d>.+))?$", chunk)
        if not match:
            items.append(LanguageItem(name=chunk))
            continue
        level = (match.group("p") or match.group("d") or "").strip()
        items.append(LanguageItem(name=match.group("name").strip(), level=level))
    return items


def _parse_languages(merged: List[tuple[str, bool]], strict: bool) -> List[LanguageItem]:
    """`strict`: yalnızca "Diller:" etiketli satırlar okunur (tanınmayan bölümler için)."""
    result: List[LanguageItem] = []
    for text, _bullet in _non_empty(merged):
        label, content = _split_category(text)
        if label:
            if _is_language_label(label):
                result.extend(_parse_language_items(content))
            elif not strict and _LANGUAGE_LEVEL_RE.match(content):
                result.append(LanguageItem(name=label, level=content))  # "English: Fluent"
            continue  # "Hobiler: …" gibi başka etiketler dil değildir.
        if strict:
            continue
        if result and not result[-1].level and _LANGUAGE_LEVEL_RE.match(text):
            result[-1].level = text
            continue
        result.extend(_parse_language_items(text))
    return result


def _parse_skills(merged: List[tuple[str, bool]]) -> List[str]:
    skills: List[str] = []
    # Virgüllü liste satır sonunda bölündüyse ("LLM API" / "Integration, …") satırları birleştir.
    lines: List[tuple[str, bool]] = []
    for text, bullet in _non_empty(merged):
        if lines and not bullet and "," in lines[-1][0] and "," in text and not _split_category(text)[0]:
            lines[-1] = (f"{lines[-1][0]} {text}", lines[-1][1])
            continue
        lines.append((text, bullet))
    for text, _bullet in lines:
        label, content = _split_category(text)
        if label and (_is_language_label(label) or _is_hobby_label(label)):
            continue
        for skill in split_skill_list(content):
            if skill not in skills:
                skills.append(skill)
    return skills


def _parse_certifications(merged: List[tuple[str, bool]]) -> List[CertificationItem]:
    blocks = _blocks(merged)
    result: List[CertificationItem] = []
    # Eski biçim: her sertifika boş satırla ayrılmış "ad / kurum / tarih" satırları.
    if blocks and all(len(b) > 1 and not any(bullet for _, bullet in b) for b in blocks) and len(blocks) > 1:
        for block in blocks:
            parts = [t for t, _ in block]
            result.append(
                CertificationItem(name=parts[0], issuer=parts[1] if len(parts) > 1 else "", date=parts[2] if len(parts) > 2 else "")
            )
        return result
    for text, _bullet in _non_empty(merged):
        date = _find_date(text)
        rest = _strip_date(text, date) if date else text
        labels, sep = _split_labels(rest)
        if not date and sep == "," and len(labels) >= 3:
            # "Olasılık & İstatistik, Simülasyon, Veritabanı" → her biri ayrı kurs/sertifika.
            result.extend(CertificationItem(name=label) for label in labels)
            continue
        result.append(
            CertificationItem(
                name=labels[0] if labels else rest,
                issuer=labels[1] if len(labels) > 1 else "",
                date=date.group(0).strip() if date else "",
            )
        )
    return result


def _parse_activities(merged: List[tuple[str, bool]]) -> List[ActivityItem]:
    """Her madde/satır bir etkinlik: "Ad | Kurum | 2026", "Ad (2026)", "Ad: açıklama"."""
    result: List[ActivityItem] = []
    for text, bullet in _non_empty(merged):
        if (
            not bullet
            and result
            and not _is_entry_header(text)
            and "|" not in text
            and (text[0].islower() or text[0].isdigit() or text[0] == "(" or _ACTION_START_RE.match(text))
            and ":" not in text[:40]
        ):
            result[-1].description = (result[-1].description + " " + text).strip()
            continue
        name, sep, description = text.partition(":")
        if not sep or len(name) > 80:
            name, description = text, ""
        date = _find_date(name)
        rest = _strip_date(name, date) if date else name.strip()
        labels, _ = _split_labels(rest) if "|" in rest or " - " in rest else ([rest], "")
        if not date and "|" in rest and len(labels) >= 3:
            # "Gönüllü X | Halk Dansı | Resim": tarihsiz liste → her parça ayrı etkinlik.
            result.extend(ActivityItem(name=label) for label in labels)
            continue
        result.append(
            ActivityItem(
                name=labels[0] if labels else rest,
                organization=labels[1] if len(labels) > 1 else "",
                date=date.group(0).strip() if date else "",
                description=description.strip(),
            )
        )
    return result


def format_activity(item: ActivityItem) -> str:
    """Etkinliği tek satır metne çevirir: "Ad — Kurum (2026): açıklama"."""
    text = " — ".join(p for p in (item.name, item.organization) if p)
    if item.date:
        text += f" ({item.date})"
    if item.description:
        text += f": {item.description}"
    return text.strip()


def parse_cv_text(text: str) -> BaseCV:
    """Serbest metin CV'yi yapılandırılmış `BaseCV` modeline dönüştürür.

    PDF/Word'den çıkan metinlerdeki kırık satırlar birleştirilir; "Unvan | Tarih"
    biçimli kayıt başlıkları ve büyük harfli Türkçe başlıklar tanınır. Bu dönüşüm
    yalnızca bilgi taşıma (parse) amaçlıdır; hiçbir içerik uydurulmaz. Tanınmayan
    bölümler `raw_text` içinde korunur.
    """
    cv = BaseCV(id="base", raw_text=text or "")
    if not text:
        return cv

    lines = _join_broken_lines(
        [
            _BROKEN_SEP_RE.sub("–", line)
            for line in text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ").splitlines()
        ]
    )
    current = ""
    buckets: dict[str, List[str]] = {}
    previous = ""

    for raw_line in lines:
        stripped = raw_line.strip()
        if stripped and _SEPARATOR_RE.match(stripped):
            continue
        title = _heading_text(stripped) if stripped else None
        # Kayıt başlığının hemen altındaki satır genelde şirket/okul adıdır; yalnızca
        # BÜYÜK HARFLİ bilinen bir bölüm adıysa başlık sayılır.
        if (
            title
            and _is_entry_header(previous)
            and not (_is_upper(title) and _match_section(title))
            and not _is_exact_section(title)
        ):
            title = None
        if title:
            key = _match_section(title)
            if key and key == current and not _is_exact_section(title):
                key = ""  # Projeler içinde "Personal Project" bir bağlam satırıdır, yeni başlık değil.
            if not key and current and _is_unknown_heading(title) and not _is_entry_header(previous):
                key = OTHER_SECTION
            if key:
                current = key
                buckets.setdefault(key, [])
                previous = ""
                continue
        buckets.setdefault(current, []).append(stripped)
        if stripped:
            previous = stripped

    _parse_contact(cv, buckets.get("", []), is_header=True)
    _parse_contact(cv, buckets.get("contact", []), is_header=False)

    cv.summary = _parse_summary(_merge_wrapped(buckets.get("summary", [])))
    cv.experience = _parse_experience(_merge_wrapped(buckets.get("experience", [])))
    cv.education = _parse_education(_merge_wrapped(buckets.get("education", [])))
    cv.projects = _parse_projects(_merge_wrapped(buckets.get("projects", [])))
    cv.skills = _parse_skills(_merge_wrapped(buckets.get("skills", [])))
    cv.certifications = _parse_certifications(_merge_wrapped(buckets.get("certifications", [])))
    cv.activities = _parse_activities(_merge_wrapped(buckets.get("activities", [])))

    languages = _parse_languages(_merge_wrapped(buckets.get("languages", [])), strict=False)
    for key in ("skills", "activities", OTHER_SECTION):
        languages.extend(_parse_languages(_merge_wrapped(buckets.get(key, [])), strict=True))
    seen = set()
    for item in languages:
        marker = _fold_tr(item.name)
        if item.name and marker not in seen:
            seen.add(marker)
            cv.languages.append(item)

    if not cv.full_name:
        # Ad soyad yalnızca ad gibi görünen bir satırdan alınır; e-posta/telefon satırı
        # ya da bölüm başlığı ad olarak yazılmaz (PDF'te ad metin olarak yoksa boş kalır).
        for line in buckets.get("", [])[:5]:
            if line and _looks_like_name(line):
                cv.full_name = line
                break

    return cv


def _is_exact_section(title: str) -> bool:
    joined = " ".join(re.findall(r"[a-z]+", _fold_tr(title)))
    return any(joined == _fold_tr(alias) for aliases in SECTION_ALIASES.values() for alias in aliases)


def _join_broken_lines(lines: List[str]) -> List[str]:
    """Parantez içinde satır sonunda bölünmüş kayıtları birleştirir.

    "Analist – Şirket (2016-07 –" + "2016-08)" → tek satır.
    """
    out: List[str] = []
    for line in lines:
        stripped = line.strip()
        if (
            out
            and stripped
            and out[-1].count("(") > out[-1].count(")")
            and ")" in stripped
            and stripped.count("(") < stripped.count(")")
            and len(stripped) <= 60
        ):
            out[-1] = f"{out[-1].rstrip()} {stripped}"
            continue
        out.append(line)
    return out


def _split_blocks(lines: List[str]) -> List[List[str]]:
    """Boş satırlarla ayrılmış bloklara böler; madde imi ile başlayanlar aynı blokta kalır."""
    blocks: List[List[str]] = []
    current: List[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            if current:
                blocks.append(current)
                current = []
            continue
        current.append(stripped)
    if current:
        blocks.append(current)
    return blocks


def base_cv_to_text(cv: BaseCV) -> str:
    """Ana CV'yi düz metne çevirir (ATS ayrıştırıcıları için uygun sadelik)."""
    out: List[str] = []
    if cv.full_name:
        out.append(cv.full_name.upper())
    contact = cv.contact_info
    contact_parts = [p for p in (contact.email, contact.phone, contact.location, contact.linkedin, contact.github) if p]
    if contact_parts:
        out.append(" | ".join(contact_parts))
    if cv.summary:
        out.append("")
        out.append("ÖZET")
        out.append(cv.summary)
    if cv.experience:
        out.append("")
        out.append("DENEYİM")
        for item in cv.experience:
            period = " - ".join(p for p in (item.start_date, item.end_date) if p)
            header = " @ ".join(p for p in (item.title, item.company) if p)
            out.append(f"{header}{f' ({period})' if period else ''}")
            for bullet in item.bullets:
                out.append(f"- {bullet}")
    if cv.projects:
        out.append("")
        out.append("PROJELER")
        for item in cv.projects:
            header = " - ".join(p for p in (item.name, item.role) if p)
            out.append(f"{header}{f' ({item.period})' if item.period else ''}")
            for bullet in item.bullets:
                out.append(f"- {bullet}")
    if cv.education:
        out.append("")
        out.append("EĞİTİM")
        for item in cv.education:
            period = " - ".join(p for p in (item.start_date, item.end_date) if p)
            out.append(f"{item.institution} | {item.degree}{f' ({period})' if period else ''}")
            if item.description:
                out.append(f"- {item.description}")
    if cv.skills:
        out.append("")
        out.append("YETKİNLİKLER")
        out.append(", ".join(cv.skills))
    if cv.certifications:
        out.append("")
        out.append("SERTİFİKALAR")
        for item in cv.certifications:
            out.append(f"- {item.name} ({item.issuer}{', ' + item.date if item.date else ''})")
    if cv.languages:
        out.append("")
        out.append("DİLLER")
        out.append(", ".join(f"{item.name} ({item.level})" if item.level else item.name for item in cv.languages))
    if cv.activities:
        out.append("")
        out.append("GÖNÜLLÜLÜK & ETKİNLİKLER")
        for item in cv.activities:
            out.append(f"- {format_activity(item)}")
    return "\n".join(out).strip() + "\n"


def load_reference_cv(storage: Storage) -> Optional[BaseCV]:
    return storage.get_base_cv("base")


def save_reference_cv(storage: Storage, cv: BaseCV) -> BaseCV:
    return storage.save_base_cv(cv)


# --------------------------------------------------------------------------- #
# Dosyadan metin çıkarma (PDF / Word / düz metin)
# --------------------------------------------------------------------------- #
#: Yüklemede kabul edilen uzantılar.
SUPPORTED_CV_EXTENSIONS = (".pdf", ".docx", ".txt", ".md", ".json")
#: Yükleme boyut sınırı (bayt).
MAX_CV_FILE_BYTES = 10 * 1024 * 1024


class CvFileError(ValueError):
    """Dosya okunamadığında kullanıcıya gösterilecek açıklamayı taşır."""


def _docx_text(raw: bytes) -> str:
    import io

    import docx

    document = docx.Document(io.BytesIO(raw))
    lines: List[str] = []

    # Paragraf ve tabloları belgedeki sırasıyla dolaş; birçok CV şablonu
    # içeriği tablo hücrelerinde tutar.
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    def walk_table(table: "Table") -> None:
        for row in table.rows:
            seen = set()
            for cell in row.cells:
                if id(cell._tc) in seen:  # birleştirilmiş hücre tekrarı
                    continue
                seen.add(id(cell._tc))
                for paragraph in cell.paragraphs:
                    if paragraph.text.strip():
                        lines.append(paragraph.text)
                for inner in cell.tables:
                    walk_table(inner)

    for child in document.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            lines.append(Paragraph(child, document).text)
        elif tag == "tbl":
            walk_table(Table(child, document))
    return "\n".join(lines)


def _pdf_links(reader: object) -> List[str]:
    """PDF'teki tıklanabilir bağlantıların (Link annotation /URI) adresleri."""
    links: List[str] = []
    try:
        for page in reader.pages:  # type: ignore[attr-defined]
            for annot in page.get("/Annots") or []:
                obj = annot.get_object()
                action = obj.get("/A")
                uri = action.get_object().get("/URI") if action is not None else None
                if isinstance(uri, bytes):
                    uri = uri.decode("utf-8", errors="ignore")
                if uri and str(uri) not in links:
                    links.append(str(uri))
    except Exception:  # bozuk annotation metni engellememeli
        pass
    return links


def _docx_links(raw: bytes) -> List[str]:
    """Word belgesindeki köprülerin (hyperlink ilişkileri) adresleri."""
    import io

    import docx

    links: List[str] = []
    try:
        document = docx.Document(io.BytesIO(raw))
        for rel in document.part.rels.values():
            if rel.reltype.endswith("/hyperlink") and rel.is_external and rel.target_ref not in links:
                links.append(rel.target_ref)
    except Exception:
        pass
    return links


def _with_links(text: str, links: List[str]) -> str:
    """Metinde görünmeyen bağlantıları (ör. yalnızca "LinkedIn" yazan köprü) metnin başına ekler.

    `mailto:` adresleri e-posta olarak, diğerleri tek satırlık bağlantı olarak
    eklenir; böylece iletişim ayrıştırıcısı LinkedIn/GitHub/web sitesini bulur.
    """
    extra: List[str] = []
    for link in links:
        value = link.strip()
        if value.lower().startswith("mailto:"):
            value = value[7:].split("?", 1)[0]
        elif value.lower().startswith("tel:"):
            value = value[4:]
        if not value or value in text or value.rstrip("/") in text:
            continue
        if not value.lower().startswith(("http", "www.")) and not _EMAIL_RE.fullmatch(value) and not value.startswith("+"):
            continue
        extra.append(value)
    if not extra:
        return text
    return " | ".join(extra) + "\n" + text


def extract_cv_text(filename: str, raw: bytes) -> str:
    """Yüklenen CV dosyasından düz metin çıkarır.

    PDF, DOCX (Word), TXT/MD ve JSON desteklenir. Eski `.doc` biçimi
    desteklenmez; Word'de "Farklı Kaydet → .docx" ile dönüştürülmelidir.
    """
    import json

    name = (filename or "").lower().strip()
    if not raw:
        raise CvFileError("Dosya boş.")
    if len(raw) > MAX_CV_FILE_BYTES:
        raise CvFileError("Dosya 10 MB sınırını aşıyor.")
    if name.endswith(".doc"):
        raise CvFileError(
            "Eski Word (.doc) biçimi desteklenmiyor. Word'de 'Farklı Kaydet' ile .docx olarak kaydedip tekrar yükleyin."
        )

    if name.endswith(".pdf"):
        try:
            import io

            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(raw))
            text = "\n".join((page.extract_text() or "") for page in reader.pages)
        except Exception as exc:  # pypdf çok çeşitli hatalar fırlatabilir
            raise CvFileError(f"PDF okunamadı: {exc}") from exc
        if not text.strip():
            raise CvFileError(
                "PDF'ten metin çıkarılamadı. Dosya taranmış bir görüntü olabilir; metin tabanlı PDF veya Word dosyası yükleyin."
            )
        return _with_links(text, _pdf_links(reader))
    if name.endswith(".docx"):
        try:
            text = _docx_text(raw)
        except Exception as exc:
            raise CvFileError(f"Word dosyası okunamadı: {exc}") from exc
        if not text.strip():
            raise CvFileError("Dosyadan metin çıkarılamadı.")
        return _with_links(text, _docx_links(raw))
    if name.endswith(".json"):
        try:
            payload = json.loads(raw.decode("utf-8", errors="replace"))
        except ValueError as exc:
            raise CvFileError(f"JSON okunamadı: {exc}") from exc
        text = json.dumps(payload, ensure_ascii=False, indent=2)
    elif name.endswith((".txt", ".md", ".csv")) or "." not in name:
        text = raw.decode("utf-8", errors="replace")
    else:
        raise CvFileError("Desteklenmeyen dosya türü. PDF, Word (.docx) veya metin (.txt) dosyası yükleyin.")

    if not text.strip():
        raise CvFileError("Dosyadan metin çıkarılamadı.")
    return text
