"""CrowdAI tabanlı ilan analizi ve puanlama.

Akış:
1. `REFERANS ANA CV` + `İLAN METNİ` CrowdAI'ye (OpenAI uyumlu) gönderilir.
2. Model JSON döndürür: `match_score`, `matched_skills`, `gap_skills`,
   `fit_summary`, `recommended_action`.
3. **Doğrulama:** modelin "eşleşti" dediği her yetkinlik Ana CV metninde gerçekten
   var mı kontrol edilir. Yoksa yetkinlik `gap_skills` listesine taşınır ve
   `unverified_claims` altında raporlanır — modelin uydurduğu eşleşme kabul edilmez.
4. CrowdAI anahtarı yoksa veya hata verirse deterministik yerel motor devreye girer.

Ayrıca `ilana_ozel_cv_olustur` geriye dönük uyum sarmalayıcısı korunur.
"""
from __future__ import annotations

import json
from typing import Dict, List, Optional, Tuple

from crowdai_client import CrowdAIClient, CrowdAIError, CrowdAINotConfigured, get_crowdai_client
from models import BaseCV, JobAnalysis, JobPosting, SkillEvidence
from reference_cv import format_activity
from skills import extract_skills, extra_tech_terms, skill_names
from utils import clamp, new_id, overlap_ratio, token_set, utc_now

# --------------------------------------------------------------------------- #
# Promptlar
# --------------------------------------------------------------------------- #
ANALYSIS_SYSTEM_PROMPT = """Sen kıdemli bir teknik işe alım değerlendiricisi ve eşleştirme analistisin.
Sana verilen REFERANS ANA CV ve İŞ İLANI metnini karşılaştırarak nesnel bir uyum analizi yap.

Kurallar:
- Yalnızca verilen metinlerdeki bilgilere dayan. Varsayım veya uydurma yapma.
- Adayın deneyim, proje ve yetkinliklerini ilandaki gereksinimlerle eşleştir.
- İlanda istenip Referans Ana CV'de açıkça yer almayan maddeleri gap_skills listesinde belirt.
- Çıktıyı yalnızca geçerli bir JSON nesnesi olarak döndür:
{
  "match_score": <0-100 arası tamsayı>,
  "matched_skills": ["..."],
  "gap_skills": ["..."],
  "fit_summary": "<kısa, net değerlendirme>",
  "recommended_action": "strong_apply | tailor_and_review | skip"
}"""

ANALYSIS_USER_TEMPLATE = """REFERANS ANA CV
{base_cv}

İŞ İLANI
{job}

Analizi yalnızca JSON nesnesi olarak döndür."""

_VALID_ACTIONS = {"strong_apply", "tailor_and_review", "skip"}


# --------------------------------------------------------------------------- #
# Yardımcılar
# --------------------------------------------------------------------------- #
def base_cv_text(cv: BaseCV) -> str:
    """Ana CV'yi analize uygun düz metne çevirir."""
    parts: List[str] = []
    if cv.full_name:
        parts.append(f"AD: {cv.full_name}")
    contact = cv.contact_info
    if contact.email or contact.location:
        parts.append(f"İLETİŞİM: {contact.email} {contact.location}".strip())
    if cv.summary:
        parts.append(f"ÖZET: {cv.summary}")
    if cv.skills:
        parts.append("YETKİNLİKLER: " + ", ".join(cv.skills))
    for item in cv.experience:
        head = " @ ".join(p for p in (item.title, item.company) if p)
        period = " - ".join(p for p in (item.start_date, item.end_date) if p)
        bullets = " ".join(item.bullets)
        parts.append(f"DENEYİM: {head} {period} {bullets}".strip())
    for item in cv.projects:
        head = " @ ".join(p for p in (item.name, item.role) if p)
        bullets = " ".join(item.bullets)
        parts.append(f"PROJE: {head} {item.period} {bullets}".strip())
    for item in cv.education:
        parts.append(
            f"EĞİTİM: {item.institution} {item.degree} {item.end_date}".strip()
        )
    for item in cv.certifications:
        parts.append(f"SERTİFİKA: {item.name} {item.issuer} {item.date}".strip())
    for item in cv.languages:
        parts.append(f"DİL: {item.name} {item.level}".strip())
    for item in cv.activities:
        parts.append(f"ETKİNLİK: {format_activity(item)}")
    if cv.raw_text.strip():
        parts.append("HAM CV:\n" + cv.raw_text.strip())
    return "\n".join(p for p in parts if p.strip())


def job_text(job: JobPosting) -> str:
    head = " @ ".join(p for p in (job.title, job.company) if p)
    meta = " | ".join(p for p in (job.source, job.location, job.employment_type) if p)
    return f"{head}\n{meta}\n{job.description}".strip()


def cv_context_text(cv: BaseCV) -> str:
    """Ana CV'nin deneyim/proje anlatımı — ilan metniyle bağlam örtüşmesi için."""
    parts: List[str] = [cv.summary]
    for item in cv.experience:
        parts.append(" ".join([item.title, item.company, *item.bullets]))
    for item in cv.projects:
        parts.append(" ".join([item.name, item.role, *item.bullets]))
    return " ".join(part for part in parts if part)


def _normalize_skill_list(values) -> List[str]:
    if not isinstance(values, list):
        return []
    result: List[str] = []
    for value in values:
        if isinstance(value, str):
            item = value.strip()
        elif isinstance(value, dict):
            item = str(value.get("skill") or value.get("name") or "").strip()
        else:
            item = str(value).strip()
        if item and item not in result:
            result.append(item)
    return result


def _coerce_score(value) -> int:
    try:
        score = int(round(float(value)))
    except (TypeError, ValueError):
        return 0
    return int(clamp(score, 0, 100))


def _coerce_action(value) -> str:
    action = str(value or "").strip().lower()
    if action in _VALID_ACTIONS:
        return action
    return "tailor_and_review"


# --------------------------------------------------------------------------- #
# Yerel (deterministik) analiz motoru
# --------------------------------------------------------------------------- #
#: Her ilanda geçebilen genel/yumuşak beceriler: eşleşme puanında yarım ağırlık.
SOFT_SKILLS = frozenset({
    "İletişim", "Takım Çalışması", "Problem Çözme", "Raporlama", "Word", "PowerPoint", "Excel",
    "Veri Girişi", "Müşteri İlişkileri",
})
#: Tam puan için gereken asgari gereksinim ağırlığı (≈ 3 teknik gereksinim).
MIN_REQUIREMENT_WEIGHT = 3.0


def local_analyze(cv: BaseCV, job: JobPosting) -> JobAnalysis:
    """CrowdAI olmadan çalışan deterministik eşleştirme motoru."""
    cv_text = base_cv_text(cv)
    job_desc = job_text(job)
    # Yetkinlik çıkarımında yalnızca ilan başlığı ve açıklaması kullanılır; şirket adı
    # (ör. "Marmara Finans") yanlışlıkla yetkinlik sayılmasın diye dışarıda bırakılır.
    requirements_text = f"{job.title}\n{job.description}"

    cv_skills = set(skill_names(cv_text))
    job_skills = set(skill_names(requirements_text))

    matched = sorted(cv_skills & job_skills)
    gaps = sorted(job_skills - cv_skills)

    # Taksonomi dışı ek teknik terimler de gerçek boşluk olarak raporlanır.
    extra_job_terms = set(extra_tech_terms(requirements_text)) - set(extra_tech_terms(cv_text))
    gaps = sorted(set(gaps) | extra_job_terms)

    # Puan iki bileşenden gelir:
    #   * yetkinlik kapsaması (0-85): ilanın kanonik gereksinimlerinden ne kadarı Ana CV'de var
    #   * bağlam örtüşmesi  (0-15): ilan metni ile Ana CV deneyim/proje maddelerinin ortak terimleri
    # Eşleşme bulunmadığında puan yükselmez; uydurma eşleşme üretilmez.
    # Kapsama ağırlıklıdır: genel/yumuşak beceriler ("İletişim", "Word"…) yarım sayılır;
    # taksonomi dışı teknik gereksinimler de paydaya girer. Az sayıda gereksinim
    # bulunduysa (ör. yalnızca "İletişim") kanıt zayıftır ve puan orantılı düşürülür —
    # aksi halde 1/1 eşleşme "%100 uygun" sayılıyordu.
    def weight(skill: str) -> float:
        return 0.5 if skill in SOFT_SKILLS else 1.0

    requirements = set(job_skills) | extra_job_terms
    total = sum(weight(s) for s in requirements)
    coverage = sum(weight(s) for s in matched) / total if total else 0.0
    confidence = min(1.0, total / MIN_REQUIREMENT_WEIGHT)
    context = overlap_ratio(token_set(requirements_text), token_set(cv_context_text(cv)))
    score = _coerce_score(round(85 * coverage * confidence + 15 * min(1.0, context)))

    if score >= 80 and not gaps:
        action = "strong_apply"
    elif score >= 35:
        action = "tailor_and_review"
    else:
        action = "skip"

    summary = _build_local_summary(cv, job, matched, gaps, score)
    evidence = _build_evidence(cv_text, job_desc, matched, gaps)

    return JobAnalysis(
        id=new_id("anl_"),
        job_id=job.id,
        match_score=score,
        matched_skills=matched,
        gap_skills=gaps,
        fit_summary=summary,
        recommended_action=action,
        created_at=utc_now(),
        provider="local",
        model="deterministic-v1",
        evidence=evidence,
        unverified_claims=[],
        integrity_notes=["CrowdAI yapılandırılmadığı için yerel deterministik motor kullanıldı."],
    )


def _build_local_summary(cv: BaseCV, job: JobPosting, matched, gaps, score: int) -> str:
    name = cv.full_name or "Aday"
    if matched:
        matched_part = ", ".join(matched[:6])
    else:
        matched_part = "doğrudan eşleşen kanonik yetkinlik bulunamadı"
    if gaps:
        gap_part = f"Eşleşmeyen gereksinimler: {', '.join(gaps[:8])}."
    else:
        gap_part = "İlanda tespit edilen ek gereksinim bulunamadı."
    return (
        f"{name} için {job.title} ilanına uygunluk puanı {score}/100. "
        f"Eşleşen yetkinlikler: {matched_part}. {gap_part}"
    )


def _build_evidence(cv_text: str, job_desc: str, matched, gaps) -> List[SkillEvidence]:
    cv_map = extract_skills(cv_text, max_excerpts=1)
    job_map = extract_skills(job_desc, max_excerpts=1)
    evidence: List[SkillEvidence] = []
    for skill in matched:
        excerpts = cv_map.get(skill, [])
        evidence.append(
            SkillEvidence(
                skill=skill,
                source="base_cv",
                excerpt=excerpts[0] if excerpts else "",
            )
        )
    for skill in gaps:
        excerpts = job_map.get(skill, [])
        evidence.append(
            SkillEvidence(
                skill=skill,
                source="job",
                excerpt=excerpts[0] if excerpts else "",
            )
        )
    return evidence


# --------------------------------------------------------------------------- #
# CrowdAI analizi
# --------------------------------------------------------------------------- #
def _validate_against_base_cv(data: Dict[str, object], cv_text: str) -> Tuple[List[str], List[str], List[str]]:
    """Model çıktısını Ana CV'ye göre doğrular.

    Dönüş: (doğrulanmış eşleşmeler, gerçek boşluklar, doğrulanamayan iddialar)
    """
    matched = _normalize_skill_list(data.get("matched_skills"))
    gaps = _normalize_skill_list(data.get("gap_skills"))

    cv_skills = set(skill_names(cv_text))
    cv_folded = cv_text.lower()

    verified: List[str] = []
    unverified: List[str] = []
    for skill in matched:
        canonical = _canonical(skill)
        if canonical in cv_skills or skill.lower() in cv_folded:
            verified.append(skill)
        else:
            unverified.append(skill)

    # Doğrulanamayan eşleşme "gerçek boşluk" olarak raporlanır.
    real_gaps = list(gaps)
    for skill in unverified:
        if skill not in real_gaps:
            real_gaps.append(skill)
    for skill in verified:
        if skill in real_gaps:
            real_gaps.remove(skill)
    return verified, real_gaps, unverified


def _canonical(skill: str) -> str:
    from skills import canonicalize

    return canonicalize(skill)


def crowdai_analyze(cv: BaseCV, job: JobPosting, client: Optional[CrowdAIClient] = None) -> JobAnalysis:
    """CrowdAI'ye analiz isteği gönderir ve yanıtı doğrular."""
    client = client or get_crowdai_client()
    if not client.configured:
        raise CrowdAINotConfigured("CrowdAI yapılandırılmamış.")

    cv_text = base_cv_text(cv)
    user_prompt = ANALYSIS_USER_TEMPLATE.format(base_cv=cv_text, job=job_text(job))
    response = client.chat_json(ANALYSIS_SYSTEM_PROMPT, user_prompt)

    data = response.data
    matched, gaps, unverified = _validate_against_base_cv(data, cv_text)
    score = _coerce_score(data.get("match_score"))
    action = _coerce_action(data.get("recommended_action"))
    summary = str(data.get("fit_summary") or "").strip()

    notes: List[str] = []
    if unverified:
        notes.append(
            "Modelin eşleşme olarak bildirdiği ancak Ana CV'de bulunmayan maddeler "
            f"({', '.join(unverified)}) boşluk olarak raporlandı."
        )
    if not summary:
        summary = _build_local_summary(cv, job, matched, gaps, score)
        notes.append("Model boş özet döndürdüğü için yerel özet kullanıldı.")

    return JobAnalysis(
        id=new_id("anl_"),
        job_id=job.id,
        match_score=score,
        matched_skills=matched,
        gap_skills=gaps,
        fit_summary=summary,
        recommended_action=action,
        created_at=utc_now(),
        provider="crowdai",
        model=response.model,
        evidence=_build_evidence(cv_text, job_text(job), matched, gaps),
        unverified_claims=unverified,
        integrity_notes=notes,
    )


# --------------------------------------------------------------------------- #
# Genel giriş noktası
# --------------------------------------------------------------------------- #
def analyze_job(
    cv: BaseCV,
    job: JobPosting,
    provider: str = "auto",
    client: Optional[CrowdAIClient] = None,
) -> JobAnalysis:
    """`provider`: ``auto`` | ``crowdai`` | ``local``."""
    provider = (provider or "auto").lower()

    if provider == "local":
        return local_analyze(cv, job)

    client = client or get_crowdai_client()
    if provider == "crowdai":
        if not client.configured:
            raise CrowdAINotConfigured("CROWDAI_API_KEY tanımlı değil.")
        return crowdai_analyze(cv, job, client)

    # auto
    if client.configured:
        try:
            return crowdai_analyze(cv, job, client)
        except CrowdAINotConfigured:
            raise
        except CrowdAIError as exc:
            analysis = local_analyze(cv, job)
            analysis.integrity_notes.append(f"CrowdAI hatası, yerel motora düşüldü: {exc}")
            return analysis
    return local_analyze(cv, job)


# --------------------------------------------------------------------------- #
# Geriye dönük uyum
# --------------------------------------------------------------------------- #
def ilana_ozel_cv_olustur(cv_metni: str, ilan: Dict[str, object], anahtar_kelimeler=None) -> str:
    """Eski `aktar_api.py` çağrılarını destekleyen sarmalayıcı.

    Anahtar kelimeleri ilan metninde bulup CV'den ilgili satırları seçer ve
    başlık üretir. Yeni akışta `matcher_cv.build_tailored_cv` tercih edilir.
    """
    from matcher_cv import build_tailored_cv

    cv = BaseCV(id="base", raw_text=cv_metni or "")
    job = JobPosting(
        id="legacy",
        source=str(ilan.get("source") or "legacy"),
        title=str(ilan.get("baslik") or ilan.get("title") or ""),
        company=str(ilan.get("firma") or ilan.get("company") or ""),
        description=str(ilan.get("aciklama") or ilan.get("description") or ""),
        apply_url=str(ilan.get("basvuru_linki") or ilan.get("apply_url") or ""),
    )
    tailored = build_tailored_cv(cv, job, provider="local")
    return tailored.tailored_cv_text


def analiz_ve_cv_uret(cv: BaseCV, job: JobPosting, provider: str = "auto") -> Tuple[JobAnalysis, "object"]:
    """Analiz ve içerik üretimini tek çağrıda yapar."""
    from matcher_cv import build_tailored_cv

    analysis = analyze_job(cv, job, provider=provider)
    tailored = build_tailored_cv(cv, job, analysis=analysis, provider=provider)
    return analysis, tailored


def dumps(payload: Dict[str, object]) -> str:
    """Testler ve loglar için JSON dökümü."""
    return json.dumps(payload, ensure_ascii=False, indent=2)
