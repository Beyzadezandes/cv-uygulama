/**
 * FastAPI servis katmanı.
 *
 * Tüm ağ çağrıları burada toplanır; bileşenler doğrudan `fetch` kullanmaz.
 * Taban adres varsayılan olarak göreli ("") — üretimde FastAPI aynı origin'den
 * hem arayüzü hem API'yi sunar, böylece tarayıcı localhost'a bağlanmaz.
 */
import type {
  InboxCheckResult,
  InboxMessage,
  InboxSettings,
  InboxStatus,
  MailSenderCheck,
  MailSenderStatus,
  MailSenderUpdate,
  MailSenderView,
  AccountOverview,
  NotificationSummary,
  UserActivityEvent,
  AdminMaintenanceResult,
  AdminApplyResult,
  AdminUserView,
  AuthStatus,
  AdminOverview,
  AnalyzeResponse,
  ApplicationView,
  ApproveDispatchResponse,
  AutoCollectConfig,
  AutoCollectStatus,
  BaseCV,
  CvLanguage,
  DispatchLogView,
  GeneratedCV,
  DispatchPackage,
  EmailDigestConfig,
  EmailDigestPreview,
  EmailDigestSendResult,
  EmailDigestStatus,
  HealthStatus,
  JobDetail,
  JobPostingView,
  PickDecision,
  JobSelection,
  KpssCollectResponse,
  KpssEvaluation,
  KpssJobsResponse,
  KpssProfile,
  KpssProfileView,
  KpssVerdict,
  ProxyOverview,
  ScrapeResponse,
  ScrapeRunView,
  SelectionRequest,
  SelectionResponse,
  SourceInfo,
  TailoredApplication,
  User,
} from '../types'

export const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')

/** Oturum gerektiren bir istek 401 döndüğünde yayınlanır. */
export const UNAUTHORIZED_EVENT = 'jobmatch:unauthorized'
/** Yönetici modu kapalıyken (süre doldu) yönetim ucu çağrılınca yayınlanır. */
export const ADMIN_REQUIRED_EVENT = 'jobmatch:admin-required'

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  // FormData (dosya yükleme) için Content-Type'ı tarayıcı sınır (boundary) ile kendisi ayarlar.
  const isForm = typeof FormData !== 'undefined' && init?.body instanceof FormData
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...(isForm ? {} : { 'Content-Type': 'application/json' }),
      ...(init?.headers ?? {}),
    },
  })

  const text = await response.text()
  let payload: unknown = null
  if (text) {
    try {
      payload = JSON.parse(text)
    } catch {
      payload = text
    }
  }

  if (!response.ok) {
    // Oturum düştüyse (süre doldu, çıkış yapıldı, hesap kapatıldı) uygulama giriş ekranına döner.
    if (response.status === 401 && !path.startsWith('/auth/')) {
      window.dispatchEvent(new Event(UNAUTHORIZED_EVENT))
    }
    if (
      response.status === 403 &&
      payload &&
      typeof payload === 'object' &&
      String((payload as { detail?: unknown }).detail ?? '').includes('yönetici girişi')
    ) {
      window.dispatchEvent(new Event(ADMIN_REQUIRED_EVENT))
    }
    const detail =
      payload && typeof payload === 'object' && 'detail' in payload
        ? String((payload as { detail: unknown }).detail)
        : `HTTP ${response.status}`
    throw new ApiError(detail, response.status)
  }

  return payload as T
}

function query(params: Record<string, string | number | boolean | undefined | null>): string {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value === undefined || value === null || value === '') return
    search.append(key, String(value))
  })
  const qs = search.toString()
  return qs ? `?${qs}` : ''
}

export interface JobFilter {
  sources?: string[]
  statuses?: string[]
  min_score?: number
  q?: string
  limit?: number
}

export const api = {
  // --- Sistem -------------------------------------------------------- //
  health: () => request<HealthStatus>('/health'),
  sources: () => request<{ sources: SourceInfo[]; live_enabled: boolean }>('/sources'),

  // --- Referans Ana CV ------------------------------------------------ //
  getBaseCV: () => request<BaseCV>('/base-cv'),
  updateBaseCV: (payload: Partial<BaseCV>) =>
    request<BaseCV>('/base-cv', { method: 'PUT', body: JSON.stringify(payload) }),
  parseBaseCV: (text: string) =>
    request<BaseCV>('/base-cv/parse', { method: 'POST', body: JSON.stringify({ text }) }),
  baseCvText: () => request<{ text: string }>('/base-cv/text'),
  /** PDF / Word dosyasını okutur ve ayrıştırılmış taslağı döndürür (kaydetmez). */
  uploadBaseCV: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<BaseCV>('/base-cv/upload', { method: 'POST', body: form })
  },
  /** Sentetik örnek Ana CV'yi yükler; kullanıcının kendi Ana CV'si varsa sunucu 409 döner. */
  loadDemoBaseCV: () => request<BaseCV>('/base-cv/demo', { method: 'POST' }),

  // --- İlan akışı ----------------------------------------------------- //
  scrape: (payload: {
    sources?: string[]
    query?: string
    location?: string
    limit?: number
    live?: boolean
    analyze_after?: boolean
    provider?: string
    min_score?: number
  }) => request<ScrapeResponse>('/scrape', { method: 'POST', body: JSON.stringify(payload) }),
  listJobs: (filter: JobFilter = {}) => {
    const params = new URLSearchParams()
    filter.sources?.forEach((s) => params.append('source', s))
    filter.statuses?.forEach((s) => params.append('status', s))
    if (filter.min_score !== undefined) params.append('min_score', String(filter.min_score))
    if (filter.q) params.append('q', filter.q)
    params.append('limit', String(filter.limit ?? 100))
    return request<JobPostingView[]>(`/jobs?${params.toString()}`)
  },
  getJob: (jobId: string) => request<JobDetail>(`/jobs/${jobId}`),
  // --- KPSS atama ----------------------------------------------------- //
  kpssProfile: () => request<KpssProfileView>('/kpss/profile'),
  saveKpssProfile: (profile: Omit<KpssProfile, 'updated_at'>) =>
    request<KpssProfileView>('/kpss/profile', { method: 'PUT', body: JSON.stringify(profile) }),
  kpssJobs: (verdict?: KpssVerdict) => request<KpssJobsResponse>(`/kpss/jobs${query({ verdict })}`),
  /** Kariyer Kapısı'ndan KPSS ilanlarını çeker (kaynağın istek aralığına uyulur). */
  collectKpss: () => request<KpssCollectResponse>('/kpss/collect', { method: 'POST' }),
  /** Yapıştırılan ilan / kadro metnini kaydetmeden değerlendirir. */
  checkKpssText: (payload: { text: string; title?: string; deadline?: string }) =>
    request<KpssEvaluation>('/kpss/check', { method: 'POST', body: JSON.stringify(payload) }),

  pickJob: (jobId: string, decision: PickDecision) =>
    request<JobPostingView>(`/jobs/${encodeURIComponent(jobId)}/pick`, {
      method: 'PUT',
      body: JSON.stringify({ decision }),
    }),

  // --- Analiz --------------------------------------------------------- //
  analyze: (payload: { job_ids?: string[]; all_new?: boolean; all?: boolean; limit?: number; provider?: string }) =>
    request<AnalyzeResponse>('/analyze', { method: 'POST', body: JSON.stringify(payload) }),

  // --- Üretilen CV'lerim (PDF) ----------------------------------------- //
  listGeneratedCvs: () => request<GeneratedCV[]>('/generated-cvs'),
  generateCv: (payload: { job_id: string; language?: 'auto' | CvLanguage; retailor?: boolean }) =>
    request<GeneratedCV>('/generated-cvs', { method: 'POST', body: JSON.stringify(payload) }),
  regenerateCv: (id: string, retailor: boolean) =>
    request<GeneratedCV>(`/generated-cvs/${encodeURIComponent(id)}/regenerate`, {
      method: 'POST',
      body: JSON.stringify({ retailor }),
    }),
  deleteGeneratedCv: (id: string) =>
    request<{ ok: boolean; message: string }>(`/generated-cvs/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  /** Önizleme (inline) veya indirme (attachment) adresi; tarayıcı doğrudan açar. */
  generatedCvPdfUrl: (cv: GeneratedCV, download = false) =>
    `${API_BASE}/generated-cvs/${encodeURIComponent(cv.id)}/pdf?download=${download}&v=${encodeURIComponent(cv.updated_at)}`,

  // --- İlana özel içerik ---------------------------------------------- //
  tailor: (payload: { job_id: string; provider?: string; regenerate?: boolean }) =>
    request<TailoredApplication>('/tailor', { method: 'POST', body: JSON.stringify(payload) }),
  listApplications: (approvalStatus?: string) =>
    request<ApplicationView[]>(`/applications${query({ approval_status: approvalStatus })}`),
  updateApplication: (
    applicationId: string,
    payload: { tailored_cv_text?: string; cover_letter?: string },
  ) =>
    request<TailoredApplication>(`/applications/${applicationId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  dispatchPackage: (applicationId: string) =>
    request<DispatchPackage>(`/applications/${applicationId}/dispatch-package`),

  // --- Onay ve aktarım ------------------------------------------------- //
  approveDispatch: (payload: {
    application_id: string
    decision?: 'approve' | 'reject'
    approval_confirmed?: boolean
    content_fingerprint?: string
    dispatch?: boolean
    channel?: 'email' | 'ats_api' | 'manual_portal'
    recipient_or_endpoint?: string
    subject?: string
    body?: string
    attach_cv?: boolean
    note?: string
  }) =>
    request<ApproveDispatchResponse>('/approve-dispatch', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // --- Loglar ---------------------------------------------------------- //
  logs: (params: { application_id?: string; channel?: string; delivery_status?: string; limit?: number } = {}) =>
    request<DispatchLogView[]>(`/logs${query(params)}`),
  scraperLogs: (limit = 100) =>
    request<{ logs: import('../types').ScraperLogEntry[] }>(`/logs/scraper${query({ limit })}`),

  // --- Proxy & scraper -------------------------------------------------- //
  proxyOverview: () => request<ProxyOverview>('/proxy'),
  proxyStats: () => request<ProxyOverview['stats']>('/proxy/stats'),
  addProxy: (payload: { url: string; label?: string; check?: boolean }) =>
    request<ProxyOverview['proxies'][number]>('/proxy', { method: 'POST', body: JSON.stringify(payload) }),
  removeProxy: (url: string) =>
    request<{ ok: boolean; message: string }>(`/proxy/${encodeURIComponent(url)}`, { method: 'DELETE' }),
  validateProxy: (url: string) =>
    request<ProxyOverview['proxies'][number]>(`/proxy/${encodeURIComponent(url)}/validate`, { method: 'POST' }),
  proxyHealthCheck: () => request<ProxyOverview['proxies']>('/proxy/health-check', { method: 'POST' }),
  toggleProxy: (url: string, enabled: boolean) =>
    request<ProxyOverview['proxies'][number]>(
      `/proxy/${encodeURIComponent(url)}/toggle${query({ enabled })}`,
      { method: 'POST' },
    ),
  updateProxySettings: (payload: { rotation_strategy?: string; allow_direct?: boolean }) =>
    request<ProxyOverview>('/proxy/settings', { method: 'PATCH', body: JSON.stringify(payload) }),
  outbox: () => request<{ items: { name: string; path: string; size: number }[]; email_mode: string }>('/outbox'),

  // --- Hesap ----------------------------------------------------------- //
  authStatus: () => request<AuthStatus>('/auth/status'),
  me: () => request<User>('/auth/me'),
  login: (email: string, password: string, admin = false) =>
    request<User>('/auth/login', { method: 'POST', body: JSON.stringify({ email, password, admin }) }),
  adminEnter: (password: string) =>
    request<User>('/auth/admin/enter', { method: 'POST', body: JSON.stringify({ password }) }),
  adminExit: () => request<User>('/auth/admin/exit', { method: 'POST' }),
  notifications: (limit = 30) => request<NotificationSummary>(`/notifications${query({ limit })}`),
  markNotificationsRead: (id?: string) =>
    request<{ ok: boolean; message: string }>(`/notifications/read${query({ notification_id: id })}`, {
      method: 'POST',
    }),
  clearReadNotifications: () =>
    request<{ ok: boolean; message: string }>('/notifications/read', { method: 'DELETE' }),
  adminActivity: (limit = 30) => request<UserActivityEvent[]>(`/admin/activity${query({ limit })}`),
  adminApply: (payload: {
    email: string
    password: string
    create_account: boolean
    display_name: string
    note: string
    setup_code: string
  }) => request<AdminApplyResult>('/auth/admin/apply', { method: 'POST', body: JSON.stringify(payload) }),
  adminRequest: (payload: { password: string; note: string; setup_code: string }) =>
    request<AdminApplyResult>('/auth/admin/request', { method: 'POST', body: JSON.stringify(payload) }),
  adminRequests: () => request<AdminUserView[]>('/admin/admin-requests'),
  decideAdminRequest: (id: string, approve: boolean) =>
    request<AdminUserView>(`/admin/admin-requests/${encodeURIComponent(id)}/${approve ? 'approve' : 'reject'}`, {
      method: 'POST',
    }),
  register: (payload: { email: string; password: string; display_name: string }) =>
    request<User>('/auth/register', { method: 'POST', body: JSON.stringify(payload) }),
  logout: () => request<{ ok: boolean; message: string }>('/auth/logout', { method: 'POST' }),
  account: () => request<AccountOverview>('/auth/account'),
  updateProfile: (display_name: string) =>
    request<User>('/auth/me', { method: 'PATCH', body: JSON.stringify({ display_name }) }),
  changePassword: (current_password: string, new_password: string) =>
    request<{ ok: boolean; message: string }>('/auth/password', {
      method: 'POST',
      body: JSON.stringify({ current_password, new_password }),
    }),
  logoutOthers: () => request<{ ok: boolean; message: string }>('/auth/logout-others', { method: 'POST' }),

  // --- Yönetim paneli -------------------------------------------------- //
  adminUsers: () => request<AdminUserView[]>('/admin/users'),
  adminUpdateUser: (id: string, payload: { role?: 'admin' | 'user'; is_active?: boolean }) =>
    request<AdminUserView>(`/admin/users/${encodeURIComponent(id)}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  adminDeleteUser: (id: string) =>
    request<{ ok: boolean; message: string }>(`/admin/users/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  adminOverview: () => request<AdminOverview>('/admin/overview'),
  adminBackup: () => request<AdminMaintenanceResult>('/admin/backup', { method: 'POST' }),
  adminVacuum: () => request<AdminMaintenanceResult>('/admin/vacuum', { method: 'POST' }),
  /** SMTP sunucusuna bağlanıp oturum açmayı dener; e-posta göndermez. */
  adminSmtpTest: () => request<AdminMaintenanceResult>('/admin/smtp-test', { method: 'POST' }),
  clearDemoJobs: () => request<{ ok: boolean; message: string }>('/jobs/clear-demo', { method: 'POST' }),

  // --- Otomasyon: ilan seçimi ------------------------------------------- //
  selectJobs: (payload: SelectionRequest = {}) =>
    request<SelectionResponse>('/select-jobs', { method: 'POST', body: JSON.stringify(payload) }),
  listSelections: (params: { verdict?: string; limit?: number } = {}) =>
    request<JobSelection[]>(`/selections${query(params)}`),
  getSelection: (jobId: string) => request<JobSelection>(`/selections/${jobId}`),

  // --- Otomasyon: otomatik toplama --------------------------------------- //
  autoCollect: () => request<AutoCollectStatus>('/auto-collect'),
  updateAutoCollect: (payload: AutoCollectConfig) =>
    request<AutoCollectStatus>('/auto-collect', { method: 'PUT', body: JSON.stringify(payload) }),
  translateJob: (jobId: string) =>
    request<{ title: string; description: string; cached: boolean }>(`/jobs/${encodeURIComponent(jobId)}/translate`, {
      method: 'POST',
    }),
  fetchJobsNow: () => request<{ ok: boolean; message: string }>('/jobs/fetch-now', { method: 'POST' }),
  runAutoCollect: () => request<ScrapeRunView>('/auto-collect/run', { method: 'POST' }),
  autoCollectRuns: (limit = 50) => request<ScrapeRunView[]>(`/auto-collect/runs${query({ limit })}`),

  // --- Günlük ilan özeti e-postası --------------------------------------- //
  emailDigest: () => request<EmailDigestStatus>('/email-digest'),
  mailSender: () => request<MailSenderStatus>('/email-sender'),
  saveMailSender: (payload: MailSenderUpdate) =>
    request<MailSenderStatus>('/email-sender', { method: 'PUT', body: JSON.stringify(payload) }),
  forgetMailSender: () => request<MailSenderStatus>('/email-sender', { method: 'DELETE' }),
  testMailSender: () => request<MailSenderCheck>('/email-sender/test', { method: 'POST' }),
  adminMailSender: () => request<MailSenderView>('/admin/email-sender'),
  saveAdminMailSender: (payload: MailSenderUpdate) =>
    request<MailSenderView>('/admin/email-sender', { method: 'PUT', body: JSON.stringify(payload) }),
  forgetAdminMailSender: () => request<MailSenderView>('/admin/email-sender', { method: 'DELETE' }),
  inbox: () => request<InboxStatus>('/inbox'),
  saveInbox: (payload: InboxSettings & { password: string }) =>
    request<InboxStatus>('/inbox', { method: 'PUT', body: JSON.stringify(payload) }),
  forgetInbox: () => request<InboxStatus>('/inbox', { method: 'DELETE' }),
  testInbox: () => request<InboxCheckResult>('/inbox/test', { method: 'POST' }),
  checkInbox: () => request<InboxCheckResult>('/inbox/check', { method: 'POST' }),
  inboxMessages: (limit = 50) => request<InboxMessage[]>(`/inbox/messages?limit=${limit}`),
  updateEmailDigest: (config: EmailDigestConfig) =>
    request<EmailDigestStatus>('/email-digest', { method: 'PUT', body: JSON.stringify(config) }),
  previewEmailDigest: () => request<EmailDigestPreview>('/email-digest/preview', { method: 'POST' }),
  sendEmailDigestNow: () => request<EmailDigestSendResult>('/email-digest/send-now', { method: 'POST' }),
}
