"""FastAPI/Pydantic sözleşmesi ve veritabanı varlıkları.

Buradaki modeller hem SQLite/Postgres şemasının hem de `/openapi.json`
sözleşmesinin tek kaynağıdır; alan adları şemadaki tablo adlarıyla birebir eşlenir.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, computed_field, field_validator

from jobmatch.core.utils import new_id, utc_now

JobStatus = Literal["new", "analyzed", "tailored", "approved", "submitted", "skipped", "error"]
RecommendedAction = Literal["strong_apply", "tailor_and_review", "skip"]
ApprovalStatus = Literal["pending", "approved", "rejected"]
DispatchChannel = Literal["email", "ats_api", "manual_portal"]
DeliveryStatus = Literal["queued", "sent", "failed"]
ProviderChoice = Literal["auto", "crowdai", "local"]
ScrapeMode = Literal["live", "seed", "mixed"]
RunStatus = Literal["ok", "partial", "failed"]


# --------------------------------------------------------------------------- #
# 1) base_cv
# --------------------------------------------------------------------------- #
class ContactInfo(BaseModel):
    email: str = ""
    phone: str = ""
    location: str = ""
    linkedin: str = ""
    github: str = ""
    website: str = ""


class EducationItem(BaseModel):
    institution: str = ""
    degree: str = ""
    field: str = ""
    start_date: str = ""
    end_date: str = ""
    description: str = ""


class ExperienceItem(BaseModel):
    id: str = ""
    company: str = ""
    title: str = ""
    start_date: str = ""
    end_date: str = ""
    location: str = ""
    bullets: List[str] = Field(default_factory=list)


class ProjectItem(BaseModel):
    id: str = ""
    name: str = ""
    role: str = ""
    period: str = ""
    link: str = ""
    bullets: List[str] = Field(default_factory=list)


class CertificationItem(BaseModel):
    name: str = ""
    issuer: str = ""
    date: str = ""


class LanguageItem(BaseModel):
    name: str = ""
    level: str = ""


class ActivityItem(BaseModel):
    """Gönüllülük, etkinlik, yarışma, program katılımı vb."""

    name: str = ""
    organization: str = ""
    date: str = ""
    description: str = ""


class BaseCV(BaseModel):
    """Değişmez referans özgeçmiş. Yapay zekâ çıktıları yalnızca bu kaydı temel alır."""

    id: str = "base"
    full_name: str = ""
    contact_info: ContactInfo = Field(default_factory=ContactInfo)
    summary: str = ""
    education: List[EducationItem] = Field(default_factory=list)
    experience: List[ExperienceItem] = Field(default_factory=list)
    projects: List[ProjectItem] = Field(default_factory=list)
    skills: List[str] = Field(default_factory=list)
    certifications: List[CertificationItem] = Field(default_factory=list)
    languages: List[LanguageItem] = Field(default_factory=list)
    activities: List[ActivityItem] = Field(default_factory=list)
    raw_text: str = ""
    is_reference: bool = True
    is_demo: bool = False
    updated_at: str = Field(default_factory=utc_now)


class BaseCVUpdate(BaseModel):
    """Panelden gelen güncelleme; `id`/`is_reference` sunucuda sabit tutulur."""

    full_name: str = ""
    contact_info: ContactInfo = Field(default_factory=ContactInfo)
    summary: str = ""
    education: List[EducationItem] = Field(default_factory=list)
    experience: List[ExperienceItem] = Field(default_factory=list)
    projects: List[ProjectItem] = Field(default_factory=list)
    skills: List[str] = Field(default_factory=list)
    certifications: List[CertificationItem] = Field(default_factory=list)
    languages: List[LanguageItem] = Field(default_factory=list)
    activities: List[ActivityItem] = Field(default_factory=list)
    raw_text: Optional[str] = None


class BaseCVParseRequest(BaseModel):
    text: str


# --------------------------------------------------------------------------- #
# 2) job_postings
# --------------------------------------------------------------------------- #
class JobPosting(BaseModel):
    id: str = Field(default_factory=lambda: new_id("job_"))
    source: str
    external_id: str = ""
    title: str
    company: str = ""
    location: str = ""
    employment_type: str = ""
    description: str = ""
    apply_url: str = ""
    content_hash: str = ""
    status: JobStatus = "new"
    query: str = ""
    is_demo: bool = False
    created_at: str = Field(default_factory=utc_now)
    #: Kaynakta en son ne zaman görüldü (her çekimde güncellenir).
    last_seen_at: str = ""
    #: İlan içeriği (başlık/açıklama/konum...) en son ne zaman değişti.
    updated_at: str = ""
    #: Son başvuru tarihi (YYYY-AA-GG); kaynak veya ilan metni vermiyorsa boş.
    expires_at: str = ""
    #: "Türkçeye çevir" ile üretilen çeviri (bir kez çevrilir, saklanır).
    title_tr: str = ""
    description_tr: str = ""


class JobTranslation(BaseModel):
    title: str
    description: str
    #: Daha önce çevrilip saklanmış mı (anında döner).
    cached: bool = False


class ApplyLink(BaseModel):
    """sources/deep_links.py çıktısı: normalize edilmiş başvuru bağlantısı ve izleme verisi."""

    apply_url: str = ""
    canonical_url: str = ""
    source: str = ""
    external_id: str = ""
    is_direct: bool = False
    search_fallback_url: str = ""
    tracking: Dict[str, str] = Field(default_factory=dict)
    instructions: str = ""


class JobStatusUpdate(BaseModel):
    status: JobStatus


PickDecision = Literal["picked", "passed", ""]


class JobPickUpdate(BaseModel):
    """İlanı tek tek incelerken verilen karar ("" kararı geri alır)."""

    decision: PickDecision


# --------------------------------------------------------------------------- #
# 3) job_analyses
# --------------------------------------------------------------------------- #
class SkillEvidence(BaseModel):
    skill: str
    source: Literal["base_cv", "job"]
    excerpt: str = ""


class JobAnalysis(BaseModel):
    id: str = Field(default_factory=lambda: new_id("anl_"))
    job_id: str
    match_score: int = Field(ge=0, le=100)
    matched_skills: List[str] = Field(default_factory=list)
    gap_skills: List[str] = Field(default_factory=list)
    fit_summary: str = ""
    recommended_action: RecommendedAction
    created_at: str = Field(default_factory=utc_now)
    provider: str = "local"
    model: str = ""
    evidence: List[SkillEvidence] = Field(default_factory=list)
    unverified_claims: List[str] = Field(default_factory=list)
    integrity_notes: List[str] = Field(default_factory=list)
    # Analizin dayandığı ilan içeriğinin özeti; ilan değişirse yeniden analiz tetiklenir.
    job_hash: str = ""

    @computed_field  # type: ignore[prop-decorator]
    @property
    def missing_or_gap_skills(self) -> List[str]:
        """Şartnamedeki alternatif alan adı."""
        return self.gap_skills

    @computed_field  # type: ignore[prop-decorator]
    @property
    def role_fit_summary(self) -> str:
        """Şartnamedeki alternatif alan adı."""
        return self.fit_summary


class AnalysisSummary(BaseModel):
    id: str
    match_score: int
    matched_skills: List[str] = Field(default_factory=list)
    gap_skills: List[str] = Field(default_factory=list)
    fit_summary: str = ""
    recommended_action: RecommendedAction
    provider: str = "local"
    created_at: str = ""


# --------------------------------------------------------------------------- #
# 4) tailored_applications
# --------------------------------------------------------------------------- #
class TailoredExperience(BaseModel):
    source_id: str = ""
    company: str = ""
    title: str = ""
    start_date: str = ""
    end_date: str = ""
    location: str = ""
    bullets: List[str] = Field(default_factory=list)


class TailoredProject(BaseModel):
    source_id: str = ""
    name: str = ""
    role: str = ""
    period: str = ""
    link: str = ""
    bullets: List[str] = Field(default_factory=list)


class TailoredCVStructured(BaseModel):
    headline: str = ""
    summary: str = ""
    experience: List[TailoredExperience] = Field(default_factory=list)
    projects: List[TailoredProject] = Field(default_factory=list)
    education: List[EducationItem] = Field(default_factory=list)
    skills: List[str] = Field(default_factory=list)
    certifications: List[CertificationItem] = Field(default_factory=list)
    languages: List[LanguageItem] = Field(default_factory=list)
    activities: List[ActivityItem] = Field(default_factory=list)


class GroundingNote(BaseModel):
    """Üretilen bir vurgunun Ana CV'deki hangi gerçek kayda dayandığını gösterir."""

    claim: str
    source_section: Literal[
        "summary", "experience", "projects", "skills", "education", "certifications", "languages", "activities",
        "cover_letter",
    ]
    source_ref: str = ""
    source_excerpt: str = ""
    method: Literal["verbatim", "reordered", "rephrased", "derived_from_base_cv"]


class IntegrityReport(BaseModel):
    verified: bool = True
    dropped_claims: List[str] = Field(default_factory=list)
    replaced_with_base: List[str] = Field(default_factory=list)
    notes: List[str] = Field(default_factory=list)
    checked_at: str = Field(default_factory=utc_now)


class TailoredApplication(BaseModel):
    id: str = Field(default_factory=lambda: new_id("app_"))
    job_id: str
    tailored_cv_text: str
    tailored_cv_structured: TailoredCVStructured
    cover_letter: str
    grounding_audit: List[GroundingNote] = Field(default_factory=list)
    approval_status: ApprovalStatus = "pending"
    approved_at: Optional[str] = None
    content_fingerprint: Optional[str] = None
    provider: str = "local"
    model: str = ""
    integrity: IntegrityReport = Field(default_factory=IntegrityReport)
    created_at: str = Field(default_factory=utc_now)
    updated_at: str = Field(default_factory=utc_now)


class ApplicationUpdate(BaseModel):
    tailored_cv_text: Optional[str] = None
    cover_letter: Optional[str] = None


# --------------------------------------------------------------------------- #
# generated_cvs — ilana özel CV'lerin PDF kayıtları
# --------------------------------------------------------------------------- #
CvLanguage = Literal["tr", "en"]
GeneratedCvStatus = Literal["generated", "updated", "failed"]


class GeneratedCV(BaseModel):
    id: str = Field(default_factory=lambda: new_id("gcv_"))
    user_id: str = "local"
    job_id: str
    application_id: str = ""
    company: str = ""
    job_title: str = ""
    language: CvLanguage = "tr"
    status: GeneratedCvStatus = "generated"
    #: Veri klasörüne göreli yol (ör. ``generated_cvs/gcv_x.pdf``); başarısızsa boş.
    pdf_path: str = ""
    error: str = ""
    source_fingerprint: str = ""
    base_cv_updated_at: str = ""
    #: Ana CV içeriğinin özeti: değişince "profil değişti" uyarısı gösterilir.
    base_cv_fingerprint: str = ""
    created_at: str = Field(default_factory=utc_now)
    updated_at: str = Field(default_factory=utc_now)


class GeneratedCVView(GeneratedCV):
    file_name: str = ""
    file_size: int = 0
    file_available: bool = False
    #: Ana CV bu PDF üretildikten sonra güncellendi (yeniden üretim önerilir).
    profile_changed: bool = False
    #: Stüdyoda CV metni bu PDF'ten sonra düzenlendi.
    content_changed: bool = False
    job_exists: bool = True


class GenerateCvRequest(BaseModel):
    job_id: str
    language: Literal["auto", "tr", "en"] = "auto"
    #: True: ilana özel içerik güncel Ana CV'den yeniden üretilir (Stüdyo düzenlemeleri kaybolur).
    retailor: bool = False


class RegenerateCvRequest(BaseModel):
    retailor: bool = True


# --------------------------------------------------------------------------- #
# 5) dispatch_logs
# --------------------------------------------------------------------------- #
class DispatchLog(BaseModel):
    id: str = Field(default_factory=lambda: new_id("dsp_"))
    application_id: str
    channel: DispatchChannel
    recipient_or_endpoint: str = ""
    delivery_status: DeliveryStatus
    response_payload: Dict[str, Any] = Field(default_factory=dict)
    message_id: str = ""
    dispatched_at: str = Field(default_factory=utc_now)


# --------------------------------------------------------------------------- #
# İstek / yanıt gövdeleri
# --------------------------------------------------------------------------- #
class ScrapeRequest(BaseModel):
    sources: Optional[List[str]] = None
    query: str = ""
    location: str = ""
    limit: int = Field(default=20, ge=1, le=200)
    live: Optional[bool] = None
    analyze_after: bool = False
    provider: ProviderChoice = "auto"
    min_score: Optional[int] = Field(default=None, ge=0, le=100)


class ScrapeRun(BaseModel):
    id: str = Field(default_factory=lambda: new_id("run_"))
    started_at: str = Field(default_factory=utc_now)
    finished_at: str = ""
    mode: ScrapeMode = "seed"
    sources: List[str] = Field(default_factory=list)
    query: str = ""
    location: str = ""
    requested: int = 0
    fetched: int = 0
    inserted: int = 0
    duplicates: int = 0
    #: Zaten kayıtlı olup kaynakta içeriği değiştiği için güncellenen ilan sayısı.
    updated: int = 0
    errors: List[str] = Field(default_factory=list)
    #: Hata olmayan bilgi notları (önbellekten servis, aralık beklemesi, proxy yedeği...).
    notes: List[str] = Field(default_factory=list)
    status: RunStatus = "ok"


# --------------------------------------------------------------------------- #
# 6) job_selections — CV'ye uygunluk seçimi (yapay zekâ destekli)
# --------------------------------------------------------------------------- #
SelectionVerdict = Literal["selected", "review", "rejected"]
RunTrigger = Literal["manual", "auto", "selection"]


class JobSelection(BaseModel):
    """Bir ilanın CV'ye uygunluğu hakkındaki seçim kararı."""

    id: str = Field(default_factory=lambda: new_id("sel_"))
    job_id: str
    verdict: SelectionVerdict
    match_score: int = Field(ge=0, le=100)
    rank: int = 0
    reasons: List[str] = Field(default_factory=list)
    matched_skills: List[str] = Field(default_factory=list)
    gap_skills: List[str] = Field(default_factory=list)
    provider: str = "local"
    model: str = ""
    created_at: str = Field(default_factory=utc_now)
    job_title: str = ""
    job_company: str = ""
    job_source: str = ""
    apply_url: str = ""


class SelectionRequest(BaseModel):
    """Hangi ilanların seçileceğini ve eşikleri belirleyen istek."""

    job_ids: List[str] = Field(default_factory=list)
    all: bool = True
    limit: int = Field(default=50, ge=1, le=200)
    provider: ProviderChoice = "auto"
    min_score: int = Field(default=60, ge=0, le=100, description="Bu puanın üzeri 'selected'")
    review_score: int = Field(default=40, ge=0, le=100, description="Bu puanın üzeri 'review'")
    apply: bool = Field(default=True, description="Reddedilen ilanlar 'skipped' olarak işaretlensin mi?")
    only_unspecified: bool = Field(default=False, description="Yalnızca henüz seçilmemiş ilanlar")


class SelectionResponse(BaseModel):
    selections: List[JobSelection] = Field(default_factory=list)
    selected_count: int = 0
    review_count: int = 0
    rejected_count: int = 0
    provider: str = "local"
    model: str = ""


class ScrapeRunView(ScrapeRun):
    """Zamanlanmış çekim çalışmalarının geçmişi."""

    trigger: RunTrigger = "manual"
    analyzed: int = 0
    selected: int = 0


class AutoCollectConfig(BaseModel):
    """Otomatik ilan toplama ayarları."""

    enabled: bool = False
    interval_minutes: int = Field(default=30, ge=1, le=1440)
    sources: List[str] = Field(default_factory=list)
    query: str = ""
    limit: int = Field(default=20, ge=1, le=200)
    live: bool = False
    analyze: bool = True
    select: bool = True
    provider: ProviderChoice = "auto"
    min_score: int = Field(default=60, ge=0, le=100)
    review_score: int = Field(default=40, ge=0, le=100)

    @field_validator("sources")
    @classmethod
    def _normalize_sources(cls, value: List[str]) -> List[str]:
        return [item.strip().lower() for item in value if item.strip()]


class AutoCollectStatus(BaseModel):
    config: AutoCollectConfig = Field(default_factory=AutoCollectConfig)
    running: bool = False
    last_run: Optional[ScrapeRunView] = None
    next_run_at: str = ""
    runs: List[ScrapeRunView] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# Günlük ilan özeti e-postası (kullanıcının kendi adresine)
# --------------------------------------------------------------------------- #
_TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


class EmailDigestConfig(BaseModel):
    """CV'ye uygun ilanların özetinin belirli saatlerde kullanıcıya e-postalanması."""

    enabled: bool = False
    recipient: str = ""
    #: Gönderim saatleri (SS:DD), `timezone` saat diliminde.
    send_times: List[str] = Field(default_factory=lambda: ["09:00"])
    timezone: str = "Europe/Istanbul"
    #: "İnceleme" (sınırda) ilanlar da eklensin mi? Varsayılan: yalnızca "Seçildi".
    include_review: bool = False
    max_jobs: int = Field(default=30, ge=1, le=200)
    #: Daha önce gönderilen ilanlar tekrar gönderilmesin.
    only_new: bool = True
    #: Yeni ilan yoksa da "bugün yeni ilan yok" e-postası gönderilsin mi?
    send_when_empty: bool = False

    @field_validator("recipient")
    @classmethod
    def _strip_recipient(cls, value: str) -> str:
        return (value or "").strip()

    @field_validator("send_times")
    @classmethod
    def _normalize_times(cls, value: List[str]) -> List[str]:
        result: List[str] = []
        for raw in value:
            text = (raw or "").strip().replace(".", ":")
            if not text:
                continue
            match = _TIME_RE.match(text)
            if not match:
                raise ValueError(f"Geçersiz saat: {raw!r} (SS:DD biçiminde olmalı, ör. 09:00)")
            normalized = f"{int(match.group(1)):02d}:{match.group(2)}"
            if normalized not in result:
                result.append(normalized)
        if not result:
            raise ValueError("En az bir gönderim saati gerekli.")
        return sorted(result)


class EmailDigestItem(BaseModel):
    job_id: str
    title: str = ""
    company: str = ""
    location: str = ""
    source: str = ""
    verdict: SelectionVerdict = "selected"
    match_score: int = 0
    matched_skills: List[str] = Field(default_factory=list)
    gap_skills: List[str] = Field(default_factory=list)
    apply_url: str = ""
    apply_note: str = ""


class EmailDigestPreview(BaseModel):
    subject: str = ""
    text: str = ""
    html: str = ""
    items: List[EmailDigestItem] = Field(default_factory=list)
    generated_at: str = Field(default_factory=utc_now)


class EmailDigestSendResult(BaseModel):
    status: Literal["sent", "queued", "skipped", "failed"]
    count: int = 0
    recipient: str = ""
    subject: str = ""
    message: str = ""
    outbox_path: str = ""


class EmailDigestStatus(BaseModel):
    config: EmailDigestConfig = Field(default_factory=EmailDigestConfig)
    running: bool = False
    email_mode: str = "outbox"
    smtp_configured: bool = False
    sender: str = ""
    timezone_label: str = ""
    now_local: str = ""
    next_send_at: str = ""
    last_sent_at: str = ""
    last_result: str = ""
    last_count: int = 0
    pending_count: int = 0


class SelectionSummary(BaseModel):
    """İlanın CV'ye uygunluğa göre seçim kararı (özet)."""

    verdict: SelectionVerdict = "review"
    match_score: int = 0
    rank: int = 0
    reasons: List[str] = Field(default_factory=list)
    provider: str = "local"
    created_at: str = ""


class JobPostingView(JobPosting):
    analysis: Optional[AnalysisSummary] = None
    application_id: Optional[str] = None
    approval_status: Optional[ApprovalStatus] = None
    apply: Optional[ApplyLink] = None
    selection: Optional[SelectionSummary] = None
    #: Kullanıcının kendi kararı: "" (incelenmedi) | "picked" (seçtim) | "passed" (geçtim).
    pick: str = ""
    #: "active" | "expired" (son başvuru geçti) | "stale" (süresi geçmiş olabilir).
    expiry: str = "active"
    expiry_note: str = ""
    picked_at: str = ""


class JobDetail(BaseModel):
    job: JobPostingView
    analysis: Optional[JobAnalysis] = None
    application: Optional[TailoredApplication] = None


class ScrapeResponse(BaseModel):
    run: ScrapeRun
    jobs: List[JobPostingView] = Field(default_factory=list)
    analyses: List[JobAnalysis] = Field(default_factory=list)


class AnalyzeRequest(BaseModel):
    job_ids: List[str] = Field(default_factory=list)
    all_new: bool = False
    all: bool = False
    limit: int = Field(default=50, ge=1, le=200)
    provider: ProviderChoice = "auto"


class AnalyzeResponse(BaseModel):
    analyses: List[JobAnalysis] = Field(default_factory=list)
    skipped: List[str] = Field(default_factory=list)


class TailorRequest(BaseModel):
    job_id: str
    provider: ProviderChoice = "auto"
    regenerate: bool = False


class ApproveDispatchRequest(BaseModel):
    """İnsan onayı + aktarımın tek uçtan yürütüldüğü sözleşme."""

    application_id: str
    decision: Literal["approve", "reject"] = "approve"
    approval_confirmed: bool = False
    content_fingerprint: str = ""
    dispatch: bool = True
    channel: DispatchChannel = "email"
    recipient_or_endpoint: str = ""
    subject: str = ""
    body: str = ""
    attach_cv: bool = True
    note: str = ""


class ApproveDispatchResponse(BaseModel):
    application: TailoredApplication
    dispatch_log: Optional[DispatchLog] = None
    message: str = ""


# --------------------------------------------------------------------------- #
# Proxy / scraper operasyon kayıtları
# --------------------------------------------------------------------------- #
class ProxyState(BaseModel):
    url: str
    masked_url: str = Field(default="", description="Parolası gizlenmiş görünen adres")
    enabled: bool = True
    healthy: bool = True
    success_count: int = 0
    failure_count: int = 0
    consecutive_failures: int = 0
    avg_latency_ms: Optional[float] = None
    cooldown_until: float = 0.0
    last_checked_at: Optional[str] = None
    last_error: str = ""
    label: str = ""
    origin: str = "manual"
    added_at: str = ""
    is_direct: bool = False
    success_rate: float = 0.0
    in_cooldown: bool = False


class ProxyEntryRequest(BaseModel):
    """Havuza eklenen proxy."""

    url: str = Field(min_length=3, max_length=300)
    label: str = Field(default="", max_length=80)
    check: bool = Field(default=True, description="Eklendikten sonra sağlık kontrolü yapılsın mı?")


class ProxySettingsUpdate(BaseModel):
    """Havuz davranış ayarları."""

    rotation_strategy: Optional[str] = Field(default=None, description="random | round_robin | least_failures")
    allow_direct: Optional[bool] = Field(default=None, description="Doğrudan bağlantıya izin verilsin mi?")


class ProxyStats(BaseModel):
    """Havuz geneli toplu istatistik."""

    total: int = 0
    enabled: int = 0
    healthy: int = 0
    in_cooldown: int = 0
    success_count: int = 0
    failure_count: int = 0
    requests: int = 0
    success_rate: float = 0.0
    avg_latency_ms: Optional[float] = None
    rotations: int = 0
    blocks: int = 0


class ScraperSettings(BaseModel):
    live_enabled: bool = False
    sources: List[str] = Field(default_factory=list)
    enable_linkedin: bool = False
    min_delay_seconds: float = Field(default=0.8, ge=0.0, le=30.0)
    max_delay_seconds: float = Field(default=2.5, ge=0.0, le=60.0)
    max_retries: int = Field(default=3, ge=1, le=10)
    timeout_seconds: float = Field(default=20.0, ge=1.0, le=120.0)
    backoff_base_seconds: float = Field(default=2.0, ge=0.0, le=60.0)
    detail_fetch_limit: int = Field(default=5, ge=0, le=50)
    proxy_urls: List[str] = Field(default_factory=list)
    rotation_strategy: str = "random"
    allow_direct: bool = True
    persist_stats: bool = True

    @field_validator("sources")
    @classmethod
    def _known_sources(cls, value: List[str]) -> List[str]:
        return [item.strip().lower() for item in value if item.strip()]


class ProxyOverview(BaseModel):
    proxies: List[ProxyState] = Field(default_factory=list)
    settings: ScraperSettings
    live_allowed_sources: List[str] = Field(default_factory=list)
    stats: ProxyStats = Field(default_factory=ProxyStats)
    rotation_strategy: str = "random"
    allow_direct: bool = True
    health_url: str = ""


class CrowdAIStatus(BaseModel):
    configured: bool
    base_url: str
    model: str
    fallback: str = "local"


class HealthStatus(BaseModel):
    status: str = "ok"
    crowdai: CrowdAIStatus
    database: str = "ok"
    live_scraping: bool = False
    email_mode: str = "outbox"


# --------------------------------------------------------------------------- #
# Ortak görünüm modelleri
# --------------------------------------------------------------------------- #
class ApplicationView(TailoredApplication):
    job_title: str = ""
    job_company: str = ""
    job_source: str = ""
    apply_url: str = ""
    match_score: Optional[int] = None


class DispatchLogView(DispatchLog):
    job_title: str = ""
    job_company: str = ""
    application_approval_status: Optional[ApprovalStatus] = None


class OkResponse(BaseModel):
    ok: bool = True
    message: str = ""


# --------------------------------------------------------------------------- #
# Yönetim paneli
# --------------------------------------------------------------------------- #
class AdminCheck(BaseModel):
    """Yönetim panelindeki tek bir güvenlik/yapılandırma denetimi."""

    key: str
    label: str
    level: Literal["ok", "info", "warning"]
    detail: str = ""


class AdminFolder(BaseModel):
    key: str
    label: str
    path: str
    files: int = 0
    size_bytes: int = 0


class AdminBackup(BaseModel):
    name: str
    size_bytes: int
    created_at: str


class AdminSetting(BaseModel):
    """Panelde gösterilen ayar. Gizli değerler hiçbir zaman döndürülmez."""

    group: str
    key: str
    value: str
    secret: bool = False


class AdminOverview(BaseModel):
    version: str
    app_env: str
    python_version: str
    platform: str
    started_at: str
    uptime_seconds: int
    database_path: str
    database_size_bytes: int
    wal_size_bytes: int
    table_counts: Dict[str, int]
    demo_jobs: int
    folders: List[AdminFolder]
    backups: List[AdminBackup]
    checks: List[AdminCheck]
    settings: List[AdminSetting]
    allowed_hosts: List[str]
    allowed_origins: List[str]


class AdminMaintenanceResult(BaseModel):
    ok: bool = True
    message: str = ""
    size_before_bytes: int = 0
    size_after_bytes: int = 0
    backup: Optional[AdminBackup] = None


# --------------------------------------------------------------------------- #
# Kullanıcı hesapları
# --------------------------------------------------------------------------- #
UserRole = Literal["admin", "user"]


class UserPublic(BaseModel):
    """Yanıtlarda dönen kullanıcı bilgisi; parola özeti hiçbir zaman dahil edilmez."""

    id: str
    email: str
    display_name: str = ""
    role: UserRole = "user"
    #: Uygulama sahibi: yönetici başvurularını yalnızca o onaylar.
    is_owner: bool = False
    #: Yönetici başvurusu: "" | "pending" (onay bekliyor) | "rejected" (reddedildi).
    admin_request: str = ""
    admin_request_at: str = ""
    admin_request_note: str = ""
    is_active: bool = True
    #: Google / LinkedIn ile açılan hesabın henüz parolası yoksa False.
    has_password: bool = True
    created_at: str = ""
    last_login_at: str = ""
    #: Yönetici modu açık mı (Yönetim alanına parolayla yeniden girildi mi) ve ne zamana kadar.
    admin_mode: bool = False
    admin_until: str = ""


class AdminUserView(UserPublic):
    active_sessions: int = 0
    has_base_cv: bool = False
    applications: int = 0


class AuthStatus(BaseModel):
    """Giriş ekranının ihtiyaç duyduğu genel bilgi (oturum gerektirmez)."""

    registration_open: bool
    has_admin: bool
    #: Henüz uygulama sahibi yok: ilk yönetici kurulum koduyla belirlenir.
    setup_required: bool = False
    #: Yapılandırılmış dış giriş sağlayıcıları: [{"id": "google", "name": "Google"}, ...]
    oauth_providers: List[Dict[str, str]] = Field(default_factory=list)


class RegisterRequest(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)
    display_name: str = Field(default="", max_length=80)


class AppExchangeRequest(BaseModel):
    """Mobil uygulama: tarayıcıdaki Google/LinkedIn girişinden dönen kod + uygulamadaki doğrulayıcı."""

    code: str = Field(min_length=10, max_length=200)
    verifier: str = Field(min_length=43, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)
    #: Giriş ekranındaki "Yönetici girişi": yalnızca geliştirici hesapları; doğrudan yönetici modunda açar.
    admin: bool = False


class AdminModeRequest(BaseModel):
    password: str = Field(max_length=256)


class AdminApplyRequest(BaseModel):
    """Giriş ekranından yönetici başvurusu (oturum gerekmez; hesap bilgisiyle doğrulanır)."""

    email: str = Field(max_length=254)
    password: str = Field(max_length=256)
    #: Hesabı yoksa başvuruyla birlikte yeni hesap açılır.
    create_account: bool = False
    display_name: str = Field(default="", max_length=80)
    note: str = Field(default="", max_length=300)
    #: İlk yönetici için terminalde gösterilen kurulum kodu.
    setup_code: str = Field(default="", max_length=40)


class AdminRequestCreate(BaseModel):
    """Oturum açmış kullanıcının (Hesabım) yönetici başvurusu."""

    password: str = Field(max_length=256)
    note: str = Field(default="", max_length=300)
    setup_code: str = Field(default="", max_length=40)


class AdminApplyResult(BaseModel):
    status: Literal["approved", "pending"]
    message: str
    user: UserPublic


class Notification(BaseModel):
    id: str
    level: Literal["info", "warning", "error"] = "info"
    category: str = "system"
    title: str = ""
    message: str = ""
    count: int = 1
    created_at: str = ""
    last_at: str = ""
    read_at: str = ""


class NotificationSummary(BaseModel):
    unread: int = 0
    errors: int = 0
    warnings: int = 0
    items: List[Notification] = Field(default_factory=list)


class UserActivityEvent(BaseModel):
    kind: Literal["application", "generated_cv", "dispatch"]
    at: str = ""
    user_id: str = ""
    user_email: str = ""
    status: str = ""
    job_title: str = ""
    company: str = ""
    detail: str = ""


class ProfileUpdate(BaseModel):
    display_name: str = Field(max_length=80)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(max_length=256)


class AdminUserUpdate(BaseModel):
    role: Optional[UserRole] = None
    is_active: Optional[bool] = None


class AccountOverview(BaseModel):
    user: UserPublic
    active_sessions: int = 0
    has_base_cv: bool = False
    applications: int = 0
    generated_cvs: int = 0
    #: Bu hesaba bağlı dış giriş sağlayıcıları (ör. ["google", "linkedin"]).
    linked_providers: List[str] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# E-posta gelen kutusu (IMAP, salt okunur)
# --------------------------------------------------------------------------- #
InboxKind = Literal["reply", "job_alert"]
InboxCategory = Literal["interview", "rejection", "received", "other", "alert"]


class InboxSettings(BaseModel):
    """Kullanıcının IMAP hesabı. Parola yanıtlarda asla dönmez; şifreli saklanır."""

    enabled: bool = False
    host: str = Field(default="", max_length=253)
    port: int = 993
    use_ssl: bool = True
    username: str = Field(default="", max_length=254)
    folder: str = Field(default="INBOX", max_length=120)
    interval_minutes: int = Field(default=15, ge=5, le=1440)
    track_replies: bool = True
    import_job_alerts: bool = True


class InboxSettingsUpdate(InboxSettings):
    #: Boş bırakılırsa kayıtlı parola korunur.
    password: str = Field(default="", max_length=512)


class MailSenderUpdate(BaseModel):
    """Uygulama içinden girilen e-posta gönderici hesabı (SMTP).

    Bilinen sağlayıcılarda (Gmail, Outlook, Yandex, iCloud, Yahoo) yalnızca adres ve
    uygulama parolası yeterlidir; sunucu adresi kendiliğinden bulunur.
    """

    email: str = Field(default="", max_length=254)
    #: Boş bırakılırsa kayıtlı parola korunur (aynı adres için).
    password: str = Field(default="", max_length=512)
    from_name: str = Field(default="", max_length=120)
    host: str = Field(default="", max_length=253)
    port: int = 0


class MailSenderView(BaseModel):
    """Kayıtlı gönderici; parola asla dönmez."""

    configured: bool = False
    email: str = ""
    from_name: str = ""
    host: str = ""
    port: int = 0
    has_password: bool = False


class MailSenderStatus(BaseModel):
    """Kullanıcının e-postalarının hangi hesaptan gideceği."""

    own: MailSenderView = Field(default_factory=MailSenderView)
    #: Yöneticinin uygulama geneli göndericisi (veya .env SMTP) kullanılabilir mi?
    app_sender_available: bool = False
    #: "own" (kendi hesabı), "app" (uygulama göndericisi) veya "none" (gönderilmez, outbox).
    active: Literal["own", "app", "none"] = "none"
    active_address: str = ""


class MailSenderCheck(BaseModel):
    ok: bool
    message: str


class InboxMessage(BaseModel):
    id: str
    kind: InboxKind
    category: InboxCategory
    from_name: str = ""
    from_addr: str = ""
    subject: str = ""
    snippet: str = ""
    received_at: str = ""
    application_id: str = ""
    job_id: str = ""
    job_title: str = ""
    job_company: str = ""
    jobs_added: int = 0
    created_at: str = ""


class InboxStatus(BaseModel):
    settings: InboxSettings
    has_password: bool = False
    last_check_at: str = ""
    last_result: str = ""
    last_error: str = ""
    next_check_at: str = ""
    replies: int = 0
    job_alerts: int = 0


class InboxCheckResult(BaseModel):
    ok: bool
    message: str
    scanned: int = 0
    replies: int = 0
    job_alerts: int = 0
    jobs_added: int = 0


# --------------------------------------------------------------------------- #
# KPSS atama: puanlar, başvuru şartları ve uygunluk
# --------------------------------------------------------------------------- #
KpssGender = Literal["", "kadin", "erkek"]
EducationLevel = Literal["", "ortaogretim", "onlisans", "lisans", "yuksek_lisans", "doktora"]
MilitaryStatus = Literal["", "yapildi", "muaf", "tecilli", "yapilmadi"]
KpssCheckStatus = Literal["uygun", "uygun_degil", "bilgi_eksik", "kontrol"]
KpssVerdict = Literal["uygun", "uygun_degil", "kontrol"]

_PUAN_TURU_RE = re.compile(r"^(?:KPSS)?\s*-?\s*P\s*-?\s*(\d{1,3})$")


def normalize_puan_turu(value: str) -> str:
    """"KPSSP3", "kpss p3", "P 3" → "P3"; "EKPSS" → "EKPSS"; tanınmayan değer büyük harfle döner."""
    text = " ".join(str(value or "").split()).upper().replace("İ", "I")
    if not text:
        return ""
    if text.startswith("EKPSS"):
        return "EKPSS"
    match = _PUAN_TURU_RE.match(text)
    if match:
        return f"P{int(match.group(1))}"
    return text[:16]


class KpssScore(BaseModel):
    """Kullanıcının bir puan türündeki KPSS puanı."""

    puan_turu: str = Field(max_length=16, description="P3, P93, P94, P121, EKPSS…")
    puan: float = Field(ge=0, le=120)
    yil: Optional[int] = Field(default=None, ge=2000, le=2100, description="Sınav yılı")

    @field_validator("puan_turu")
    @classmethod
    def _normalize(cls, value: str) -> str:
        normalized = normalize_puan_turu(value)
        if not normalized:
            raise ValueError("Puan türü boş olamaz.")
        return normalized


class KpssProfile(BaseModel):
    """KPSS ilanlarının şartlarıyla karşılaştırılan bilgiler.

    Tüm alanlar isteğe bağlıdır; boş bırakılan alanla ilgili şart "bilgi eksik" olarak
    gösterilir. Eğitim düzeyi, bölüm, sürücü belgesi ve YDS boşsa Ana CV'den okunur
    (Ana CV değiştirilmez).
    """

    scores: List[KpssScore] = Field(default_factory=list, max_length=20)
    gender: KpssGender = ""
    birth_date: str = Field(default="", description="YYYY-AA-GG")
    education_level: EducationLevel = ""
    graduation_field: str = Field(default="", max_length=160)
    military_status: MilitaryStatus = ""
    #: Sürücü belgesi sınıfları ("B", "C"…); "YOK" = sürücü belgem yok.
    driving_licenses: List[str] = Field(default_factory=list, max_length=12)
    height_cm: Optional[int] = Field(default=None, ge=100, le=250)
    residence_city: str = Field(default="", max_length=60)
    yds_score: Optional[float] = Field(default=None, ge=0, le=100)
    updated_at: str = ""

    @field_validator("birth_date")
    @classmethod
    def _birth_date(cls, value: str) -> str:
        text = (value or "").strip()
        if not text:
            return ""
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            raise ValueError("Doğum tarihi YYYY-AA-GG biçiminde olmalı.")
        return text

    @field_validator("driving_licenses")
    @classmethod
    def _licenses(cls, value: List[str]) -> List[str]:
        cleaned: List[str] = []
        for item in value:
            code = " ".join(str(item or "").split()).upper().replace("İ", "I")
            if code and code not in cleaned:
                cleaned.append(code[:4])
        return ["YOK"] if "YOK" in cleaned else cleaned


class KpssCvFacts(BaseModel):
    """Ana CV'den okunan, KPSS şartlarında kullanılan bilgiler (salt okunur)."""

    education_level: EducationLevel = ""
    fields: List[str] = Field(default_factory=list)
    driving_licenses: List[str] = Field(default_factory=list)
    yds_score: Optional[float] = None
    notes: List[str] = Field(default_factory=list)


class KpssProfileView(BaseModel):
    profile: KpssProfile
    cv: KpssCvFacts
    #: Değerlendirmede kullanılan eğitim düzeyi (profil, yoksa Ana CV).
    effective_education_level: EducationLevel = ""
    #: Boş bırakılan ve bazı ilanlarda gereken bilgiler.
    missing: List[str] = Field(default_factory=list)


class KpssScoreRule(BaseModel):
    """İlanın istediği puan türü ve (varsa) asgari puan. Boş puan türü: herhangi bir KPSS puanı."""

    puan_turu: str = ""
    min_puan: Optional[float] = None


class KpssRequirements(BaseModel):
    """İlan metninden çıkarılan başvuru şartları."""

    requires_kpss: bool = False
    exam: Literal["", "kpss", "ekpss"] = ""
    merkezi_atama: bool = False
    score_rules: List[KpssScoreRule] = Field(default_factory=list)
    exam_years: List[int] = Field(default_factory=list)
    gender: KpssGender = ""
    #: Kadrolar kadın ve erkek adaylar için ayrı ayrı belirlenmiş.
    gender_mixed: bool = False
    min_age: Optional[int] = None
    max_age: Optional[int] = None
    #: "35 yaşından gün almamış": doğum gününün kendisi de kabul edilir.
    max_age_inclusive: bool = False
    education_levels: List[EducationLevel] = Field(default_factory=list)
    #: Eğitim düzeyi ilanda yazmıyor, puan türünden çıkarıldı (P3 → lisans…).
    education_inferred: bool = False
    #: "Üst öğrenim mezunu olmamak": yalnızca belirtilen düzey kabul edilir.
    higher_education_excluded: bool = False
    fields: List[str] = Field(default_factory=list)
    #: "" | "iliski_yok" (askerlikle ilişiği olmamak) | "yapmis" (askerliğini yapmış olmak)
    military: str = ""
    military_exempt_ok: bool = True
    driving_licenses: List[str] = Field(default_factory=list)
    #: Cinsiyete göre asgari boy (cm); "" anahtarı herkes için.
    min_height_cm: Dict[str, int] = Field(default_factory=dict)
    residence_cities: List[str] = Field(default_factory=list)
    yds_min: Optional[float] = None
    #: Şart anahtarı → ilandaki ifade (gerekçe olarak gösterilir).
    evidence: Dict[str, str] = Field(default_factory=dict)


class KpssCheck(BaseModel):
    key: str
    label: str
    requirement: str = ""
    status: KpssCheckStatus
    message: str
    evidence: str = ""


class KpssEvaluation(BaseModel):
    verdict: KpssVerdict
    score: int = Field(ge=0, le=100)
    summary: str
    checks: List[KpssCheck] = Field(default_factory=list)
    #: Karşılanmayan şartların açıklamaları ("şu kısmı karşılamıyorsunuz").
    unmet: List[str] = Field(default_factory=list)
    used_puan_turu: str = ""
    used_puan: Optional[float] = None
    requirements: KpssRequirements = Field(default_factory=KpssRequirements)


class KpssJobView(BaseModel):
    job: JobPostingView
    evaluation: KpssEvaluation


class KpssJobsResponse(BaseModel):
    jobs: List[KpssJobView] = Field(default_factory=list)
    counts: Dict[str, int] = Field(default_factory=dict)
    has_scores: bool = False
    missing: List[str] = Field(default_factory=list)
    last_collect_at: str = ""


class KpssCheckRequest(BaseModel):
    """Yapıştırılan ilan / kadro metni (ör. ÖSYM tercih kılavuzu nitelikleri)."""

    text: str = Field(min_length=10, max_length=20000)
    title: str = Field(default="", max_length=300)
    deadline: str = Field(default="", description="Son başvuru tarihi (YYYY-AA-GG); yaş hesabı için")


class KpssCollectResponse(BaseModel):
    fetched: int = 0
    kpss_found: int = 0
    inserted: int = 0
    already_known: int = 0
    #: Bu çekimde ayrıntısı (ilan metni, kadrolar) okunan ilan sayısı.
    detailed: int = 0
    errors: List[str] = Field(default_factory=list)
    notes: List[str] = Field(default_factory=list)
    live: bool = True
    collected_at: str = ""
