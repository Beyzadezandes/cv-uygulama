/**
 * Backend sözleşmesiyle birebir eşleşen TypeScript tipleri.
 * Kaynak: `jobmatch/core/models.py` (Pydantic) / `openapi.json`.
 */

export type JobStatus =
  | 'new'
  | 'analyzed'
  | 'tailored'
  | 'approved'
  | 'submitted'
  | 'skipped'
  | 'error'

export type RecommendedAction = 'strong_apply' | 'tailor_and_review' | 'skip'

export type ApprovalStatus = 'pending' | 'approved' | 'rejected'

export type DispatchChannel = 'email' | 'ats_api' | 'manual_portal'

export type DeliveryStatus = 'queued' | 'sent' | 'failed'

export type ProviderChoice = 'auto' | 'crowdai' | 'local'

export interface ContactInfo {
  email: string
  phone: string
  location: string
  linkedin: string
  github: string
  website: string
}

export interface EducationItem {
  institution: string
  degree: string
  field: string
  start_date: string
  end_date: string
  description: string
}

export interface ExperienceItem {
  id: string
  company: string
  title: string
  start_date: string
  end_date: string
  location: string
  bullets: string[]
}

export interface ProjectItem {
  id: string
  name: string
  role: string
  period: string
  link: string
  bullets: string[]
}

export interface CertificationItem {
  name: string
  issuer: string
  date: string
}

export interface LanguageItem {
  name: string
  level: string
}

/** Gönüllülük, etkinlik, yarışma, program katılımı vb. */
export interface ActivityItem {
  name: string
  organization: string
  date: string
  description: string
}

export interface BaseCV {
  id: string
  full_name: string
  contact_info: ContactInfo
  summary: string
  education: EducationItem[]
  experience: ExperienceItem[]
  projects: ProjectItem[]
  skills: string[]
  certifications: CertificationItem[]
  languages: LanguageItem[]
  activities: ActivityItem[]
  raw_text: string
  is_reference: boolean
  is_demo: boolean
  updated_at: string
}

export interface ApplyLink {
  apply_url: string
  canonical_url: string
  source: string
  external_id: string
  is_direct: boolean
  search_fallback_url: string
  tracking: Record<string, string>
  instructions: string
}

export interface AnalysisSummary {
  id: string
  match_score: number
  matched_skills: string[]
  gap_skills: string[]
  fit_summary: string
  recommended_action: RecommendedAction
  provider: string
  created_at: string
}

export interface SkillEvidence {
  skill: string
  source: 'base_cv' | 'job'
  excerpt: string
}

export interface JobAnalysis {
  id: string
  job_id: string
  match_score: number
  matched_skills: string[]
  gap_skills: string[]
  fit_summary: string
  recommended_action: RecommendedAction
  created_at: string
  provider: string
  model: string
  evidence: SkillEvidence[]
  unverified_claims: string[]
  integrity_notes: string[]
}

export interface JobPosting {
  id: string
  source: string
  external_id: string
  title: string
  company: string
  location: string
  employment_type: string
  description: string
  apply_url: string
  content_hash: string
  status: JobStatus
  query: string
  is_demo: boolean
  /** Son başvuru tarihi (YYYY-AA-GG) ya da boş. */
  expires_at: string
  /** 'Türkçeye çevir' ile saklanan çeviri (boşsa çevrilmedi). */
  title_tr: string
  description_tr: string
  created_at: string
}

export interface JobPostingView extends JobPosting {
  analysis: AnalysisSummary | null
  application_id: string | null
  approval_status: ApprovalStatus | null
  apply: ApplyLink | null
  selection: SelectionSummary | null
  /** Kullanıcının kendi kararı: '' (incelenmedi) | 'picked' (seçtim) | 'passed' (geçtim). */
  pick: PickDecision
  picked_at: string
  /** 'active' | 'expired' (son başvuru geçti) | 'stale' (süresi geçmiş olabilir). */
  expiry: 'active' | 'expired' | 'stale'
  expiry_note: string
}

export type PickDecision = '' | 'picked' | 'passed'

export interface JobDetail {
  job: JobPostingView
  analysis: JobAnalysis | null
  application: TailoredApplication | null
}

export interface TailoredExperience {
  source_id: string
  company: string
  title: string
  start_date: string
  end_date: string
  location: string
  bullets: string[]
}

export interface TailoredProject {
  source_id: string
  name: string
  role: string
  period: string
  link: string
  bullets: string[]
}

export interface TailoredCVStructured {
  headline: string
  summary: string
  experience: TailoredExperience[]
  projects: TailoredProject[]
  education: EducationItem[]
  skills: string[]
  certifications: CertificationItem[]
  languages: LanguageItem[]
  activities?: ActivityItem[]
}

export interface GroundingNote {
  claim: string
  source_section:
    | 'summary'
    | 'experience'
    | 'projects'
    | 'skills'
    | 'education'
    | 'certifications'
    | 'languages'
    | 'activities'
    | 'cover_letter'
  source_ref: string
  source_excerpt: string
  method: 'verbatim' | 'reordered' | 'rephrased' | 'derived_from_base_cv'
}

export interface IntegrityReport {
  verified: boolean
  dropped_claims: string[]
  replaced_with_base: string[]
  notes: string[]
  checked_at: string
}

export interface TailoredApplication {
  id: string
  job_id: string
  tailored_cv_text: string
  tailored_cv_structured: TailoredCVStructured
  cover_letter: string
  grounding_audit: GroundingNote[]
  approval_status: ApprovalStatus
  approved_at: string | null
  content_fingerprint: string | null
  provider: string
  model: string
  integrity: IntegrityReport
  created_at: string
  updated_at: string
}

export interface ApplicationView extends TailoredApplication {
  job_title: string
  job_company: string
  job_source: string
  apply_url: string
  match_score: number | null
}

export type CvLanguage = 'tr' | 'en'
export type GeneratedCvStatus = 'generated' | 'updated' | 'failed'

/** İlana özel CV'nin PDF kaydı (Üretilen CV'lerim). */
export interface GeneratedCV {
  id: string
  user_id: string
  job_id: string
  application_id: string
  company: string
  job_title: string
  language: CvLanguage
  status: GeneratedCvStatus
  pdf_path: string
  error: string
  created_at: string
  updated_at: string
  file_name: string
  file_size: number
  file_available: boolean
  profile_changed: boolean
  content_changed: boolean
  job_exists: boolean
}

export interface DispatchLog {
  id: string
  application_id: string
  channel: DispatchChannel
  recipient_or_endpoint: string
  delivery_status: DeliveryStatus
  response_payload: Record<string, unknown>
  message_id: string
  dispatched_at: string
}

export interface DispatchLogView extends DispatchLog {
  job_title: string
  job_company: string
  application_approval_status: ApprovalStatus | null
}

export interface ScrapeRun {
  id: string
  started_at: string
  finished_at: string
  mode: 'live' | 'seed' | 'mixed'
  sources: string[]
  query: string
  location: string
  requested: number
  fetched: number
  inserted: number
  duplicates: number
  errors: string[]
  status: 'ok' | 'partial' | 'failed'
  updated?: number
  notes?: string[]
}

export interface ScrapeResponse {
  run: ScrapeRun
  jobs: JobPostingView[]
  analyses: JobAnalysis[]
}

export interface AnalyzeResponse {
  analyses: JobAnalysis[]
  skipped: string[]
}

export interface ApproveDispatchResponse {
  application: TailoredApplication
  dispatch_log: DispatchLog | null
  message: string
}

export interface ProxyState {
  url: string
  masked_url: string
  enabled: boolean
  healthy: boolean
  success_count: number
  failure_count: number
  consecutive_failures: number
  avg_latency_ms: number | null
  cooldown_until: number
  last_checked_at: string | null
  last_error: string
  label: string
  origin: string
  added_at: string
  is_direct: boolean
  success_rate: number
  in_cooldown: boolean
}

export interface ProxyStats {
  total: number
  enabled: number
  healthy: number
  in_cooldown: number
  success_count: number
  failure_count: number
  requests: number
  success_rate: number
  avg_latency_ms: number | null
  rotations: number
  blocks: number
}

export interface ScraperSettings {
  live_enabled: boolean
  sources: string[]
  enable_linkedin: boolean
  min_delay_seconds: number
  max_delay_seconds: number
  max_retries: number
  timeout_seconds: number
  backoff_base_seconds: number
  detail_fetch_limit: number
  proxy_urls: string[]
  rotation_strategy: string
  allow_direct: boolean
  persist_stats: boolean
}

export interface ProxyOverview {
  proxies: ProxyState[]
  settings: ScraperSettings
  live_allowed_sources: string[]
  stats: ProxyStats
  rotation_strategy: string
  allow_direct: boolean
  health_url: string
}

export interface SourceInfo {
  key: string
  display_name: string
  search_url: string
  enabled_by_default: boolean
  live_allowed: boolean
  kind?: 'api' | 'html'
  requires_key?: boolean
  configured?: boolean
  attribution?: string
  job_count?: number
  last_seen_at?: string
  last_fetch_at?: string
  min_interval_seconds?: number
}

export interface HealthStatus {
  status: string
  crowdai: {
    configured: boolean
    base_url: string
    model: string
    fallback: string
  }
  database: string
  live_scraping: boolean
  email_mode: string
}

export interface ScraperLogEntry {
  timestamp: string
  source: string
  level: 'info' | 'warning' | 'error'
  message: string
  url: string
  proxy: string
  status_code: number | null
  attempt: number
  duration_ms: number | null
}

export interface DispatchPackage {
  apply_url: string
  source: string
  instructions: string
  sections: { label: string; key: string; content: string }[]
  files: { name: string; content: string; mime: string }[]
}

// --- Otomasyon: CV'ye uygunluğa göre ilan seçimi -------------------------- //

export type SelectionVerdict = 'selected' | 'review' | 'rejected'

export type RunTrigger = 'manual' | 'auto' | 'selection'

export interface JobSelection {
  id: string
  job_id: string
  verdict: SelectionVerdict
  match_score: number
  rank: number
  reasons: string[]
  matched_skills: string[]
  gap_skills: string[]
  provider: string
  model: string
  created_at: string
  job_title: string
  job_company: string
  job_source: string
  apply_url: string
}

export interface SelectionSummary {
  verdict: SelectionVerdict
  match_score: number
  rank: number
  reasons: string[]
  provider: string
  created_at: string
}

export interface SelectionRequest {
  job_ids?: string[]
  all?: boolean
  limit?: number
  provider?: ProviderChoice
  min_score?: number
  review_score?: number
  apply?: boolean
  only_unspecified?: boolean
}

export interface SelectionResponse {
  selections: JobSelection[]
  selected_count: number
  review_count: number
  rejected_count: number
  provider: string
  model: string
}

export interface ScrapeRunView extends ScrapeRun {
  trigger: RunTrigger
  analyzed: number
  selected: number
}

export interface AutoCollectConfig {
  enabled: boolean
  interval_minutes: number
  sources: string[]
  query: string
  limit: number
  live: boolean
  analyze: boolean
  select: boolean
  provider: ProviderChoice
  min_score: number
  review_score: number
}

export interface AutoCollectStatus {
  config: AutoCollectConfig
  running: boolean
  last_run: ScrapeRunView | null
  next_run_at: string
  runs: ScrapeRunView[]
}

// --- Günlük ilan özeti e-postası (kendi adresinize) ------------------------ //

export interface EmailDigestConfig {
  enabled: boolean
  recipient: string
  send_times: string[]
  timezone: string
  include_review: boolean
  max_jobs: number
  only_new: boolean
  send_when_empty: boolean
}

export interface EmailDigestItem {
  job_id: string
  title: string
  company: string
  location: string
  source: string
  verdict: SelectionVerdict
  match_score: number
  matched_skills: string[]
  gap_skills: string[]
  apply_url: string
  apply_note: string
}

export interface EmailDigestPreview {
  subject: string
  text: string
  html: string
  items: EmailDigestItem[]
  generated_at: string
}

export interface EmailDigestSendResult {
  status: 'sent' | 'queued' | 'skipped' | 'failed'
  count: number
  recipient: string
  subject: string
  message: string
  outbox_path: string
}

export interface EmailDigestStatus {
  config: EmailDigestConfig
  running: boolean
  email_mode: string
  smtp_configured: boolean
  sender: string
  timezone_label: string
  now_local: string
  next_send_at: string
  last_sent_at: string
  last_result: string
  last_count: number
  pending_count: number
}

// --- Yönetim paneli ----------------------------------------------------- //
export interface AdminCheck {
  key: string
  label: string
  level: 'ok' | 'info' | 'warning'
  detail: string
}

export interface AdminFolder {
  key: string
  label: string
  path: string
  files: number
  size_bytes: number
}

export interface AdminBackup {
  name: string
  size_bytes: number
  created_at: string
}

export interface AdminSetting {
  group: string
  key: string
  value: string
  secret: boolean
}

export interface AdminOverview {
  version: string
  app_env: string
  python_version: string
  platform: string
  started_at: string
  uptime_seconds: number
  database_path: string
  database_size_bytes: number
  wal_size_bytes: number
  table_counts: Record<string, number>
  demo_jobs: number
  folders: AdminFolder[]
  backups: AdminBackup[]
  checks: AdminCheck[]
  settings: AdminSetting[]
  allowed_hosts: string[]
  allowed_origins: string[]
}

export interface AdminMaintenanceResult {
  ok: boolean
  message: string
  size_before_bytes: number
  size_after_bytes: number
  backup: AdminBackup | null
}

// --- Kullanıcı hesapları ------------------------------------------------ //
export type UserRole = 'admin' | 'user'

export interface User {
  id: string
  email: string
  display_name: string
  role: UserRole
  /** Uygulama sahibi: yönetici başvurularını yalnızca o onaylar. */
  is_owner: boolean
  /** Yönetici başvurusu: '' | 'pending' (onay bekliyor) | 'rejected' (reddedildi). */
  admin_request: '' | 'pending' | 'rejected'
  admin_request_at: string
  admin_request_note: string
  is_active: boolean
  /** Google / LinkedIn ile açılan hesabın henüz parolası yoksa false. */
  has_password: boolean
  created_at: string
  last_login_at: string
  /** Yönetim alanına parolayla yeniden girildi mi (yönetici modu) ve ne zamana kadar. */
  admin_mode: boolean
  admin_until: string
}

export interface AdminUserView extends User {
  active_sessions: number
  has_base_cv: boolean
  applications: number
}

export interface AuthStatus {
  registration_open: boolean
  has_admin: boolean
  /** Henüz uygulama sahibi yok: ilk yönetici kurulum koduyla belirlenir. */
  setup_required: boolean
  /** Yapılandırılmış dış giriş sağlayıcıları (Google, LinkedIn). */
  oauth_providers: { id: string; name: string }[]
}

export interface AdminApplyResult {
  status: 'approved' | 'pending'
  message: string
  user: User
}

export interface AccountOverview {
  user: User
  active_sessions: number
  has_base_cv: boolean
  applications: number
  generated_cvs: number
  /** Bu hesaba bağlı dış giriş sağlayıcıları. */
  linked_providers: string[]
}

export interface AppNotification {
  id: string
  level: 'info' | 'warning' | 'error'
  category: string
  title: string
  message: string
  count: number
  created_at: string
  last_at: string
  read_at: string
}

export interface NotificationSummary {
  unread: number
  errors: number
  warnings: number
  items: AppNotification[]
}

export interface UserActivityEvent {
  kind: 'application' | 'generated_cv' | 'dispatch'
  at: string
  user_id: string
  user_email: string
  status: string
  job_title: string
  company: string
  detail: string
}

// ------------------------------------------------------------ Gelen kutusu (IMAP)
export interface InboxSettings {
  enabled: boolean
  host: string
  port: number
  use_ssl: boolean
  username: string
  folder: string
  interval_minutes: number
  track_replies: boolean
  import_job_alerts: boolean
}

export interface InboxStatus {
  settings: InboxSettings
  has_password: boolean
  last_check_at: string
  last_result: string
  last_error: string
  next_check_at: string
  replies: number
  job_alerts: number
}

export interface InboxCheckResult {
  ok: boolean
  message: string
  scanned: number
  replies: number
  job_alerts: number
  jobs_added: number
}

export type InboxCategory = 'interview' | 'rejection' | 'received' | 'other' | 'alert'

export interface InboxMessage {
  id: string
  kind: 'reply' | 'job_alert'
  category: InboxCategory
  from_name: string
  from_addr: string
  subject: string
  snippet: string
  received_at: string
  application_id: string
  job_id: string
  job_title: string
  job_company: string
  jobs_added: number
  created_at: string
}

// --------------------------------------------------------------------------- //
// KPSS atama
// --------------------------------------------------------------------------- //
export type KpssGender = '' | 'kadin' | 'erkek'
export type EducationLevel = '' | 'ortaogretim' | 'onlisans' | 'lisans' | 'yuksek_lisans' | 'doktora'
export type MilitaryStatus = '' | 'yapildi' | 'muaf' | 'tecilli' | 'yapilmadi'
export type KpssCheckStatus = 'uygun' | 'uygun_degil' | 'bilgi_eksik' | 'kontrol'
export type KpssVerdict = 'uygun' | 'uygun_degil' | 'kontrol'

export interface KpssScore {
  /** P3, P93, P94, P121, EKPSS… */
  puan_turu: string
  puan: number
  yil: number | null
}

export interface KpssProfile {
  scores: KpssScore[]
  gender: KpssGender
  /** YYYY-AA-GG */
  birth_date: string
  education_level: EducationLevel
  graduation_field: string
  military_status: MilitaryStatus
  /** "B", "C"…; "YOK" = sürücü belgem yok */
  driving_licenses: string[]
  height_cm: number | null
  residence_city: string
  yds_score: number | null
  updated_at: string
}

export interface KpssCvFacts {
  education_level: EducationLevel
  fields: string[]
  driving_licenses: string[]
  yds_score: number | null
  notes: string[]
}

export interface KpssProfileView {
  profile: KpssProfile
  cv: KpssCvFacts
  effective_education_level: EducationLevel
  missing: string[]
}

export interface KpssScoreRule {
  puan_turu: string
  min_puan: number | null
}

export interface KpssRequirements {
  requires_kpss: boolean
  exam: '' | 'kpss' | 'ekpss'
  merkezi_atama: boolean
  score_rules: KpssScoreRule[]
  exam_years: number[]
  gender: KpssGender
  gender_mixed: boolean
  min_age: number | null
  max_age: number | null
  max_age_inclusive: boolean
  education_levels: EducationLevel[]
  education_inferred: boolean
  higher_education_excluded: boolean
  fields: string[]
  military: string
  military_exempt_ok: boolean
  driving_licenses: string[]
  min_height_cm: Record<string, number>
  residence_cities: string[]
  yds_min: number | null
  evidence: Record<string, string>
}

export interface KpssCheck {
  key: string
  label: string
  requirement: string
  status: KpssCheckStatus
  message: string
  evidence: string
}

export interface KpssEvaluation {
  verdict: KpssVerdict
  score: number
  summary: string
  checks: KpssCheck[]
  unmet: string[]
  used_puan_turu: string
  used_puan: number | null
  requirements: KpssRequirements
}

export interface KpssJobView {
  job: JobPostingView
  evaluation: KpssEvaluation
}

export interface KpssJobsResponse {
  jobs: KpssJobView[]
  counts: Record<KpssVerdict, number>
  has_scores: boolean
  missing: string[]
  last_collect_at: string
}

export interface KpssCollectResponse {
  fetched: number
  kpss_found: number
  inserted: number
  already_known: number
  /** Bu çekimde ayrıntısı (ilan metni, kadrolar) okunan ilan sayısı. */
  detailed: number
  errors: string[]
  notes: string[]
  live: boolean
  collected_at: string
}

/** Uygulama içinden bağlanan e-posta gönderici hesabı; parola asla dönmez. */
export interface MailSenderView {
  configured: boolean
  email: string
  from_name: string
  host: string
  port: number
  has_password: boolean
}

export interface MailSenderUpdate {
  email: string
  password: string
  from_name: string
  host: string
  port: number
}

export interface MailSenderStatus {
  own: MailSenderView
  app_sender_available: boolean
  /** own: kendi hesabı · app: uygulama göndericisi · none: gönderilmez (outbox) */
  active: 'own' | 'app' | 'none'
  active_address: string
}

export interface MailSenderCheck {
  ok: boolean
  message: string
}
