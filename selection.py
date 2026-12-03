"""Yapay zekâ destekli ilan seçimi.

Toplanan ilanlar arasından **Referans Ana CV'ye uygun olanları** seçer. Karar
üç seviyeli olarak verilir:

* `selected` — ilan CV ile güçlü örtüşüyor, başvurulmaya değer.
* `review`   — kısmi örtüşme; insan incelemesi gerekir.
* `rejected` — ilan CV'nin dışında; başvurulmamalı.

CrowdAI kullanılabiliyorsa model kararı ve gerekçeyi üretir; ancak:
* model yalnızca sunucuda sunulan ilan kimlikleri hakkında karar verebilir,
* modelin "selected" demesi tek başına yeterli değildir — yerel puan eşiği de
  sağlanmalıdır (Ana CV gerçeklerini uydurma riskine karşı),
* gerekçe yalnızca Ana CV'de geçen yetkinliklere dayanabilir.
"""
from __future__ import annotations

import json
import re
from typing import Dict, List, Optional, Sequence, Tuple

from crowdai_client import CrowdAIClient, CrowdAIError, CrowdAINotConfigured, get_crowdai_client
from cv_analyzer import base_cv_text, job_text, local_analyze
from models import BaseCV, JobAnalysis, JobPosting, JobSelection
from skills import canonicalize, unsupported_skills
from utils import new_id, utc_now

# --------------------------------------------------------------------------- #
# Promptlar
# --------------------------------------------------------------------------- #
SELECTION_SYSTEM_PROMPT = """Sen kıdemli bir teknik işe alım danışmanısın ve başvuru stratejisti sensin.
Sana verilen REFERANS ANA CV ile bir dizi İŞ İLANI verilir. Adayın profiliyle en iyi eşleşen ilanları seç.

Kurallar:
- Yalnızca verilen metinlerdeki bilgilere dayan. Yeni yetkinlik, deneyim veya eğitim uydurma.
- Yalnızca sana verilen ilan kimlikleri (job_id) hakkında karar ver; listede olmayan kimlik üretme.
- REFERANS ANA CV'de olmayan bir yetkinliği gerekçede "adayın deneyimi" gibi sunma.
- Aynı ilanı iki kez değerlendirme.
- Karar verirken ilanın gerçek gereksinimleri ile adayın gerçek deneyimini karşılaştır.

Çıktıyı yalnızca geçerli bir JSON nesnesi olarak döndür:
{
  "selections": [
    {
      "job_id": "...",
      "verdict": "selected | review | rejected",
      "reason": "<tek cümlelik, somut gerekçe>",
      "matched_skills": ["..."],
      "gap_skills": ["..."]
    }
  ]
}"""

SELECTION_USER_TEMPLATE = """REFERANS ANA CV
{base_cv}

İŞ İLANLARI
{jobs}

Yalnızca JSON nesnesi döndür."""


class SelectionError(RuntimeError):
    """Seçim sırasında oluşan hata."""


# --------------------------------------------------------------------------- #
# Yardımcılar
# --------------------------------------------------------------------------- #
def _verdict_for(score: int, min_score: int, review_score: int) -> str:
    """Puan eşiklerinden karar türetir."""
    if score >= min_score:
        return "selected"
    if score >= review_score:
        return "review"
    return "rejected"


def _compact_job(job: JobPosting, analysis: Optional[JobAnalysis]) -> str:
    """Modele gönderilecek kısa ilan özeti."""
    skills = analysis.matched_skills if analysis else []
    gaps = analysis.gap_skills if analysis else []
    description = " ".join((job.description or "").split())[:400]
    return json.dumps(
        {
            "job_id": job.id,
            "title": job.title,
            "company": job.company,
            "location": job.location,
            "source": job.source,
            "score": analysis.match_score if analysis else 0,
            "matched": skills,
            "gaps": gaps,
            "description": description,
        },
        ensure_ascii=False,
    )


#: Başlık eşleştirmesi için alan grupları (ilan metni olmayan kaynaklarda kullanılır).
_FIELD_GROUPS: Dict[str, Tuple[str, ...]] = {
    "yazilim": (
        "yazilim", "software", "developer", "gelistirici", "programci", "programmer", "full stack",
        "fullstack", "full-stack", "frontend", "front-end", "backend", "back-end", "web", "mobil", "mobile",
        "react", "python", "java", "javascript", "node", "fastapi", ".net", "devops",
    ),
    "bilisim": (
        "bilisim", "bilgi islem", "bilgi teknolojileri", "it ", "sistem", "network", "ag ", "teknik destek",
        "help desk", "helpdesk", "service desk", "siber", "guvenlik", "security", "donanim", "bilgisayar",
    ),
    "veri": ("veri", "data", "analist", "analyst", "yapay zeka", "machine learning", "bi ", "raporlama"),
}

#: Bu uzunluğun altındaki ilan metinleri gereksinim çıkarmak için yetersiz sayılır.
_MIN_DESCRIPTION_CHARS = 200


def _fold(text: str) -> str:
    table = str.maketrans("ıİçÇğĞöÖşŞüÜâÂîÎûÛ", "iicCgGoOsSuUaAiIuU")
    return f" {(text or '').translate(table).lower()} "


def _has_word(folded: str, word: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(word.strip())}(?![a-z0-9])", folded) is not None


def _field_groups(text: str) -> set:
    folded = _fold(text)
    return {group for group, words in _FIELD_GROUPS.items() if any(_has_word(folded, w) for w in words)}


def lacks_job_text(job: JobPosting, analysis: JobAnalysis) -> bool:
    """İlanda gereksinim çıkarılabilecek metin yok mu? (Kariyer.net kartı, İŞKUR listesi…)"""
    return (
        not analysis.matched_skills
        and not analysis.gap_skills
        and len((job.description or "").strip()) < _MIN_DESCRIPTION_CHARS
    )


def title_matches_cv(cv: BaseCV, job: JobPosting) -> bool:
    """İlan başlığı Ana CV'nin alanıyla (unvanlar, özet, beceriler) aynı alanda mı?"""
    cv_parts = [cv.summary, " ".join(cv.skills)]
    cv_parts += [f"{item.title} {item.company}" for item in cv.experience]
    cv_parts += [f"{item.name} {item.role}" for item in cv.projects]
    cv_parts += [f"{item.degree} {item.field}" for item in cv.education]
    title_groups = _field_groups(job.title)
    if title_groups & _field_groups(" ".join(p for p in cv_parts if p)):
        return True
    folded_title = _fold(job.title)
    return any(len(skill) >= 3 and _has_word(folded_title, _fold(skill)) for skill in cv.skills)


def _local_reasons(job: JobPosting, analysis: JobAnalysis) -> List[str]:
    """Yerel (deterministik) gerekçe üretimi."""
    reasons: List[str] = []
    if analysis.matched_skills:
        reasons.append(
            "Ana CV'de doğrudan geçen yetkinlikler: " + ", ".join(analysis.matched_skills[:6]) + "."
        )
    if analysis.gap_skills:
        reasons.append("Ana CV'de bulunmayan gereksinimler: " + ", ".join(analysis.gap_skills[:6]) + ".")
    if not analysis.matched_skills:
        reasons.append("İlan gereksinimlerinin hiçbiri Ana CV'de doğrudan karşılanmıyor.")
    if job.company:
        reasons.append(f"Şirket: {job.company}.")
    return reasons


# --------------------------------------------------------------------------- #
# Yerel seçim
# --------------------------------------------------------------------------- #
def local_select(
    cv: BaseCV,
    jobs: Sequence[JobPosting],
    analyses: Dict[str, JobAnalysis],
    *,
    min_score: int,
    review_score: int,
) -> List[JobSelection]:
    """Deterministik seçim: her ilan için yerel analiz puanına göre karar."""
    # Önce eksik analizler hesaplanır; sıralama puana göre yapılır.
    scored: List[Tuple[int, JobPosting, JobAnalysis]] = []
    for job in jobs:
        analysis = analyses.get(job.id)
        if analysis is None:
            analysis = local_analyze(cv, job)
            analyses[job.id] = analysis
        scored.append((analysis.match_score, job, analysis))

    scored.sort(key=lambda entry: entry[0], reverse=True)

    selections: List[JobSelection] = []
    for rank, (score, job, analysis) in enumerate(scored, start=1):
        verdict = _verdict_for(score, min_score, review_score)
        reasons = _local_reasons(job, analysis)
        if lacks_job_text(job, analysis):
            # Gereksinim metni yoksa puan anlamsızdır: otomatik "seçildi" de "reddedildi" de
            # denmez; başlık CV alanıyla örtüşüyorsa insan incelemesine bırakılır.
            if title_matches_cv(cv, job):
                verdict = "review"
                reasons = [
                    "Kaynak ilan metnini vermiyor (yalnızca başlık); başlık Ana CV'nizin alanıyla örtüşüyor. "
                    "Gereksinimleri ilan sayfasından kontrol edin."
                ] + ([f"Şirket: {job.company}."] if job.company else [])
            else:
                verdict = "rejected"
                reasons = ["Kaynak ilan metnini vermiyor; başlık Ana CV'nizin alanıyla örtüşmüyor."] + (
                    [f"Şirket: {job.company}."] if job.company else []
                )
        selections.append(
            JobSelection(
                id=new_id("sel_"),
                job_id=job.id,
                verdict=verdict,
                match_score=score,
                rank=rank,
                reasons=reasons,
                matched_skills=analysis.matched_skills,
                gap_skills=analysis.gap_skills,
                provider="local",
                model="deterministic-v1",
                created_at=utc_now(),
            )
        )
    return selections


# --------------------------------------------------------------------------- #
# CrowdAI seçimi
# --------------------------------------------------------------------------- #
def _parse_selection_payload(payload: object) -> List[Dict[str, object]]:
    if isinstance(payload, dict):
        items = payload.get("selections")
    elif isinstance(payload, list):
        items = payload
    else:
        items = None
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, dict)]


def crowdai_select(
    cv: BaseCV,
    jobs: Sequence[JobPosting],
    analyses: Dict[str, JobAnalysis],
    *,
    min_score: int,
    review_score: int,
    client: Optional[CrowdAIClient] = None,
) -> Tuple[List[JobSelection], str, str]:
    """Modelden seçim ister; çıktı Ana CV'ye ve yerel puanlara göre doğrulanır."""
    client = client or get_crowdai_client()
    if not client.configured:
        raise CrowdAINotConfigured("CrowdAI yapılandırılmamış.")

    allowed = {job.id: job for job in jobs}
    if not allowed:
        return [], "crowdai", client.settings.crowdai_model

    cv_text = base_cv_text(cv)
    jobs_block = "\n".join(_compact_job(job, analyses.get(job.id)) for job in jobs)
    user_prompt = SELECTION_USER_TEMPLATE.format(base_cv=cv_text, jobs=jobs_block)
    response = client.chat_json(SELECTION_SYSTEM_PROMPT, user_prompt, max_tokens=2000)
    items = _parse_selection_payload(response.data)

    selections: List[JobSelection] = []
    seen: set = set()

    for item in items:
        job_id = str(item.get("job_id") or "").strip()
        if job_id not in allowed or job_id in seen:
            # Sunulmayan veya yinelenen ilan yok sayılır.
            continue
        seen.add(job_id)
        job = allowed[job_id]
        analysis = analyses.get(job_id)
        if analysis is None:
            analysis = local_analyze(cv, job)
            analyses[job_id] = analysis

        score = analysis.match_score
        verdict = str(item.get("verdict") or "").strip().lower()
        if verdict not in {"selected", "review", "rejected"}:
            verdict = _verdict_for(score, min_score, review_score)

        # Model puan eşiğini aşan bir ilanı "selected" ilan edemez: gerçek
        # doğrulama yerel analizdir (Ana CV gerçeklerini uydurma koruması).
        if verdict == "selected" and score < min_score:
            verdict = _verdict_for(score, min_score, review_score)
        elif verdict == "rejected" and score >= min_score:
            verdict = "review"

        matched = [str(s) for s in (item.get("matched_skills") or []) if isinstance(s, str)]
        gaps = [str(s) for s in (item.get("gap_skills") or []) if isinstance(s, str)]
        # Modelin yetenlik listeleri yalnızca yerel analizin Ana CV'ye karşı
        # doğruladığı maddelerle kesişir; model yeni yetkinlik uyduramaz.
        verified_matched = {canonicalize(s).lower() for s in analysis.matched_skills}
        verified_gaps = {canonicalize(s).lower() for s in analysis.gap_skills}
        matched = [s for s in matched if canonicalize(s).lower() in verified_matched]
        gaps = [s for s in gaps if canonicalize(s).lower() in verified_gaps]

        reason = str(item.get("reason") or "").strip()
        reasons: List[str] = []
        if reason:
            # Gerekçe de Ana CV'ye dayanmalı; modelin uydurduğu yetkinlikler
            # gerekçeden düşürülüp karar yerel analize bağlanır.
            unsupported = unsupported_skills(reason, cv_text)
            if unsupported:
                reasons.append(
                    "Model gerekçesi Ana CV'de doğrulanamadı (desteklenmeyen yetkinlik: "
                    + ", ".join(unsupported)
                    + "); karar yerel analize dayandırıldı."
                )
            else:
                reasons.append(reason)
        reasons.extend(_local_reasons(job, analysis))
        reasons = reasons[:6]

        selections.append(
            JobSelection(
                id=new_id("sel_"),
                job_id=job_id,
                verdict=verdict,
                match_score=score,
                rank=0,
                reasons=reasons,
                matched_skills=matched or analysis.matched_skills,
                gap_skills=gaps or analysis.gap_skills,
                provider="crowdai",
                model=response.model,
                created_at=utc_now(),
            )
        )

    # Modelin atladığı ilanlar yerel puanla karara bağlanır.
    for job in jobs:
        if job.id in seen:
            continue
        analysis = analyses.get(job.id)
        if analysis is None:
            analysis = local_analyze(cv, job)
            analyses[job.id] = analysis
        selections.append(
            JobSelection(
                id=new_id("sel_"),
                job_id=job.id,
                verdict=_verdict_for(analysis.match_score, min_score, review_score),
                match_score=analysis.match_score,
                rank=0,
                reasons=_local_reasons(job, analysis),
                matched_skills=analysis.matched_skills,
                gap_skills=analysis.gap_skills,
                provider="crowdai",
                model=response.model,
                created_at=utc_now(),
            )
        )

    selections.sort(key=lambda item: (item.match_score, item.job_id), reverse=True)
    for rank, selection in enumerate(selections, start=1):
        selection.rank = rank
    return selections, "crowdai", response.model


# --------------------------------------------------------------------------- #
# Genel giriş noktası
# --------------------------------------------------------------------------- #
def select_jobs(
    cv: BaseCV,
    jobs: Sequence[JobPosting],
    analyses: Dict[str, JobAnalysis],
    *,
    provider: str = "auto",
    min_score: int = 60,
    review_score: int = 40,
    client: Optional[CrowdAIClient] = None,
) -> Tuple[List[JobSelection], str, str]:
    """İlanları CV'ye göre seçer. Dönüş: (seçimler, sağlayıcı, model)."""
    provider = (provider or "auto").lower()
    if review_score > min_score:
        review_score = min_score

    if provider == "local":
        selections = local_select(
            cv, jobs, analyses, min_score=min_score, review_score=review_score
        )
        return selections, "local", "deterministic-v1"

    client = client or get_crowdai_client()
    if provider == "crowdai":
        if not client.configured:
            raise CrowdAINotConfigured("CROWDAI_API_KEY tanımlı değil.")
        return crowdai_select(
            cv, jobs, analyses, min_score=min_score, review_score=review_score, client=client
        )

    # auto
    if client.configured:
        try:
            return crowdai_select(
                cv, jobs, analyses, min_score=min_score, review_score=review_score, client=client
            )
        except CrowdAINotConfigured:
            raise
        except CrowdAIError:
            selections = local_select(
                cv, jobs, analyses, min_score=min_score, review_score=review_score
            )
            return selections, "local", "deterministic-v1"
    selections = local_select(cv, jobs, analyses, min_score=min_score, review_score=review_score)
    return selections, "local", "deterministic-v1"
