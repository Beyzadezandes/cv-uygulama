import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import Dashboard from './components/Dashboard'
import JobFeed from './components/JobFeed'
import {
  IconAdmin,
  IconBolt,
  IconBook,
  IconBriefcase,
  IconCheckCircle,
  IconDashboard,
  IconFile,
  IconMenu,
  IconMoon,
  IconSearch,
  IconShield,
  IconSparkles,
  IconLogout,
  IconSun,
  IconUser,
} from './components/icons'
import ReferenceCv from './components/ReferenceCv'
import Studio from './components/Studio'
import GeneratedCvs from './components/GeneratedCvs'
import Approval from './components/Approval'
import ProxySettings from './components/ProxySettings'
import Automation from './components/Automation'
import AdminPanel from './components/AdminPanel'
import Account, { ROLE_LABELS } from './components/Account'
import Login from './components/Login'
import { Alert, Badge, Spinner } from './components/ui'
import { api, ApiError, UNAUTHORIZED_EVENT } from './services/api'
import type {
  ApplicationView,
  BaseCV,
  DispatchLogView,
  HealthStatus,
  JobPostingView,
  ProxyOverview,
  SourceInfo,
  TailoredApplication,
  User,
} from './types'

type SectionKey = 'overview' | 'jobs' | 'basecv' | 'studio' | 'cvs' | 'approval' | 'proxy' | 'automation' | 'admin' | 'account'

type NavItem = { key: SectionKey; label: string; hint: string; icon: ReactNode; adminOnly?: boolean }

const NAV_GROUPS: { title: string; items: NavItem[] }[] = [
  {
    title: 'Genel',
    items: [
      { key: 'overview', label: 'Genel Bakış', hint: 'Özet, grafikler ve etkinlikler', icon: <IconDashboard /> },
      { key: 'jobs', label: 'İlanlar', hint: 'Kaynak filtreleri, uyum skoru, içerik üretimi', icon: <IconBriefcase /> },
    ],
  },
  {
    title: 'Başvuru',
    items: [
      { key: 'basecv', label: 'Referans Ana CV', hint: 'Değişmez referans özgeçmiş', icon: <IconUser /> },
      { key: 'studio', label: 'CV & Kapak Yazısı', hint: 'İlana özel CV ve kapak yazısı stüdyosu', icon: <IconSparkles /> },
      { key: 'cvs', label: 'Üretilen CV’lerim', hint: 'İlana özel CV PDF’leri: önizle, indir, yönet', icon: <IconFile /> },
      { key: 'approval', label: 'Onay ve Başvuru', hint: 'İnsan onayı ve ilan linkinden başvuru', icon: <IconCheckCircle /> },
    ],
  },
  {
    title: 'Ayarlar',
    items: [
      { key: 'automation', label: 'Otomasyon & E-posta', hint: 'Zamanlayıcı, AI seçim, günlük özet', icon: <IconBolt /> },
      { key: 'proxy', label: 'Proxy & Kaynaklar', hint: 'Proxy havuzu, hız, loglar', icon: <IconShield />, adminOnly: true },
      { key: 'account', label: 'Hesabım', hint: 'Profil, parola ve oturumlar', icon: <IconUser /> },
      { key: 'admin', label: 'Yönetim Paneli', hint: 'Yalnızca geliştiriciler: sistem, kullanıcılar, bakım', icon: <IconAdmin />, adminOnly: true },
    ],
  },
]

const THEME_KEY = 'jobmatch-theme-v2'

const POLL_INTERVAL_MS = 30_000

const EMPTY_BASE_CV: BaseCV = {
  id: 'base',
  full_name: '',
  contact_info: { email: '', phone: '', location: '', linkedin: '', github: '', website: '' },
  summary: '',
  education: [],
  experience: [],
  projects: [],
  skills: [],
  certifications: [],
  languages: [],
  activities: [],
  raw_text: '',
  is_reference: true,
  is_demo: false,
  updated_at: '',
}

function Workspace({
  user,
  onUserChange,
  onLogout,
}: {
  user: User
  onUserChange: (user: User) => void
  onLogout: () => void
}) {
  const isAdmin = user.role === 'admin'
  const [section, setSectionState] = useState<SectionKey>('overview')
  const [navOpen, setNavOpen] = useState(false)
  const [search, setSearch] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)
  const [theme, setTheme] = useState<'light' | 'dark'>(
    () => (localStorage.getItem(THEME_KEY) as 'light' | 'dark') ?? 'dark',
  )
  const setSection = useCallback((key: SectionKey) => {
    setSectionState(key)
    setNavOpen(false)
    window.scrollTo({ top: 0 })
  }, [])
  const [offline, setOffline] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [baseCv, setBaseCv] = useState<BaseCV>(EMPTY_BASE_CV)
  const [jobs, setJobs] = useState<JobPostingView[]>([])
  const [sources, setSources] = useState<SourceInfo[]>([])
  const [health, setHealth] = useState<HealthStatus | null>(null)
  const [proxy, setProxy] = useState<ProxyOverview | null>(null)
  const [logs, setLogs] = useState<DispatchLogView[]>([])
  const [lastRefresh, setLastRefresh] = useState<Date | null>(null)

  const [selectedJobId, setSelectedJobId] = useState<string | null>(null)
  const [application, setApplication] = useState<TailoredApplication | null>(null)
  const [applications, setApplications] = useState<ApplicationView[]>([])

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme)
    localStorage.setItem(THEME_KEY, theme)
  }, [theme])

  const loadAll = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [cv, jobList, sourceList, healthStatus, proxyOverview, logList, appList] = await Promise.all([
        // İlk kurulumda Ana CV henüz yoktur (404); bu bir bağlantı hatası değildir.
        api.getBaseCV().catch((err) => {
          if (err instanceof ApiError && err.status === 404) return EMPTY_BASE_CV
          throw err
        }),
        api.listJobs({ limit: 100 }),
        api.sources(),
        api.health(),
        isAdmin ? api.proxyOverview() : Promise.resolve(null),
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
      setLastRefresh(new Date())
      setRefreshKey((k) => k + 1)
    } catch (err) {
      setOffline(true)
      setError(err instanceof Error ? err.message : 'Backend’e ulaşılamadı.')
    } finally {
      setLoading(false)
    }
  }, [isAdmin])

  useEffect(() => {
    void loadAll()
  }, [loadAll])

  const reloadJobs = useCallback(async () => {
    try {
      const jobList = await api.listJobs({ limit: 100 })
      setJobs(jobList)
      setOffline(false)
      setLastRefresh(new Date())
      setRefreshKey((k) => k + 1)
    } catch (err) {
      setOffline(true)
      setError(err instanceof Error ? err.message : 'İlanlar yüklenemedi.')
    }
  }, [])

  // Gerçek zamanlı akış: otomatik toplayıcı arka planda yeni ilanları getirir;
  // panel sekme görünürken ilan listesini ve kaynak durumunu düzenli olarak yeniler.
  useEffect(() => {
    const tick = () => {
      if (document.hidden) return
      void reloadJobs()
      void api.sources().then((r) => setSources(r.sources)).catch(() => undefined)
      void api.health().then(setHealth).catch(() => undefined)
    }
    const timer = window.setInterval(tick, POLL_INTERVAL_MS)
    document.addEventListener('visibilitychange', tick)
    return () => {
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', tick)
    }
  }, [reloadJobs])

  const reloadApplications = useCallback(async () => {
    try {
      setApplications(await api.listApplications())
    } catch {
      /* önceki liste korunur */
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
    <div className={`app ${navOpen ? 'nav-open' : ''}`}>
      {navOpen && <div className="scrim" onClick={() => setNavOpen(false)} />}
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">JM</div>
          <div>
            <div className="brand-title">JobMatch</div>
            <div className="brand-sub">Kariyer otomasyonu</div>
          </div>
        </div>

        <nav className="nav" aria-label="Ana menü">
          {NAV_GROUPS.map((group) => (
            <div key={group.title}>
              <div className="nav-group">{group.title}</div>
              {group.items.filter((item) => isAdmin || !item.adminOnly).map((item) => (
                <button
                  key={item.key}
                  className={`nav-item ${section === item.key ? 'active' : ''}`}
                  onClick={() => setSection(item.key)}
                  title={item.hint}
                  type="button"
                  aria-current={section === item.key ? 'page' : undefined}
                >
                  {item.icon}
                  <span className="nav-label">{item.label}</span>
                  {item.key === 'approval' && applications.some((a) => a.approval_status === 'pending') && (
                    <span className="nav-count">
                      {applications.filter((a) => a.approval_status === 'pending').length}
                    </span>
                  )}
                </button>
              ))}
            </div>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div className="user-box">
            <button className="user-chip" type="button" onClick={() => setSection('account')} title="Hesabım">
              <span className="user-avatar">{(user.display_name || user.email).trim().charAt(0).toLocaleUpperCase('tr-TR')}</span>
              <span className="user-meta">
                <span className="user-name truncate">{user.display_name || user.email}</span>
                <span className="user-role">{ROLE_LABELS[user.role]}</span>
              </span>
            </button>
            <button className="icon-btn" type="button" onClick={onLogout} aria-label="Çıkış yap" title="Çıkış yap">
              <IconLogout />
            </button>
          </div>
          <div className="row-tight">
            <Badge tone={health?.crowdai.configured ? 'success' : 'default'}>
              CrowdAI {health?.crowdai.configured ? 'bağlı' : 'yerel mod'}
            </Badge>
          </div>
          {lastRefresh && (
            <div className="muted small">Son yenileme: {lastRefresh.toLocaleTimeString('tr-TR')}</div>
          )}
          <a className="nav-item" href="/docs" target="_blank" rel="noreferrer">
            <IconBook />
            <span className="nav-label">API belgeleri</span>
          </a>
        </div>
      </aside>

      <main className="main">
        <div className="topbar">
          <button
            className="icon-btn menu-btn"
            type="button"
            aria-label="Menüyü aç"
            onClick={() => setNavOpen(true)}
          >
            <IconMenu />
          </button>
          <form
            className="search"
            role="search"
            onSubmit={(e) => {
              e.preventDefault()
              setSection('jobs')
            }}
          >
            <IconSearch />
            <input
              className="input"
              value={search}
              placeholder="İlan, şirket veya konum ara…"
              aria-label="İlanlarda ara"
              onChange={(e) => {
                setSearch(e.target.value)
                if (section !== 'jobs' && e.target.value) setSection('jobs')
              }}
            />
          </form>
          <div className="topbar-right">
            <span className="badge" title="Canlı ilan çekimi">
              <span className={`status-dot ${health?.live_scraping ? 'on' : ''}`} />
              Canlı çekim {health?.live_scraping ? 'açık' : 'kapalı'}
            </span>
            <button
              className="icon-btn"
              type="button"
              aria-label={theme === 'light' ? 'Koyu temaya geç' : 'Açık temaya geç'}
              title={theme === 'light' ? 'Koyu tema' : 'Açık tema'}
              onClick={() => setTheme(theme === 'light' ? 'dark' : 'light')}
            >
              {theme === 'light' ? <IconMoon /> : <IconSun />}
            </button>
          </div>
        </div>
        {loading && (
          <div className="row" style={{ marginBottom: 14 }}>
            <Spinner />
            <span className="muted small">Panel yükleniyor…</span>
          </div>
        )}

        {offline && (
          <div style={{ marginBottom: 14 }}>
            <Alert kind="warning">
              Backend’e ulaşılamadı ({error}). Sahte ilan gösterilmiyor; backend’i başlatın
              (baslat.bat veya python -m jobmatch), panel kendiliğinden yeniden bağlanır.
            </Alert>
          </div>
        )}

        {section === 'overview' && (
          <Dashboard
            baseCv={baseCv}
            applications={applications}
            offline={offline}
            refreshKey={refreshKey}
            onOpenJob={selectJob}
            onNavigate={setSection}
          />
        )}

        {section === 'jobs' && (
          <JobFeed
            initialQuery={search}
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

        {section === 'cvs' && (
          <GeneratedCvs
            jobs={jobs}
            applications={applications}
            offline={offline}
            refreshKey={refreshKey}
            onApplicationsChanged={reloadApplications}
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

        {section === 'proxy' && isAdmin && (
          proxy ? (
            <ProxySettings proxy={proxy} sources={sources} onRefresh={loadAll} />
          ) : (
            <Alert kind="warning">Proxy bilgisi için backend bağlantısı gerekiyor.</Alert>
          )
        )}

        {section === 'automation' && (
          <Automation
            sources={sources}
            liveScrapingEnabled={health?.live_scraping ?? false}
            onJobsChanged={reloadJobs}
            canManage={isAdmin}
          />
        )}

        {section === 'admin' && isAdmin && (
          <AdminPanel currentUserId={user.id} offline={offline} refreshKey={refreshKey} onDataChanged={loadAll} />
        )}

        {section === 'account' && (
          <Account user={user} onUserChange={onUserChange} onLogout={onLogout} onNavigate={setSection} />
        )}
      </main>
    </div>
  )
}

/**
 * Oturum kapısı: giriş yapılmadan uygulamanın hiçbir bölümü açılmaz.
 * Oturum herhangi bir istekte düşerse (401) giriş ekranına dönülür.
 */
export default function App() {
  const [user, setUser] = useState<User | null>(null)
  const [checking, setChecking] = useState(true)
  const [offline, setOffline] = useState(false)

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', localStorage.getItem(THEME_KEY) ?? 'dark')
    api
      .me()
      .then((me) => setUser(me))
      .catch((err) => {
        setUser(null)
        setOffline(!(err instanceof ApiError))
      })
      .finally(() => setChecking(false))
    const onUnauthorized = () => setUser(null)
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
  }, [])

  const logout = useCallback(async () => {
    try {
      await api.logout()
    } finally {
      setUser(null)
    }
  }, [])

  if (checking) {
    return (
      <div className="auth-screen">
        <Spinner />
      </div>
    )
  }
  if (!user) {
    return (
      <Login
        offline={offline}
        onSignedIn={(signedIn) => {
          setOffline(false)
          setUser(signedIn)
        }}
      />
    )
  }
  // key: farklı bir hesapla girişte önceki kullanıcının verisi bellekte kalmasın.
  return <Workspace key={user.id} user={user} onUserChange={setUser} onLogout={() => void logout()} />
}
