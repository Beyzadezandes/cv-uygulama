"""Referans Ana CV yönetimi.

Ana CV "değişmez referans" olarak tutulur: burada yalnızca kullanıcının panelden
yaptığı düzeltmeler ve yüklenen metin kaydedilir. AI katmanı bu kaydı okur,
asla değiştirmez.
"""
from __future__ import annotations

import re
from typing import List, Optional

from models import (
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
    "education": ["egitim", "eğitim", "education", "ogrenim", "öğrenim", "universite", "üniversite"],
    "experience": ["deneyim", "is deneyimi", "iş deneyimi", "experience", "work", "calisma", "çalışma", "staj"],
    "projects": ["projeler", "project", "projelerim", "portfolio"],
    "skills": ["yetkinlikler", "teknik yetkinlikler", "skills", "beceriler", "teknik beceriler"],
    "certifications": ["sertifikalar", "certifications", "egitimler", "kurslar", "sertifikasyonlar"],
    "languages": ["diller", "languages", "yabanci dil", "yabancı dil"],
    "summary": ["ozet", "özet", "summary", "hakkimda", "hakkında", "profil", "about"],
    "contact": ["iletisim", "iletişim", "contact", "kisisel bilgiler", "kişisel bilgiler"],
}

_HEADING_RE = re.compile(r"^\s*(?:#{1,6}\s*|\*\*)?\s*(?P<title>[A-Za-zÇĞİIÖŞÜçğıiöşü\s/&()]{3,60})\s*(?:\*\*)?\s*:?\s*$")


def _normalize_heading(title: str) -> str:
    folded = title.strip().lower()
    for key, aliases in SECTION_ALIASES.items():
        for alias in aliases:
            if folded == alias or folded.startswith(alias):
                return key
    return ""


def parse_cv_text(text: str) -> BaseCV:
    """Serbest metin CV'yi yapılandırılmış `BaseCV` modeline dönüştürür.

    Bu dönüşüm yalnızca bilgi taşıma (parse) amaçlıdır; hiçbir içerik uydurulmaz.
    Tanınmayan bölümler `raw_text` içinde korunur.
    """
    cv = BaseCV(id="base", raw_text=text or "")
    if not text:
        return cv

    lines = text.splitlines()
    current = ""
    buckets: dict[str, List[str]] = {}

    for raw_line in lines:
        stripped = raw_line.strip()
        heading_match = _HEADING_RE.match(stripped) if stripped else None
        if heading_match:
            key = _normalize_heading(heading_match.group("title"))
            if key:
                current = key
                buckets.setdefault(key, [])
                continue
        if current:
            buckets.setdefault(current, []).append(stripped)
        elif stripped:
            buckets.setdefault("", []).append(stripped)

    header_lines = [line for line in buckets.get("", []) if line]
    if header_lines:
        cv.full_name = header_lines[0].strip()
        for line in header_lines[1:]:
            lowered = line.lower()
            if "@" in line and not cv.contact_info.email:
                cv.contact_info.email = line.strip()
            elif any(key in lowered for key in ("telefon", "phone", "gsm", "cep")):
                cv.contact_info.phone = line.strip()
            elif any(key in lowered for key in ("linkedin", "github", "linkedin.com", "github.com")):
                if "linkedin" in lowered:
                    cv.contact_info.linkedin = line.strip()
                else:
                    cv.contact_info.github = line.strip()
            elif any(key in lowered for key in ("konum", "location", "adres", "şehir", "sehir")):
                cv.contact_info.location = line.strip()

    cv.summary = "\n".join(buckets.get("summary", [])).strip()

    for block in _split_blocks(buckets.get("education", [])):
        parts = [p.strip() for p in block if p.strip()]
        if not parts:
            continue
        item = EducationItem(institution=parts[0])
        for part in parts[1:]:
            if not item.degree and re.search(r"(bölüm|bolum|mühendis|muhendis|üniversite|universite|öğrenci|ogrenci)", part, re.I):
                item.degree = part
            elif not item.end_date and re.search(r"\d{4}", part):
                item.end_date = part
            elif not item.field and item.degree:
                item.field = part
            else:
                item.description = (item.description + " " + part).strip()
        cv.education.append(item)

    for block in _split_blocks(buckets.get("experience", [])):
        parts = [p.strip() for p in block if p.strip()]
        if not parts:
            continue
        item = ExperienceItem(id=f"exp_{len(cv.experience) + 1}")
        header = parts[0]
        if " - " in header or " – " in header or " | " in header:
            pieces = re.split(r"\s+[-–|]\s+|\s+\|\s+", header)
            item.company = pieces[0].strip()
            item.title = pieces[1].strip() if len(pieces) > 1 else ""
        else:
            item.title = header
        bullets = []
        for part in parts[1:]:
            if re.match(r"^\s*(19|20)\d{2}", part):
                item.start_date = item.start_date or part
                item.end_date = part
            elif part.startswith("-") or part.startswith("•"):
                bullets.append(part.lstrip("-• ").strip())
            elif not item.location and ("," in part) and len(part) < 60:
                item.location = part
            else:
                bullets.append(part)
        item.bullets = bullets
        cv.experience.append(item)

    for block in _split_blocks(buckets.get("projects", [])):
        parts = [p.strip() for p in block if p.strip()]
        if not parts:
            continue
        item = ProjectItem(id=f"prj_{len(cv.projects) + 1}", name=parts[0])
        bullets = []
        for part in parts[1:]:
            if part.startswith("-") or part.startswith("•"):
                bullets.append(part.lstrip("-• ").strip())
            elif not item.period and re.search(r"\d{4}", part):
                item.period = part
            else:
                bullets.append(part)
        item.bullets = bullets
        cv.projects.append(item)

    skill_lines = buckets.get("skills", [])
    cv.skills = split_skill_list("\n".join(skill_lines))

    for block in _split_blocks(buckets.get("certifications", [])):
        parts = [p.strip() for p in block if p.strip()]
        if not parts:
            continue
        name = parts[0]
        issuer = parts[1] if len(parts) > 1 else ""
        date = parts[2] if len(parts) > 2 else ""
        cv.certifications.append(CertificationItem(name=name, issuer=issuer, date=date))

    for block in _split_blocks(buckets.get("languages", [])):
        parts = [p.strip() for p in block if p.strip()]
        if not parts:
            continue
        name = parts[0]
        level = parts[1] if len(parts) > 1 else ""
        cv.languages.append(LanguageItem(name=name, level=level))

    if not cv.full_name:
        for line in lines:
            if line.strip():
                cv.full_name = line.strip()
                break

    return cv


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
    return "\n".join(out).strip() + "\n"


def load_reference_cv(storage: Storage) -> Optional[BaseCV]:
    return storage.get_base_cv("base")


def save_reference_cv(storage: Storage, cv: BaseCV) -> BaseCV:
    return storage.save_base_cv(cv)
