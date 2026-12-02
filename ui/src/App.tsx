import { useCallback, useEffect, useMemo, useState } from 'react'
import JobFeed from './components/JobFeed'
import ReferenceCv from './components/ReferenceCv'
import Studio from './components/Studio'
import Approval from './components/Approval'
import ProxySettings from './components/ProxySettings'
import Automation from './components/Automation'
import { Alert, Badge, Spinner } from './components/ui'
import { api, API_BASE } from './services/api'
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
    } catch {
      /* teşhis uçsu da erişilemez olabilir */
    }
  }, [])

  useEffect(() => {
    void loadAll()
  }, [loadAll])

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
            {buildId && <Badge>sürüm {buildId}</Badge>}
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
            <Alert kind="warning">
              Backend’e ulaşılamadı ({error}). Mock veriyle çalışılıyor; servis katmanı aynı
              sözleşmeyi kullanır.
              <div className="row-tight" style={{ marginTop: 8 }}>
                <span className="small">
                  Panel adresi: <span className="mono">{panelOrigin}</span> · API tabanı:{' '}
                  <span className="mono">{API_BASE || '(aynı origin)'}</span>
                </span>
                <button className="btn btn-sm" type="button" onClick={() => void loadAll()}>
                  Yeniden Dene
                </button>
                <a className="btn btn-sm btn-ghost" href={panelOrigin} target="_blank" rel="noreferrer">
                  Paneli Yeni Sekmede Aç
                </a>
              </div>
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
          <ReferenceCv baseCv={baseCv} onChange={setBaseCv} onSaved={reloadJobs} />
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
