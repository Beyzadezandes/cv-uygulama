"""Kariyer Kapısı "Kariyer Özeti" dökümünü yapılandırılmış CV'ye çevirir.

Bu döküm klasik bir özgeçmiş değildir: bölüm adları "ÖĞRENİM BİLGİLERİ",
"DENEYİM BİLGİLERİ" gibidir; deneyimler "Bordro Başlangıç" → "2025/07" gibi
etiket/değer satırlarıyla, projeler ve eğitimler sekmeyle ayrılmış tablolarla
yazılır. Yalnızca bu biçim tanındığında devreye girer; diğer CV'ler genel
ayrıştırıcıdan geçer. Hiçbir içerik uydurulmaz.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from jobmatch.core.models import (
    ActivityItem,
    BaseCV,
    CertificationItem,
    EducationItem,
    ExperienceItem,
    LanguageItem,
    ProjectItem,
)
from jobmatch.cv.skills import split_skill_list

_KNOWN = {
    "KARİYER ÖZETİ": "",
    "KİŞİSEL BİLGİLER": "personal",
    "İLETİŞİM BİLGİLERİ": "personal",
    "ÖĞRENİM BİLGİLERİ": "education",
    "EĞİTİM BİLGİLERİ": "education",
    "DENEYİM BİLGİLERİ": "experience",
    "SINAV BİLGİLERİ": "exams",
    "YABANCI DİL BİLGİLERİ": "languages",
    "PROGRAM BİLGİLERİ": "programs",
    "BİLGİSAYAR BİLGİLERİ": "programs",
    "PROJE BİLGİLERİ": "projects",
    "ONUR/ÖDÜL BİLGİLERİ": "awards",
    "SEMİNER/EĞİTİM BİLGİLERİ": "trainings",
    "SERTİFİKA BİLGİLERİ": "trainings",
    "DİĞER BİLGİLER": "other",
    "REFERANS BİLGİLERİ": "references",
}
_EMPTY_RE = re.compile(r"^kay[ıi]t bulunmamaktad[ıi]r\.?$", re.I)
_DATE_RANGE_RE = re.compile(
    r"^(?P<start>\d{1,2}/\d{1,2}/\d{4}|\d{4}/\d{1,2}|\d{1,2}/\d{4}|\d{4})\s*[–—-]\s*"
    r"(?P<end>\d{1,2}/\d{1,2}/\d{4}|\d{4}/\d{1,2}|\d{1,2}/\d{4}|\d{4}|devam ediyor|halen|günümüz)?\s*$",
    re.I,
)
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_LEVEL_RE = re.compile(r"seviye|\b\d+\s*(yıl|yil|ay|gün)\b|başlangıç|orta|ileri|uzman|temel", re.I)
_EXP_LABELS = {
    "deneyim türü": "type",
    "hizmet gün sayısı": "days",
    "bordro başlangıç": "start",
    "bordro bitiş": "end",
    "başlangıç tarihi": "start",
    "bitiş tarihi": "end",
}
_EXP_SOURCES = {"sgk", "beyan", "kullanıcı beyanı", "kurum", "e-devlet"}


def _heading_key(line: str) -> Optional[str]:
    text = re.sub(r"\s+", " ", line.strip())
    text = re.sub(r"\s*/\s*", "/", text)
    if text in _KNOWN:
        return _KNOWN[text]
    # Bilinmeyen büyük harfli "... BİLGİLERİ" başlıkları da bölüm sınırıdır.
    if text.endswith("BİLGİLERİ") and text == text.upper() and len(text) <= 40:
        return "unknown"
    return None


def looks_like_kariyer_ozeti(text: str) -> bool:
    lines = {re.sub(r"\s*/\s*", "/", re.sub(r"\s+", " ", l.strip())) for l in text.splitlines()}
    hits = sum(1 for key in _KNOWN if key in lines)
    return hits >= 3 and ("KARİYER ÖZETİ" in lines or "Bordro Başlangıç" in lines or "DENEYİM BİLGİLERİ" in lines)


def _date(value: str) -> str:
    """Kariyer Kapısı tarihlerini CV'deki AA/YYYY biçimine çevirir."""
    value = value.strip()
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", value)
    if m:
        return f"{int(m.group(2)):02d}/{m.group(3)}"
    m = re.fullmatch(r"(\d{4})/(\d{1,2})", value)
    if m:
        return f"{int(m.group(2)):02d}/{m.group(1)}"
    if value.lower() in ("devam ediyor", "halen", "günümüz"):
        return "Günümüz"
    return value


def _sort_key(date: str) -> Tuple[int, int]:
    m = re.fullmatch(r"(\d{2})/(\d{4})", date)
    return (int(m.group(2)), int(m.group(1))) if m else (0, 0)


def _sections(text: str) -> Dict[str, List[str]]:
    sections: Dict[str, List[str]] = {}
    current = ""
    for raw in text.splitlines():
        line = raw.rstrip()
        key = _heading_key(line) if line.strip() else None
        if key is not None:
            current = key
            sections.setdefault(current, [])
            continue
        if current and line.strip():
            sections[current].append(line)
    return sections


def _table(lines: List[str]) -> Tuple[List[str], List[List[str]]]:
    """Sekmeyle ayrılmış tabloyu (başlık satırı + kayıtlar) okur."""
    rows = [l for l in lines if not _EMPTY_RE.match(l.strip())]
    if not rows:
        return [], []
    header: List[str] = []
    if "\t" in rows[0]:
        header = [c.strip().lower() for c in rows[0].split("\t")]
        rows = rows[1:]
    out: List[List[str]] = []
    for row in rows:
        cells = [c.strip() for c in row.split("\t")]
        if len(cells) == 1 and out and header:
            # Açıklama hücresi yeni satıra taşmış: önceki kaydın son hücresine ekle.
            out[-1][-1] = (out[-1][-1] + " " + cells[0]).strip()
            continue
        if header and len(cells) > len(header):
            cells = cells[: len(header) - 1] + [" ".join(cells[len(header) - 1 :])]
        out.append(cells)
    return header, out


def _col(header: List[str], row: List[str], *names: str, default: int = -1) -> str:
    for i, title in enumerate(header):
        if any(name in title for name in names) and i < len(row):
            return row[i]
    return row[default] if 0 <= default < len(row) else ""


def _education(lines: List[str]) -> List[EducationItem]:
    items: List[EducationItem] = []
    block: List[str] = []
    for line in lines:
        text = line.strip()
        m = _DATE_RANGE_RE.match(text)
        if not m:
            block.append(text)
            continue
        item = EducationItem(start_date=_date(m.group("start")), end_date=_date(m.group("end") or ""))
        rest = list(block)
        block = []
        if rest and re.search(r"program|lise|lisans|doktora|önlisans|ön lisans", rest[0], re.I) and len(rest) > 1:
            item.degree = rest.pop(0)
        if rest:
            item.institution = rest.pop(0)
        if rest:
            field = rest.pop(0)
            gpa = re.match(r"^(?P<field>.+?)\s*/\s*(?P<gpa>\d+(?:[.,]\d+)?)$", field)
            if gpa:
                item.field = gpa.group("field").strip()
                item.description = f"Not ortalaması: {gpa.group('gpa')}"
            else:
                item.field = field
        if rest:
            item.description = "; ".join(filter(None, [item.description] + rest))
        items.append(item)
    return items


def _experience(lines: List[str]) -> List[ExperienceItem]:
    records: List[dict] = []
    current: Optional[dict] = None
    pending_label = ""
    for line in lines:
        text = line.strip()
        if "\t" in text and "deneyim bilgisi" in text.lower():
            continue  # tablo başlığı
        low = text.lower()
        if pending_label:
            if current is not None:
                current[pending_label] = text
            pending_label = ""
            continue
        label = next((key for key in _EXP_LABELS if low.startswith(key)), "")
        if label:
            value = text[len(label):].strip(" :\t")
            if current is None:
                current = {"names": []}
                records.append(current)
            if value:
                current[_EXP_LABELS[label]] = value
            else:
                pending_label = _EXP_LABELS[label]
            continue
        if low in _EXP_SOURCES:
            current = None  # "Kaynak" sütunu kaydı kapatır
            continue
        if current is None or any(k in current for k in ("type", "days", "start", "end")):
            current = {"names": []}
            records.append(current)
        current["names"].append(text)

    merged: List[ExperienceItem] = []
    for record in records:
        names = [n for n in record["names"] if n not in ("-", "–")]
        if not names:
            continue  # şirketi/unvanı olmayan (ör. 4b, 0 gün) bordro satırı
        company = names[0]
        title = " ".join(names[1:])
        start, end = _date(record.get("start", "")), _date(record.get("end", ""))
        previous = merged[-1] if merged else None
        if previous and previous.company == company and previous.title == title:
            # Aynı işyerindeki ardışık bordro dönemleri tek deneyimdir.
            if _sort_key(start) and (not previous.start_date or _sort_key(start) < _sort_key(previous.start_date)):
                previous.start_date = start
            if _sort_key(end) > _sort_key(previous.end_date):
                previous.end_date = end
            continue
        merged.append(ExperienceItem(company=company, title=title, start_date=start, end_date=end))
    return merged


def _pairs(lines: List[str]) -> List[Tuple[str, str]]:
    """"Ad" satırının ardından gelen "Seviye / Süre" satırını eşler."""
    out: List[Tuple[str, str]] = []
    for line in lines:
        text = line.strip()
        if _EMPTY_RE.match(text):
            continue
        if "\t" in text:
            cells = [c.strip() for c in text.split("\t") if c.strip()]
            out.append((cells[0], " / ".join(cells[1:])))
        elif out and not out[-1][1] and _LEVEL_RE.search(text):
            out[-1] = (out[-1][0], text)
        else:
            out.append((text, ""))
    return out


def _languages(lines: List[str]) -> List[LanguageItem]:
    header, rows = _table(lines)
    if header:
        return [LanguageItem(name=row[0], level=" / ".join(c for c in row[1:] if c)) for row in rows if row and row[0]]
    return [LanguageItem(name=name, level=level) for name, level in _pairs(lines)]


def _projects(lines: List[str]) -> List[ProjectItem]:
    header, rows = _table(lines)
    items: List[ProjectItem] = []
    for row in rows:
        if not row or not row[0]:
            continue
        period = _col(header, row, "tarih")
        dates = re.split(r"\s*[–—-]\s*", period) if period else []
        topic = _col(header, row, "konu")
        description = _col(header, row, "açıklama", default=len(row) - 1 if not header else -1)
        if topic and description and description.startswith(topic[:40]):
            topic = ""  # açıklama konuyu zaten içeriyor
        bullets = [b for b in (topic, description) if b and b != row[0]]
        items.append(
            ProjectItem(
                name=row[0],
                role=_col(header, row, "görev"),
                period=" – ".join(_date(d) for d in dates if d) if dates else "",
                bullets=list(dict.fromkeys(bullets)),
            )
        )
    return items


def _trainings(lines: List[str]) -> List[CertificationItem]:
    header, rows = _table(lines)
    items: List[CertificationItem] = []
    for row in rows:
        if not row or not row[0]:
            continue
        date = _col(header, row, "bitiş") or _col(header, row, "tarih") or _col(header, row, "başlangıç")
        items.append(
            CertificationItem(
                name=row[0],
                issuer=_col(header, row, "kurum", "veren", default=len(row) - 1 if len(row) > 1 and not header else -1),
                date=_date(date),
            )
        )
    return items


def _awards(lines: List[str]) -> List[ActivityItem]:
    header, rows = _table(lines)
    if not header:
        return [ActivityItem(name=name, description=detail) for name, detail in _pairs(lines)]
    return [
        ActivityItem(
            name=row[0],
            organization=_col(header, row, "kurum", "veren"),
            date=_date(_col(header, row, "tarih")),
            description=_col(header, row, "açıklama"),
        )
        for row in rows
        if row and row[0]
    ]


def _personal(cv: BaseCV, lines: List[str]) -> None:
    info = cv.contact_info
    labels = {
        "ad soyad": "name", "adı soyadı": "name", "e-posta": "email", "eposta": "email",
        "telefon": "phone", "cep telefonu": "phone", "gsm": "phone", "adres": "location",
        "il": "location", "ikamet": "location", "linkedin": "linkedin", "github": "github",
    }
    pending = ""
    for line in lines:
        text = line.strip()
        if pending:
            key, pending = pending, ""
            if key == "name":
                cv.full_name = cv.full_name or text
            else:
                setattr(info, key, getattr(info, key) or text)
            continue
        low = text.lower()
        for label, key in labels.items():
            if low == label or low.startswith(label + ":") or low.startswith(label + "\t"):
                value = text[len(label):].strip(" :\t")
                if not value:
                    pending = key
                elif key == "name":
                    cv.full_name = cv.full_name or value
                else:
                    setattr(info, key, getattr(info, key) or value)
                break


def parse_kariyer_ozeti(text: str) -> Optional[BaseCV]:
    """Metin bir Kariyer Kapısı dökümüyse `BaseCV` döndürür, değilse None."""
    if not text or not looks_like_kariyer_ozeti(text):
        return None
    sections = _sections(text)
    cv = BaseCV(id="base", raw_text=text)
    _personal(cv, sections.get("personal", []))
    if not cv.contact_info.email:
        email = _EMAIL_RE.search("\n".join(sections.get("personal", [])))
        if email:
            cv.contact_info.email = email.group(0)
    cv.education = _education(sections.get("education", []))
    cv.experience = _experience(sections.get("experience", []))
    skills: List[str] = []
    for name, _level in _pairs(sections.get("programs", [])):
        # "JavaScript & TypeScript", "C / C++" gibi birleşik kayıtlar ayrı becerilerdir.
        for part in re.split(r"\s+(?:&|/|ve)\s+", name):
            for skill in split_skill_list(part):
                if skill not in skills:
                    skills.append(skill)
    cv.skills = skills
    cv.languages = _languages(sections.get("languages", []))
    cv.projects = _projects(sections.get("projects", []))
    cv.certifications = _trainings(sections.get("trainings", []))
    cv.activities = _awards(sections.get("awards", []))
    return cv
