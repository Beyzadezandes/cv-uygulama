"""Ana CV referanslı ilana özel ATS CV ve kapak yazısı üretimi.

Kurallar (değişmez referans ilkesi):
* Eğitim, mezuniyet tarihi, unvan, proje, staj/iş deneyimi, sertifika ve teknik
  yetkinlikler **uydurulamaz**, değiştirilemez veya abartılamaz.
* Yalnızca Ana CV'de gerçekten var olan deneyim/proje/beceriler hedef ilanın
  anahtar kelimelerine göre **sıralanır, önceliklendirilir** ve bölüm bütünlüğü
  korunarak yeniden ifade edilir.
* Ana CV'de bulunmayan bir gereksinim asla CV metnine yazılmaz; `gap_skills`
  olarak raporlanır.
* Her üretilen vurgu için `grounding_audit` kaydı tutulur.
"""
from __future__ import annotations

from typing import List, Optional, Tuple

from jobmatch.integrations.crowdai import CrowdAIClient, CrowdAIError, CrowdAINotConfigured, get_crowdai_client
from jobmatch.core.models import (
    BaseCV,
    GroundingNote,
    IntegrityReport,
    JobAnalysis,
    JobPosting,
    TailoredApplication,
    TailoredCVStructured,
    TailoredExperience,
    TailoredProject,
)
from jobmatch.cv.parser import format_activity
from jobmatch.cv.skills import canonicalize, unsupported_skills
from jobmatch.core.utils import new_id, sha256_hex, token_set, utc_now

# --------------------------------------------------------------------------- #
# Promptlar
# --------------------------------------------------------------------------- #
TAILORING_SYSTEM_PROMPT = """Sen kıdemli bir işe alım danışmanı ve özgeçmiş yazarısın.
Sana verilen REFERANS ANA CV'ye SADIK kalarak hedef İLAN için kısa ve etkili metinler yaz.
Özgeçmişin deneyim, proje ve eğitim bölümleri Ana CV'den otomatik derlenir; sen yalnızca aşağıdaki alanları yaz.

MUTLAK KURALLAR:
- Eğitim, tarih, unvan, proje, deneyim, sertifika veya yetkinlik UYDURMA, ABARTMA, DEĞİŞTİRME.
- Yalnızca Ana CV'de BULUNAN deneyim ve becerileri kullan.
- İlanda istenip Ana CV'de OLMAYAN becerileri metne YAZMA; yalnızca gap_skills listesinde bildir.
- Sade, profesyonel Türkçe; emoji ve süslü karakter kullanma.

Yalnızca geçerli bir JSON nesnesi döndür:
{
  "headline": "tek satırlık başlık (ör. Unvan | 3 temel yetkinlik)",
  "summary": "ilana göre 3-4 cümlelik özet",
  "cover_letter": "150-220 kelimelik profesyonel kapak yazısı",
  "skills_order": ["ilana en uygun Ana CV yetkinlikleri önce"],
  "gap_skills": ["ilanda istenip Ana CV'de olmayanlar"]
}"""

TAILORING_USER_TEMPLATE = """REFERANS ANA CV
{base_cv}

HEDEF İLAN
{job}

EŞLEŞME ÖZETİ
{analysis}

Ana CV'deki gerçeklere sadık kalarak bu ilana özel başlık, özet ve kapak yazısını yaz."""

#: İlan metni çok uzunsa modele gönderilen kısım kısaltılır (hız; ilanın özü ilk bölümdedir).
_JOB_TEXT_LIMIT = 3500

_VALID_METHODS = {"verbatim", "reordered", "rephrased", "derived_from_base_cv"}
_VALID_SECTIONS = {
    "summary",
    "experience",
    "projects",
    "skills",
    "education",
    "certifications",
    "languages",
    "activities",
    "cover_letter",
}


# --------------------------------------------------------------------------- #
# Yardımcılar
# --------------------------------------------------------------------------- #
def _job_keywords(job: JobPosting, analysis: Optional[JobAnalysis] = None) -> set:
    keywords = set(token_set(f"{job.title} {job.description}"))
    if analysis:
        keywords |= {canonicalize(s).lower() for s in analysis.matched_skills}
        keywords |= {canonicalize(s).lower() for s in analysis.gap_skills}
    return {k for k in keywords if len(k) > 2}


def _relevance_score(text: str, keywords: set) -> int:
    if not text:
        return 0
    tokens = token_set(text)
    return len(tokens & keywords)


def _order_experience(cv: BaseCV, keywords: set) -> List[TailoredExperience]:
    """Deneyimleri ilan anahtar kelimeleriyle örtüşmeye göre sıralar (tarih sırası korunur)."""
    items = list(cv.experience)
    scored = [(index, _relevance_score(" ".join(item.bullets) + " " + item.title + " " + item.company, keywords), item) for index, item in enumerate(items)]
    scored.sort(key=lambda entry: (-entry[1], entry[0]))
    result: List[TailoredExperience] = []
    for _, score, item in scored:
        bullets = list(item.bullets)
        if score:
            bullets.sort(key=lambda bullet: -_relevance_score(bullet, keywords))
        result.append(
            TailoredExperience(
                source_id=item.id or f"exp_{len(result) + 1}",
                company=item.company,
                title=item.title,
                start_date=item.start_date,
                end_date=item.end_date,
                location=item.location,
                bullets=bullets,
            )
        )
    return result


def _order_projects(cv: BaseCV, keywords: set) -> List[TailoredProject]:
    items = list(cv.projects)
    scored = [(index, _relevance_score(" ".join(item.bullets) + " " + item.name, keywords), item) for index, item in enumerate(items)]
    scored.sort(key=lambda entry: (-entry[1], entry[0]))
    result: List[TailoredProject] = []
    for _, score, item in scored:
        bullets = list(item.bullets)
        if score:
            bullets.sort(key=lambda bullet: -_relevance_score(bullet, keywords))
        result.append(
            TailoredProject(
                source_id=item.id or f"prj_{len(result) + 1}",
                name=item.name,
                role=item.role,
                period=item.period,
                link=item.link,
                bullets=bullets,
            )
        )
    return result


def _order_skills(cv: BaseCV, analysis: Optional[JobAnalysis], keywords: set) -> List[str]:
    """Ana CV'deki becerileri ilanla örtüşenler önce gelecek şekilde sıralar."""
    skills = list(cv.skills)
    matched = {canonicalize(s).lower() for s in (analysis.matched_skills if analysis else [])}
    scored = []
    for index, skill in enumerate(skills):
        canonical = canonicalize(skill).lower()
        score = 0
        if canonical in matched:
            score += 100
        score += _relevance_score(skill, keywords) * 10
        scored.append((-score, index, skill))
    scored.sort()
    return [skill for _, _, skill in scored]


def _short_title(title: str, limit: int = 60) -> str:
    """"Senior Full Stack Python Developer Python, FastAPI, React & Docker" → kısa rol adı."""
    text = " ".join((title or "").split())
    for sep in (" | ", " - ", " – ", " — ", " (", ", "):
        head = text.split(sep, 1)[0].strip()
        if len(head) >= 4:
            text = head
    words = text.split()
    # "… Developer Python" → başlıkta zaten geçen kelimeyle biten teknoloji listesi kalıntısı.
    while len(words) > 2 and words[-1].lower() in {w.lower() for w in words[:-1]}:
        words.pop()
    text = " ".join(words)
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0]
    return text or "ilgili pozisyon"


def _cv_highlights(cv: BaseCV, analysis: Optional[JobAnalysis], limit: int) -> List[str]:
    """İlanla eşleşen becerilerin Ana CV'deki yazılışları (yalnızca CV'de olanlar)."""
    highlights: List[str] = []
    for skill in (analysis.matched_skills if analysis else [])[: limit * 2]:
        canonical = canonicalize(skill).lower()
        for candidate in cv.skills:
            if canonicalize(candidate).lower() == canonical and candidate not in highlights:
                highlights.append(candidate)
                break
    return highlights[:limit]


def _headline(cv: BaseCV, job: JobPosting, analysis: Optional[JobAnalysis] = None) -> str:
    """Ana CV'deki gerçek unvan + ilanla örtüşen gerçek beceriler.

    İlanın unvanı başlığa yazılmaz: adayın sahip olmadığı bir unvanı ("Senior …")
    kendisininmiş gibi göstermek yanıltıcı olur.
    """
    base_titles = [item.title for item in cv.experience if item.title]
    base_title = base_titles[0] if base_titles else (cv.full_name or "")
    skills = _cv_highlights(cv, analysis, 3)
    if base_title and skills:
        return f"{base_title} | {' · '.join(skills)}"
    return base_title or " · ".join(skills)


def _build_summary(cv: BaseCV, job: JobPosting, analysis: Optional[JobAnalysis]) -> str:
    """Özet: Ana CV özeti + ilanla örtüşen, gerçek becerilerden oluşan vurgu."""
    base_summary = (cv.summary or "").strip()
    highlights = _cv_highlights(cv, analysis, 4)

    parts: List[str] = []
    if base_summary:
        parts.append(base_summary)
    if highlights:
        parts.append(f"Bu pozisyonla örtüşen yetkinlikler: {', '.join(highlights)}.")
    if not parts:
        parts.append(f"{_short_title(job.title)} pozisyonuna başvuru.")
    return " ".join(parts)


def _cover_letter(cv: BaseCV, job: JobPosting, analysis: Optional[JobAnalysis]) -> str:
    """Gerçek projeler ve yetkinliklerle somutlaştırılmış, abartısız kapak yazısı."""
    name = cv.full_name or "Aday"
    title = _short_title(job.title)
    company = (job.company or "").strip()
    if company.lower() in {"gizli firma", "firma bilgisi gizli", "confidential"}:
        company = ""

    highlights = _cv_highlights(cv, analysis, 4)

    def clean(text: str) -> str:
        return " ".join(text.split()).rstrip(" .;")

    project_lines: List[str] = []
    for project in cv.projects[:2]:
        bullets = [clean(b) for b in project.bullets if b.strip()][:1]
        if bullets:
            first = bullets[0][:1].lower() + bullets[0][1:]
            project_lines.append(f"{clean(project.name)} ({first})")
        else:
            project_lines.append(clean(project.name))

    experience_lines: List[str] = []
    for item in cv.experience[:2]:
        period = " – ".join(p for p in (item.start_date, item.end_date) if p)
        head = ", ".join(p for p in (item.company, item.title) if p)
        experience_lines.append(f"{head}{f' ({period})' if period else ''}")

    where = f"{company} bünyesindeki " if company else ""
    paragraphs = [
        "Sayın Yetkili,",
        f"{where}{title} pozisyonuna başvurmak istiyorum.",
    ]

    body: List[str] = []
    if highlights:
        body.append(f"Özgeçmişimdeki {', '.join(highlights)} deneyimim bu pozisyonun gereksinimleriyle örtüşüyor.")
    if project_lines:
        body.append(f"Bu yetkinlikleri şu projelerde kullandım: {'; '.join(project_lines)}.")
    if experience_lines:
        body.append(f"İş deneyimim: {'; '.join(experience_lines)}.")
    if body:
        paragraphs.append(" ".join(body))

    paragraphs.append(
        "Özgeçmişimi ekte bulabilirsiniz. Pozisyonun gereksinimlerini sizinle görüşmekten memnuniyet "
        "duyarım. İlginiz için teşekkür ederim."
    )
    paragraphs.append(f"Saygılarımla,\n{name}")
    return "\n\n".join(paragraphs)


def _render_cv_text(cv: BaseCV, structured: TailoredCVStructured) -> str:
    """Yapılandırılmış içeriği ATS uyumlu düz metne çevirir."""
    out: List[str] = []
    if cv.full_name:
        out.append(cv.full_name.upper())
    contact = cv.contact_info
    contact_parts = [p for p in (contact.email, contact.phone, contact.location, contact.linkedin, contact.github) if p]
    if contact_parts:
        out.append(" | ".join(contact_parts))
    if structured.headline:
        out.append(structured.headline)
    if structured.summary:
        out.append("")
        out.append("ÖZET")
        out.append(structured.summary)
    if structured.experience:
        out.append("")
        out.append("DENEYİM")
        for item in structured.experience:
            period = " - ".join(p for p in (item.start_date, item.end_date) if p)
            header = " @ ".join(p for p in (item.title, item.company) if p)
            out.append(f"{header}{f' ({period})' if period else ''}")
            for bullet in item.bullets:
                out.append(f"- {bullet}")
    if structured.projects:
        out.append("")
        out.append("PROJELER")
        for item in structured.projects:
            header = " - ".join(p for p in (item.name, item.role) if p)
            out.append(f"{header}{f' ({item.period})' if item.period else ''}")
            for bullet in item.bullets:
                out.append(f"- {bullet}")
    if structured.education:
        out.append("")
        out.append("EĞİTİM")
        for item in structured.education:
            period = " - ".join(p for p in (item.start_date, item.end_date) if p)
            out.append(f"{item.institution} | {item.degree}{f' ({period})' if period else ''}")
            if item.description:
                out.append(f"- {item.description}")
    if structured.skills:
        out.append("")
        out.append("YETKİNLİKLER")
        out.append(", ".join(structured.skills))
    if structured.certifications:
        out.append("")
        out.append("SERTİFİKALAR")
        for item in structured.certifications:
            out.append(f"- {item.name} ({item.issuer}{', ' + item.date if item.date else ''})")
    if structured.languages:
        out.append("")
        out.append("DİLLER")
        out.append(", ".join(f"{item.name} ({item.level})" if item.level else item.name for item in structured.languages))
    if structured.activities:
        out.append("")
        out.append("GÖNÜLLÜLÜK & ETKİNLİKLER")
        for item in structured.activities:
            out.append(f"- {format_activity(item)}")
    return "\n".join(out).strip() + "\n"


def _grounding_from_base(cv: BaseCV, structured: TailoredCVStructured, job: JobPosting) -> List[GroundingNote]:
    """Yerel üretim için grounding kayıtları: her vurgunun kaynağı Ana CV'de."""
    notes: List[GroundingNote] = []

    for item in structured.experience:
        source = next((e for e in cv.experience if (e.id or "") == item.source_id), None)
        excerpt = " ".join(item.bullets[:1]) if item.bullets else ""
        notes.append(
            GroundingNote(
                claim=f"{item.title} @ {item.company}",
                source_section="experience",
                source_ref=item.source_id,
                source_excerpt=excerpt[:300],
                method="verbatim" if source else "derived_from_base_cv",
            )
        )
    for item in structured.projects:
        source = next((p for p in cv.projects if (p.id or "") == item.source_id), None)
        excerpt = " ".join(item.bullets[:1]) if item.bullets else ""
        notes.append(
            GroundingNote(
                claim=item.name,
                source_section="projects",
                source_ref=item.source_id,
                source_excerpt=excerpt[:300],
                method="verbatim" if source else "derived_from_base_cv",
            )
        )
    if structured.skills:
        notes.append(
            GroundingNote(
                claim=f"Beceri listesi ({len(structured.skills)} madde)",
                source_section="skills",
                source_ref="base_cv.skills",
                source_excerpt=", ".join(cv.skills)[:300],
                method="reordered",
            )
        )
    if structured.summary:
        notes.append(
            GroundingNote(
                claim="Özet bölümü",
                source_section="summary",
                source_ref="base_cv.summary",
                source_excerpt=(cv.summary or "")[:300],
                method="rephrased",
            )
        )
    if structured.activities:
        notes.append(
            GroundingNote(
                claim=f"Gönüllülük & etkinlikler ({len(structured.activities)} madde)",
                source_section="activities",
                source_ref="base_cv.activities",
                source_excerpt="; ".join(item.name for item in cv.activities)[:300],
                method="verbatim",
            )
        )
    notes.append(
        GroundingNote(
            claim="İlan başlığı ve şirket bilgisi",
            source_section="cover_letter",
            source_ref=f"job:{job.id}",
            source_excerpt=f"{job.title} @ {job.company}",
            method="derived_from_base_cv",
        )
    )
    return notes


def _integrity_check(text: str, cv: BaseCV) -> IntegrityReport:
    """Üretilen metinde Ana CV'de olmayan yetkinlik/sayı var mı kontrol eder."""
    base_text = " ".join(
        [
            cv.summary,
            cv.raw_text,
            " ".join(cv.skills),
            " ".join(" ".join(item.bullets) for item in cv.experience),
            " ".join(" ".join(item.bullets) for item in cv.projects),
            " ".join(item.name for item in cv.projects),
            " ".join(item.title for item in cv.experience),
            " ".join(item.company for item in cv.experience),
            " ".join(item.description for item in cv.education),
            " ".join(item.degree for item in cv.education),
            " ".join(f"{item.name} {item.issuer}" for item in cv.certifications),
            " ".join(item.name for item in cv.languages),
            " ".join(f"{item.name} {item.organization} {item.description}" for item in cv.activities),
        ]
    )
    unsupported = unsupported_skills(text, base_text)
    dropped: List[str] = []
    notes: List[str] = []
    if unsupported:
        notes.append(
            "Ana CV'de doğrulanamayan yetkinlikler tespit edildi: " + ", ".join(unsupported)
        )
    else:
        notes.append("Üretilen içerikteki tüm yetkinlikler Ana CV ile doğrulandı.")
    return IntegrityReport(
        verified=not unsupported,
        dropped_claims=unsupported,
        replaced_with_base=[],
        notes=notes,
        checked_at=utc_now(),
    )


def content_fingerprint(cv_text: str, cover_letter: str) -> str:
    """Onay anının içerikle eşleşmesini sağlayan parmak izi."""
    return sha256_hex(f"{cv_text}\n---\n{cover_letter}")


# --------------------------------------------------------------------------- #
# CrowdAI destekli üretim
# --------------------------------------------------------------------------- #
def _parse_grounding(raw) -> List[GroundingNote]:
    notes: List[GroundingNote] = []
    if not isinstance(raw, list):
        return notes
    for item in raw:
        if not isinstance(item, dict):
            continue
        section = str(item.get("source_section") or "summary").lower()
        if section not in _VALID_SECTIONS:
            section = "summary"
        method = str(item.get("method") or "derived_from_base_cv").lower()
        if method not in _VALID_METHODS:
            method = "derived_from_base_cv"
        notes.append(
            GroundingNote(
                claim=str(item.get("claim") or "")[:300],
                source_section=section,
                source_ref=str(item.get("source_ref") or "")[:120],
                source_excerpt=str(item.get("source_excerpt") or "")[:400],
                method=method,
            )
        )
    return notes


def _crowdai_tailor(
    cv: BaseCV, job: JobPosting, analysis: Optional[JobAnalysis], client: CrowdAIClient
) -> Tuple[TailoredCVStructured, str, List[GroundingNote], List[str]]:
    from jobmatch.cv.analyzer import base_cv_text, job_text

    payload = (
        {
            "uyum_puani": analysis.match_score,
            "eslesen_yetkinlikler": list(analysis.matched_skills)[:15],
            "eksik_yetkinlikler": list(analysis.gap_skills)[:15],
        }
        if analysis
        else {}
    )
    job_body = job_text(job)
    if len(job_body) > _JOB_TEXT_LIMIT:
        job_body = job_body[:_JOB_TEXT_LIMIT] + " …"
    user_prompt = TAILORING_USER_TEMPLATE.format(base_cv=base_cv_text(cv), job=job_body, analysis=payload)
    # Model yalnızca kısa alanları yazar; CV gövdesi Ana CV'den derlenir (çok daha hızlı).
    response = client.chat_json(TAILORING_SYSTEM_PROMPT, user_prompt, max_tokens=1100)
    data = response.data

    cover_letter = str(data.get("cover_letter") or "")
    summary = str(data.get("summary") or "")
    headline = str(data.get("headline") or "")
    if not (summary or cover_letter):
        raise CrowdAIError("Dil modeli boş metin döndürdü.")

    integrity = _integrity_check("\n".join([headline, summary, cover_letter]), cv)
    dropped: List[str] = list(integrity.dropped_claims)
    if dropped:
        raise CrowdAIError(
            "Dil modelinin yazdığı metin Ana CV ile doğrulanamadı (Ana CV’de olmayan yetkinlik): " + ", ".join(dropped)
        )

    # Yetenekler Ana CV'nin alt kümesi olmalı.
    base_skill_set = {canonicalize(s).lower() for s in cv.skills}
    reported_skills = data.get("skills_order")
    skills = list(cv.skills)
    if isinstance(reported_skills, list) and reported_skills:
        ordered = [s for s in reported_skills if canonicalize(str(s)).lower() in base_skill_set]
        remaining = [s for s in cv.skills if s not in ordered]
        skills = [str(s) for s in ordered] + remaining

    structured = TailoredCVStructured(
        headline=str(data.get("headline") or _headline(cv, job, analysis)),
        summary=str(data.get("summary") or _build_summary(cv, job, analysis)),
        experience=_order_experience(cv, _job_keywords(job, analysis)),
        projects=_order_projects(cv, _job_keywords(job, analysis)),
        education=list(cv.education),
        skills=skills,
        certifications=list(cv.certifications),
        languages=list(cv.languages),
        activities=list(cv.activities),
    )
    grounding = _parse_grounding(data.get("grounding_notes")) or _grounding_from_base(cv, structured, job)
    if not cover_letter:
        cover_letter = _cover_letter(cv, job, analysis)
    gap_skills = [str(g) for g in (data.get("gap_skills") or [])] if isinstance(data.get("gap_skills"), list) else []
    return structured, cover_letter, grounding, gap_skills


# --------------------------------------------------------------------------- #
# Genel giriş noktası
# --------------------------------------------------------------------------- #
def build_tailored_cv(
    cv: BaseCV,
    job: JobPosting,
    analysis: Optional[JobAnalysis] = None,
    provider: str = "auto",
    client: Optional[CrowdAIClient] = None,
) -> TailoredApplication:
    """Ana CV referanslı ilana özel ATS CV + kapak yazısı üretir."""
    provider = (provider or "auto").lower()
    keywords = _job_keywords(job, analysis)
    notes: List[str] = []

    structured: Optional[TailoredCVStructured] = None
    cover_letter = ""
    grounding: List[GroundingNote] = []
    used_provider = "local"
    model = "deterministic-v1"

    if provider != "local":
        client = client or get_crowdai_client()
        if client.configured:
            try:
                structured, cover_letter, grounding, gap_skills = _crowdai_tailor(cv, job, analysis, client)
                used_provider = "crowdai"
                model = client.settings.crowdai_model
                if gap_skills and analysis is None:
                    notes.append("Dil modeli bildirimi: " + ", ".join(gap_skills))
            except CrowdAINotConfigured:
                if provider == "crowdai":
                    raise
                notes.append("Dil modeli ayarlı değil; şablonla üretildi.")
            except CrowdAIError as exc:
                if provider == "crowdai":
                    raise
                notes.append(f"Dil modeli üretimi doğrulanamadı, şablonla üretildi: {exc}")
        elif provider == "crowdai":
            raise CrowdAINotConfigured("Dil modeli ayarlı değil: .env içinde LLM_BASE_URL ve LLM_MODEL (Ollama için anahtar gerekmez).")

    if structured is None:
        structured = TailoredCVStructured(
            headline=_headline(cv, job, analysis),
            summary=_build_summary(cv, job, analysis),
            experience=_order_experience(cv, keywords),
            projects=_order_projects(cv, keywords),
            education=list(cv.education),
            skills=_order_skills(cv, analysis, keywords),
            certifications=list(cv.certifications),
            languages=list(cv.languages),
        activities=list(cv.activities),
        )
        cover_letter = _cover_letter(cv, job, analysis)
        grounding = _grounding_from_base(cv, structured, job)

    cv_text = _render_cv_text(cv, structured)
    integrity = _integrity_check(cv_text + "\n" + cover_letter, cv)
    notes.extend(integrity.notes)

    return TailoredApplication(
        id=new_id("app_"),
        job_id=job.id,
        tailored_cv_text=cv_text,
        tailored_cv_structured=structured,
        cover_letter=cover_letter,
        grounding_audit=grounding,
        approval_status="pending",
        approved_at=None,
        content_fingerprint=content_fingerprint(cv_text, cover_letter),
        provider=used_provider,
        model=model,
        integrity=integrity,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
