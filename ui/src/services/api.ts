/**
 * FastAPI servis katmanı.
 *
 * Tüm ağ çağrıları burada toplanır; bileşenler doğrudan `fetch` kullanmaz.
 * Taban adres varsayılan olarak göreli ("") — üretimde FastAPI aynı origin'den
 * hem arayüzü hem API'yi sunar, böylece tarayıcı localhost'a bağlanmaz.
 */
import type {
  AnalyzeResponse,
  ApplicationView,
  ApproveDispatchResponse,
  AutoCollectConfig,
  AutoCollectStatus,
  BaseCV,
  Diagnostics,
  DispatchLogView,
  DispatchPackage,
  HealthStatus,
  JobDetail,
  JobPostingView,
  JobSelection,
  ProxyOverview,
  ScrapeResponse,
  ScrapeRunView,
  SelectionRequest,
  SelectionResponse,
  SourceInfo,
  TailoredApplication,
} from '../types'

const ENV = (import.meta as unknown as { env?: Record<string, string | undefined> }).env ?? {}

export const API_BASE = (ENV.VITE_API_BASE_URL ?? '').replace(/\/$/, '')

/** Panelin derlendiği kaynak sürümü (backend ile karşılaştırılır). */
export const PANEL_BUILD = typeof __PANEL_BUILD__ === 'string' ? __PANEL_BUILD__ : 'unknown'

export class ApiError extends Error {
  status: number
  method: string
  path: string
  /** Backend'in önerdiği alternatif uçlar (yalnızca 404'lerde dolar). */
  suggestions: string[]
  constructor(message: string, status: number, method = 'GET', path = '', suggestions: string[] = []) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.method = method
    this.path = path
    this.suggestions = suggestions
  }
}

/**
 * Eski backend sürümlerinde uçlar `/api` önekiyle sunuluyordu. Panel, bir uç
 * 404 verdiğinde aynı isteği önekli hâliyle dener; böylece panel ile backend
 * sürümleri arasındaki fark 404 yerine otomatik çözülür.
 */
const ALT_PREFIX_PATHS = new Set([
  '/base-cv',
  '/base-cv/text',
  '/base-cv/skills',
  '/jobs',
  '/sources',
  '/health',
  '/proxy',
  '/logs',
  '/logs/scraper',
  '/applications',
  '/outbox',
  '/analyses',
  '/selections',
  '/auto-collect',
  '/auto-collect/runs',
  '/diagnostics',
])

/** 404 sonrası çalışan yolun gerçek karşılığı (sonraki çağrılarda doğrudan kullanılır). */
const resolvedPaths = new Map<string, string>()

function errorMessage(
  payload: unknown,
  status: number,
  method: string,
  path: string,
): { message: string; suggestions: string[] } {
  let detail = `HTTP ${status}`
  let suggestions: string[] = []
  if (payload && typeof payload === 'object' && 'detail' in payload) {
    detail = String((payload as { detail: unknown }).detail)
    const raw = (payload as { suggestions?: unknown }).suggestions
    if (Array.isArray(raw)) suggestions = raw.map(String)
  } else if (typeof payload === 'string' && payload.trim()) {
    // Düz metin gövde (ör. "Not Found") — yine de yolu göster.
    detail = payload.trim().slice(0, 200)
  }
  const hint = suggestions.length ? ` · öneri: ${suggestions.slice(0, 3).join(', ')}` : ''
  return {
    message: `${detail} (${status} · ${method} ${path})${hint}`,
    suggestions,
  }
}

async function send<T>(path: string, init?: RequestInit): Promise<T> {
  const method = (init?.method ?? 'GET').toUpperCase()
  const hasBody = init?.body !== undefined && init?.body !== null
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      ...(hasBody ? { 'Content-Type': 'application/json' } : {}),
      'X-Panel-Build': PANEL_BUILD,
      ...(init?.headers ?? {}),
    },
    ...init,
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
    const { message, suggestions } = errorMessage(payload, response.status, method, path)
    throw new ApiError(message, response.status, method, path, suggestions)
  }

  return payload as T
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const effective = resolvedPaths.get(path) ?? path
  try {
    return await send<T>(effective, init)
  } catch (err) {
    if (!(err instanceof ApiError) || err.status !== 404) throw err
    const method = (init?.method ?? 'GET').toUpperCase()
    const [bare, query] = path.split('?')
    const fallbackBare = bare.startsWith('/api/') ? bare.slice(4) : `/api${bare}`
    const fallback = query ? `${fallbackBare}?${query}` : fallbackBare
    const retryable =
      ALT_PREFIX_PATHS.has(bare) || (method === 'POST' && bare === '/base-cv/parse')
    if (!retryable || fallback === effective) throw err
    try {
      const result = await send<T>(fallback, init)
      resolvedPaths.set(path, fallback)
      return result
    } catch (fallbackErr) {
      if (fallbackErr instanceof ApiError && fallbackErr.status === 404) {
        // İlk hata daha anlamlı: gerçekten istenen yol 404 döndü.
        throw err
      }
      throw fallbackErr
    }
  }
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

  // --- Analiz --------------------------------------------------------- //
  analyze: (payload: { job_ids?: string[]; all_new?: boolean; all?: boolean; limit?: number; provider?: string }) =>
    request<AnalyzeResponse>('/analyze', { method: 'POST', body: JSON.stringify(payload) }),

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

  // --- Teşhis ------------------------------------------------------------ //
  diagnostics: () => request<Diagnostics>('/diagnostics'),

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
  runAutoCollect: () => request<ScrapeRunView>('/auto-collect/run', { method: 'POST' }),
  autoCollectRuns: (limit = 50) => request<ScrapeRunView[]>(`/auto-collect/runs${query({ limit })}`),
}
