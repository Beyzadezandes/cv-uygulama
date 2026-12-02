import { useCallback, useEffect, useMemo, useState } from 'react'
import JobFeed from './components/JobFeed'
import ReferenceCv from './components/ReferenceCv'
import Studio from './components/Studio'
import Approval from './components/Approval'
import ProxySettings from './components/ProxySettings'
import Automation from './components/Automation'
import { Alert, Badge, Spinner } from './components/ui'
import { api, API_BASE, PANEL_BUILD } from './services/api'
import {
  MOCK_APPLICATION,
  MOCK_APPLICATIONS,
  MOCK_BASE_CV,
  MOCK_JOBS_LIST,
  MOCK_LOGS,
  MOCK_PROXY,
  MOCK_SOURCES,
} from './services/mock'
import type {
  ApplicationView,
  BaseCV,
  DispatchLogView,
  HealthStatus,
  JobPostingView,
  ProxyOverview,
  SourceInfo,
  TailoredApplication,
} from './types'

type SectionKey = 'jobs' | 'basecv' | 'studio' | 'approval' | 'proxy' | 'automation'

const NAV: { key: SectionKey; label: string; hint: string }[] = [
  { key: 'jobs', label: 'İlan Akışı ve Analiz', hint: 'Kaynak filtreleri, uyum skoru, içerik üretimi' },
  { key: 'basecv', label: 'Referans Ana CV', hint: 'Değişmez referans özgeçmiş' },
  { key: 'studio', label: 'Dinamik CV & Kapak Yazısı Stüdyosu', hint: 'Editörler ve doğrulama notları' },
  { key: 'approval', label: 'Onay ve Aktarım (E-Posta / ATS)', hint: 'İnsan onayı ve gönderim logları' },
  { key: 'proxy', label: 'Proxy & Scraper Ayarları', hint: 'Havuz, hız, loglar' },
  { key: 'automation', label: 'Otomatik Toplama & AI Seçim', hint: 'Zamanlayıcı, eşikler, seçim geçmişi' },
]

export default function App() {
  const [section, setSection] = useState<SectionKey>('jobs')
  /** Panelin açıldığı origin (API teşhisi ve "yeni sekmede aç" bağlantısı için). */
  const panelOrigin =
    typeof window !== 'undefined' ? window.location.origin : ''
  const [theme, setTheme] = useState<'light' | 'dark'>(
    () => (localStorage.getItem('jobmatch-theme') as 'light' | 'dark') ?? 'light',
  )
  const [offline, setOffline] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [baseCv, setBaseCv] = useState<BaseCV>(MOCK_BASE_CV)
  const [jobs, setJobs] = useState<JobPostingView[]>(MOCK_JOBS_LIST)
  const [sources, setSources] = useState<SourceInfo[]>(MOCK_SOURCES)
  const [health, setHealth] = useState<HealthStatus | null>(null)
  const [proxy, setProxy] = useState<ProxyOverview>(MOCK_PROXY)
  const [logs, setLogs] = useState<DispatchLogView[]>(MOCK_LOGS)
  const [buildId, setBuildId] = useState('')
  const [backendCommit, setBackendCommit] = useState<string | null>(null)
  const [versionMismatch, setVersionMismatch] = useState(false)
  const [uiStale, setUiStale] = useState(false)
  const [diagnostics, setDiagnostics] = useState<string | null>(null)

  const [selectedJobId, setSelectedJobId] = useState<string | null>(MOCK_JOBS_LIST[0]?.id ?? null)
  const [application, setApplication] = useState<TailoredApplication | null>(MOCK_APPLICATION)
  const [applications, setApplications] = useState<ApplicationView[]>(MOCK_APPLICATIONS)

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme)
    localStorage.setItem('jobmatch-theme', theme)
  }, [theme])

  const loadAll = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [cv, jobList, sourceList, healthStatus, proxyOverview, logList, appList] = await Promise.all([
        api.getBaseCV(),
        api.listJobs({ limit: 100 }),
        api.sources(),
        api.health(),
        api.proxyOverview(),
        api.logs({ limit: 50 }),
        api.listApplications(),
      ])
      setBaseCv(cv)
      setJobs(jobList)
      setSources(sourceList.sources)
      setHealth(healthStatus)
      setProxy(proxyOverview)
      setLogs(logList)
      setApplications(appList)
      setSelectedJobId((prev) => prev ?? jobList[0]?.id ?? null)
      setOffline(false)
    } catch (err) {
      setOffline(true)
      setError(err instanceof Error ? err.message : 'Backend’e ulaşılamadı.')
    } finally {
      setLoading(false)
    }

    // Sürüm/teşhis bilgisi hata durumunda da alınmaya çalışılır.
    try {
      const diag = await api.diagnostics()
      setBuildId(diag.build_id.slice(0, 19))
      setBackendCommit(diag.commit ?? null)
      setVersionMismatch(Boolean(diag.version_mismatch))
      setUiStale(Boolean(diag.ui?.stale))
    } catch {
      /* teşhis uçsu da erişilemez olabilir */
    }
  }, [])

  useEffect(() => {
    void loadAll()
  }, [loadAll])

  /** Bağlantı sorununda kullanıcının paylaşabileceği teşhis çıktısı. */
  const loadDiagnostics = useCallback(async () => {
    try {
      const diag = await api.diagnostics()
      setDiagnostics(JSON.stringify(diag, null, 2))
    } catch (err) {
      setDiagnostics(
        `Teşhis ucu da erişilemedi: ${err instanceof Error ? err.message : String(err)}`,
      )
    }
  }, [])

  const reloadJobs = useCallback(async () => {
    try {
      const jobList = await api.listJobs({ limit: 100 })
      setJobs(jobList)
      setOffline(false)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'İlanlar yüklenemedi.')
    }
  }, [])

  const reloadApplications = useCallback(async () => {
    try {
      setApplications(await api.listApplications())
    } catch {
      /* mock veriyle devam et */
    }
  }, [])

  const reloadLogs = useCallback(async () => {
    try {
      setLogs(await api.logs({ limit: 50 }))
    } catch {
      /* yok sayılır */
    }
  }, [])

  const selectedJob = useMemo(
    () => jobs.find((job) => job.id === selectedJobId) ?? null,
    [jobs, selectedJobId],
  )

  const selectJob = useCallback(
    (jobId: string) => {
      setSelectedJobId(jobId)
      const existing = applications.find((app) => app.job_id === jobId)
      setApplication(existing ? (existing as unknown as TailoredApplication) : null)
      setSection('studio')
    },
    [applications],
  )

  const handleTailored = useCallback((app: TailoredApplication | null) => {
    setApplication(app)
    void reloadApplications()
    void reloadJobs()
  }, [reloadApplications, reloadJobs])

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">JM</div>
          <div>
            <div className="brand-title">JobMatch &amp; ATS</div>
            <div className="brand-sub">Otomasyon Kontrol Paneli</div>
          </div>
        </div>

        <nav className="nav">
          {NAV.map((item, index) => (
            <button
              key={item.key}
              className={`nav-item ${section === item.key ? 'active' : ''}`}
              onClick={() => setSection(item.key)}
              type="button"
            >
              <span className="nav-index">{index + 1}</span>
              <span>
                <span className="nav-label">{item.label}</span>
              </span>
            </button>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div className="row-tight">
            <Badge tone={health?.crowdai.configured ? 'success' : 'warning'}>
              CrowdAI {health?.crowdai.configured ? 'bağlı' : 'yerel mod'}
            </Badge>
            <Badge tone={health?.live_scraping ? 'success' : 'default'}>
              Canlı çekim {health?.live_scraping ? 'açık' : 'kapalı'}
            </Badge>
          </div>
          <div className="row-tight">
            <Badge tone={offline ? 'danger' : 'success'}>
              API {offline ? 'bağlantısız' : 'bağlı'}
            </Badge>
            {offline && <Badge tone="danger">MOCK VERİ</Badge>}
            {buildId && <Badge>sürüm {buildId}</Badge>}
            {PANEL_BUILD !== 'unknown' && <Badge>panel {PANEL_BUILD}</Badge>}
          </div>
          <div className="row-tight">
            <a className="btn btn-sm btn-ghost" href="/docs" target="_blank" rel="noreferrer">
              Swagger
            </a>
            <button
              className="btn btn-sm btn-ghost"
              type="button"
              onClick={() => setTheme(theme === 'light' ? 'dark' : 'light')}
            >
              {theme === 'light' ? 'Koyu tema' : 'Açık tema'}
            </button>
          </div>
        </div>
      </aside>

      <main className="main">
        {loading && (
          <div className="row" style={{ marginBottom: 14 }}>
            <Spinner />
            <span className="muted small">Panel yükleniyor…</span>
          </div>
        )}

        {offline && (
          <div style={{ marginBottom: 14 }}>
            <Alert kind="error">
              <strong>BACKEND’E ULAŞILAMIYOR — Aşağıdaki veriler GERÇEK DEĞİL (mock).</strong>{' '}
              Backend’den hiçbir kayıt yüklenemediği için ekrandaki tüm alanlar örnek veridir;
              kaydedilen hiçbir değişiklik veritabanına gitmemiştir.
              <div className="mono small" style={{ marginTop: 8, wordBreak: 'break-all' }}>
                {error}
              </div>
              <div className="small" style={{ marginTop: 8 }}>
                Panel adresi: <span className="mono">{panelOrigin}</span> · API tabanı:{' '}
                <span className="mono">{API_BASE || '(aynı origin)'}</span> · Panel sürümü:{' '}
                <span className="mono">{PANEL_BUILD}</span>
                {backendCommit ? (
                  <>
                    {' '}
                    · Backend sürümü: <span className="mono">{backendCommit}</span>
                  </>
                ) : null}
              </div>
              <div className="small" style={{ marginTop: 8 }}>
                Backend 404 dönüyorsa panel derlemesi bayattır. Depo kökünde{' '}
                <span className="mono">cd ui &amp;&amp; npm ci &amp;&amp; npm run build</span>{' '}
                çalıştırıp sunucuyu yeniden başlatın.
              </div>
              <div className="row-tight" style={{ marginTop: 10 }}>
                <button className="btn btn-sm" type="button" onClick={() => void loadAll()}>
                  Yeniden Dene
                </button>
                <button className="btn btn-sm btn-ghost" type="button" onClick={() => void loadDiagnostics()}>
                  Teşhis Bilgisi
                </button>
                <a className="btn btn-sm btn-ghost" href={panelOrigin} target="_blank" rel="noreferrer">
                  Paneli Yeni Sekmede Aç
                </a>
              </div>
              {diagnostics && (
                <pre className="mono small" style={{ marginTop: 8, maxHeight: 220, overflow: 'auto' }}>
                  {diagnostics}
                </pre>
              )}
            </Alert>
          </div>
        )}

        {versionMismatch && !offline && (
          <div style={{ marginBottom: 14 }}>
            <Alert kind="warning">
              <strong>Sürüm uyuşmazlığı:</strong> Panel <span className="mono">{PANEL_BUILD}</span>{' '}
              sürümünden derlendi, backend{' '}
              <span className="mono">{backendCommit ?? 'bilinmiyor'}</span> sürümünde çalışıyor.
              Eksik uç oluşabilir; <span className="mono">cd ui &amp;&amp; npm ci &amp;&amp; npm run build</span>{' '}
              sonrası sunucuyu yeniden başlatın.
            </Alert>
          </div>
        )}

        {uiStale && !offline && (
          <div style={{ marginBottom: 14 }}>
            <Alert kind="warning">
              <strong>Panel derlemesi bayat:</strong> <span className="mono">ui/dist</span> kaynak
              kodundan eski. Yeni uçlar eksik kalabilir; sunucu yeniden başlatıldığında arayüz
              otomatik derlenir.
            </Alert>
          </div>
        )}

        {section === 'jobs' && (
          <JobFeed
            jobs={jobs}
            sources={sources}
            baseCv={baseCv}
            offline={offline}
            selectedJobId={selectedJobId}
            onSelect={selectJob}
            onJobsChanged={reloadJobs}
          />
        )}

        {section === 'basecv' && (
          <ReferenceCv
            baseCv={baseCv}
            offline={offline}
            onChange={setBaseCv}
            onSaved={reloadJobs}
          />
        )}

        {section === 'studio' && (
          <Studio
            baseCv={baseCv}
            job={selectedJob}
            application={application}
            onApplicationChange={handleTailored}
            onGoToApproval={() => setSection('approval')}
          />
        )}

        {section === 'approval' && (
          <Approval
            application={application}
            applications={applications}
            logs={logs}
            offline={offline}
            onApplicationChange={handleTailored}
            onLogsChanged={reloadLogs}
          />
        )}

        {section === 'proxy' && (
          <ProxySettings proxy={proxy} sources={sources} onRefresh={loadAll} />
        )}

        {section === 'automation' && (
          <Automation
            sources={sources}
            liveScrapingEnabled={health?.live_scraping ?? false}
            onJobsChanged={reloadJobs}
          />
        )}
      </main>
    </div>
  )
}
