import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import Dashboard from './components/Dashboard'
import Welcome, { introSeenKey, skipIntroOnce, takeSkipIntro, clearIntroOnSignIn } from './components/intro/Welcome'
import FindJobs from './components/jobs/FindJobs'
import ReviewJobs from './components/jobs/ReviewJobs'
import PickedJobs from './components/jobs/PickedJobs'
import JobPeek from './components/jobs/JobPeek'
import KpssJobs from './components/kpss/KpssJobs'
import KpssProfileEditor from './components/kpss/KpssProfileEditor'
import TopNav, { type NavGroup } from './components/TopNav'
import ReferenceCv from './components/ReferenceCv'
import Studio from './components/Studio'
import GeneratedCvs from './components/GeneratedCvs'
import Approval from './components/Approval'
import ProxySettings from './components/ProxySettings'
import StarField from './components/StarField'
import Automation from './components/Automation'
import Inbox from './components/Inbox'
import AdminPanel from './components/AdminPanel'
import SettingsTabs from './components/SettingsTabs'
import EmailPrompt, { EMAIL_DIGEST_ANCHOR } from './components/EmailPrompt'
import Account, { ROLE_LABELS } from './components/Account'
import Login, { ADMIN_LOGIN_HASH } from './components/Login'
import AdminGate from './components/AdminGate'
import NotificationBell from './components/NotificationBell'
import StepProgress, { type WorkflowStep } from './components/StepProgress'
import { Alert, Spinner } from './components/ui'
import { consumeBack, useBackClose } from './hooks/useBackClose'
import { useAmbientLight } from './hooks/useAmbientLight'
import { ADMIN_REQUIRED_EVENT, api, ApiError, UNAUTHORIZED_EVENT } from './services/api'
import type {
  ApplicationView,
  BaseCV,
  DispatchLogView,
  HealthStatus,
  JobPostingView,
  PickDecision,
  ProxyOverview,
  SourceInfo,
  TailoredApplication,
  User,
} from './types'

type SectionKey =
  | 'overview'
  | 'find'
  | 'review'
  | 'picked'
  | 'kpss'
  | 'kpssprofil'
  | 'basecv'
  | 'studio'
  | 'cvs'
  | 'approval'
  | 'proxy'
  | 'automation'
  | 'inbox'
  | 'admin'
  | 'account'

const NAV_GROUPS: NavGroup<SectionKey>[] = [
  { title: 'Genel Bakış', items: [{ key: 'overview', label: 'Genel Bakış', hint: 'Özet, grafikler ve etkinlikler' }] },
  { title: 'Ana CV', items: [{ key: 'basecv', label: 'Ana CV', hint: 'Değişmez Referans Ana CV' }] },
  {
    title: 'İlanlar',
    items: [
      { key: 'find', label: 'İlan bul', hint: 'Kaynak seçimi, ilan çekme ve puanlama' },
      { key: 'review', label: 'İncele & seç', hint: 'İlanları tek tek okuyun; seçin veya geçin' },
      { key: 'picked', label: 'Seçtiğim ilanlar', hint: 'Seçtiğiniz ilanlar ve CV üretimi' },
    ],
  },
  {
    title: 'KPSS Atama',
    items: [
      { key: 'kpss', label: 'KPSS ilanları', hint: 'KPSS puanı isteyen kamu ilanları ve uygunluğunuz' },
      { key: 'kpssprofil', label: 'KPSS bilgilerim', hint: 'KPSS puanları ve başvuru şartı bilgileri' },
    ],
  },
  {
    title: 'Üretilen CV’ler',
    items: [
      { key: 'studio', label: 'CV & Kapak Yazısı', hint: 'İlana özel CV ve kapak yazısı stüdyosu' },
      { key: 'cvs', label: 'Üretilen CV’lerim', hint: 'İlana özel CV PDF’leri: önizle, indir, yönet' },
      { key: 'approval', label: 'Onay ve Başvuru', hint: 'İnsan onayı ve ilan linkinden başvuru' },
    ],
  },
  {
    title: 'Yönetici',
    admin: true,
    items: [
      { key: 'admin', label: 'Yönetim Paneli', hint: 'Sistem, kullanıcılar, bildirimler, bakım' },
      { key: 'proxy', label: 'Proxy & Kaynaklar', hint: 'Proxy havuzu, hız, loglar' },
    ],
  },
]

/** Yönetici alanı: girişte parola yeniden sorulur, renkler değişir. */
const ADMIN_SECTIONS: ReadonlySet<SectionKey> = new Set<SectionKey>(['admin', 'proxy'])

const ALL_SECTIONS: ReadonlySet<SectionKey> = new Set<SectionKey>([
  ...NAV_GROUPS.flatMap((group) => group.items.map((item) => item.key)),
  'account',
  // Ayarlar (profil menüsü): otomasyon ve e-posta gelen kutusu
  'automation',
  'inbox',
])

/** Başvuru akışının ekranları: üstte adım çubuğu görünür. */
const WORKFLOW_SECTIONS: ReadonlySet<SectionKey> = new Set<SectionKey>([
  'overview',
  'basecv',
  'find',
  'review',
  'picked',
  'studio',
  'approval',
  'cvs',
])

type StepKey = 'basecv' | 'review' | 'studio' | 'approval'
/** Adım çubuğunda hangi adımın etkin görüneceği (üç ilan sayfası "İlan seç" adımıdır). */
const STEP_OF: Partial<Record<SectionKey, StepKey>> = {
  basecv: 'basecv',
  find: 'review',
  review: 'review',
  picked: 'review',
  studio: 'studio',
  cvs: 'studio',
  approval: 'approval',
}

/** Adres çubuğundaki konum: #/bolum veya #/review/<ilan-id> (incelenen ilan).
 *  Her ekran ve her incelenen ilan tarayıcı geçmişine yazılır; Geri düğmesi
 *  uygulamadan çıkmaz, yalnızca bir adım geri gider. Eski #/jobs adresleri
 *  İncele & seç sayfasına yönlenir. */
function readLocation(): { section: SectionKey | null; jobId: string | null } {
  const match = window.location.hash.match(/^#\/([a-z]+)(?:\/([^/?#]+))?/)
  if (!match) return { section: null, jobId: null }
  // #/yonetim: yönetici giriş adresi; girişten sonra Yönetim Paneli açılır.
  const raw = match[1] === 'jobs' ? 'review' : match[1] === 'yonetim' ? 'admin' : match[1]
  const section = ALL_SECTIONS.has(raw as SectionKey) ? (raw as SectionKey) : null
  return { section, jobId: section === 'review' && match[2] ? decodeURIComponent(match[2]) : null }
}

function hashFor(section: SectionKey, jobId: string | null): string {
  return section === 'review' && jobId ? `#/review/${encodeURIComponent(jobId)}` : `#/${section}`
}

const THEME_KEY = 'kariyerizi-theme'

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
  const adminMode = isAdmin && user.admin_mode
  // Yönetici girişiyle açılan oturum doğrudan Yönetim Paneline gider.
  const [section, setSectionState] = useState<SectionKey>(() => {
    if (adminMode) return 'admin'
    const { section: fromUrl } = readLocation()
    return fromUrl && (isAdmin || !ADMIN_SECTIONS.has(fromUrl)) ? fromUrl : 'overview'
  })
  const [reviewJobId, setReviewJobId] = useState<string | null>(() => readLocation().jobId)
  const inAdminZone = isAdmin && ADMIN_SECTIONS.has(section)

  useEffect(() => {
    if (inAdminZone) document.documentElement.setAttribute('data-zone', 'admin')
    else document.documentElement.removeAttribute('data-zone')
    return () => document.documentElement.removeAttribute('data-zone')
  }, [inAdminZone])

  // Yönetici modu sunucuda süre dolunca kapanır: yönetim ucu 403 verirse kapı yeniden açılır.
  useEffect(() => {
    const onRequired = () => onUserChange({ ...user, admin_mode: false, admin_until: '' })
    window.addEventListener(ADMIN_REQUIRED_EVENT, onRequired)
    return () => window.removeEventListener(ADMIN_REQUIRED_EVENT, onRequired)
  }, [user, onUserChange])

  // Yönetici alanındayken kalan süre güncel tutulur (her işlem süreyi uzatır).
  const [, setClock] = useState(0)
  useEffect(() => {
    if (!inAdminZone || !adminMode) return
    const timer = window.setInterval(() => {
      setClock((t) => t + 1)
      api.me().then(onUserChange).catch(() => undefined)
    }, 60_000)
    return () => window.clearInterval(timer)
  }, [inAdminZone, adminMode, onUserChange])

  const exitAdminMode = useCallback(async () => {
    try {
      onUserChange(await api.adminExit())
    } catch {
      onUserChange({ ...user, admin_mode: false, admin_until: '' })
    }
    setSectionState('overview')
    setReviewJobId(null)
    window.history.pushState({ kz: 'app' }, '', '#/overview')
  }, [user, onUserChange])
  const [refreshKey, setRefreshKey] = useState(0)
  // Karşılama (kristal K açılışı + 4 adımlı rehber): açılış animasyonu her sayfa
  // yüklemesinde ve girişten sonra oynar; rehber kullanıcı başına yalnızca ilk girişte gösterilir.
  // Tek istisna: yönetici adresinden (#/yonetim) girişin hemen ardından doğrudan panel açılır.
  const [welcome, setWelcome] = useState(() => !takeSkipIntro())
  const [introOnly, setIntroOnly] = useState(() => {
    try {
      return !!localStorage.getItem(introSeenKey(user.id))
    } catch {
      return true
    }
  })
  const [theme, setTheme] = useState<'light' | 'dark'>(
    () => (localStorage.getItem(THEME_KEY) as 'light' | 'dark') ?? 'light',
  )
  const setSection = useCallback((key: SectionKey) => {
    setSectionState(key)
    setReviewJobId(null)
    window.scrollTo({ top: 0 })
    const target = hashFor(key, null)
    if (window.location.hash !== target) window.history.pushState({ kz: 'app' }, '', target)
  }, [])

  // İlk açılışta mevcut ekran adrese yazılır; Geri/İleri düğmeleri ekranlar arasında gezer.
  // Geçmişin en altına bir "taban" adımı konur: Geri tuşu uygulamanın ilk ekranında da
  // siteden çıkmaz; önce Genel Bakış'a döner, orada iki kez basılırsa çıkılır.
  const sectionRef = useRef(section)
  sectionRef.current = section
  const [exitHint, setExitHint] = useState(false)
  const exitArmed = useRef(0)
  useEffect(() => {
    // Yönetim Paneli alt sayfası (#/admin/kayitlar) yenilemede korunur.
    const keepAdminSub = section === 'admin' && /^#\/admin\/[a-z]+/.test(window.location.hash)
    const target = keepAdminSub ? window.location.hash : hashFor(section, readLocation().jobId)
    const state = window.history.state as { kz?: string } | null
    if (!state?.kz) {
      window.history.replaceState({ kz: 'root' }, '', target)
      window.history.pushState({ kz: 'app' }, '', target)
    } else if (window.location.hash !== target) {
      window.history.replaceState(state, '', target)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])
  useEffect(() => {
    // Geri/İleri: önce açık katman (karşılama, önizleme, panel) kapanır; sonra yalnızca bir adım
    // (bir ekran ya da bir ilan) geri gidilir. Filtreler ve seçimler korunur, hiçbir işlem geri alınmaz.
    const onPop = (event: PopStateEvent) => {
      if (consumeBack()) return
      if ((event.state as { kz?: string } | null)?.kz === 'root') {
        if (sectionRef.current !== 'overview') {
          setSectionState('overview')
          setReviewJobId(null)
          window.history.pushState({ kz: 'app' }, '', '#/overview')
          return
        }
        if (Date.now() - exitArmed.current < 2500) {
          window.history.back() // ikinci basış: gerçekten çık
          return
        }
        exitArmed.current = Date.now()
        setExitHint(true)
        window.setTimeout(() => setExitHint(false), 2500)
        window.history.pushState({ kz: 'app' }, '', '#/overview')
        return
      }
      const { section: fromUrl, jobId } = readLocation()
      const next = fromUrl && (isAdmin || !ADMIN_SECTIONS.has(fromUrl)) ? fromUrl : 'overview'
      setSectionState(next)
      setReviewJobId(next === 'review' ? jobId : null)
    }
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [isAdmin])

  // Açılmış ilanlar (kullanıcıya özel, bu tarayıcıda) listede soluk görünür.
  const viewedKey = `kariyerizi-viewed-${user.id}`
  const [viewedIds, setViewedIds] = useState<ReadonlySet<string>>(() => {
    try {
      const stored = JSON.parse(localStorage.getItem(viewedKey) ?? '[]')
      return new Set(Array.isArray(stored) ? (stored as string[]) : [])
    } catch {
      return new Set()
    }
  })
  const markViewed = useCallback(
    (jobId: string) =>
      setViewedIds((prev) => {
        if (prev.has(jobId)) return prev
        const next = new Set(prev)
        next.add(jobId)
        localStorage.setItem(viewedKey, JSON.stringify([...next].slice(-500)))
        return next
      }),
    [viewedKey],
  )
  /** İncele & seç sayfasında bir ilanı açar. Her ilan geçmişe bir adım olarak yazılır;
   *  `replace` ilk açılışta adresi düzeltmek içindir (Geri bir adım fazla gitmesin). */
  const openReview = useCallback(
    (jobId: string, replace = false) => {
      setSectionState((prev) => {
        if (prev !== 'review') window.scrollTo({ top: 0 })
        return 'review'
      })
      setReviewJobId(jobId)
      markViewed(jobId)
      const target = hashFor('review', jobId)
      if (window.location.hash === target) return
      if (replace) window.history.replaceState(window.history.state, '', target)
      else window.history.pushState({ kz: 'app' }, '', target)
    },
    [markViewed],
  )
  const [offline, setOffline] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [baseCv, setBaseCv] = useState<BaseCV>(EMPTY_BASE_CV)
  const [jobs, setJobs] = useState<JobPostingView[]>([])
  const [sources, setSources] = useState<SourceInfo[]>([])
  const [health, setHealth] = useState<HealthStatus | null>(null)
  const [proxy, setProxy] = useState<ProxyOverview | null>(null)
  const [logs, setLogs] = useState<DispatchLogView[]>([])

  const [selectedJobId, setSelectedJobId] = useState<string | null>(null)
  // Kullanıcı bir ilanı bilerek seçti mi (ilk yüklemedeki otomatik seçim sayılmaz).
  const [jobPicked, setJobPicked] = useState(false)
  const [application, setApplication] = useState<TailoredApplication | null>(null)
  const [applications, setApplications] = useState<ApplicationView[]>([])
  const applicationsRef = useRef<ApplicationView[]>([])
  applicationsRef.current = applications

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
        adminMode ? api.proxyOverview().catch(() => null) : Promise.resolve(null),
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
      setRefreshKey((k) => k + 1)
    } catch (err) {
      setOffline(true)
      setError(err instanceof Error ? err.message : 'Backend’e ulaşılamadı.')
    } finally {
      setLoading(false)
    }
  }, [adminMode])

  useEffect(() => {
    void loadAll()
  }, [loadAll])

  const reloadJobs = useCallback(async () => {
    try {
      const jobList = await api.listJobs({ limit: 100 })
      setJobs(jobList)
      setOffline(false)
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

  const pickedJobs = useMemo(() => jobs.filter((job) => job.pick === 'picked'), [jobs])

  /** Seç / Geç kararı: sunucuya yazılır, liste yerinde güncellenir (sayfa yenilenmez). */
  const pickJob = useCallback(async (jobId: string, decision: PickDecision) => {
    const updated = await api.pickJob(jobId, decision)
    setJobs((prev) => prev.map((job) => (job.id === jobId ? { ...job, pick: updated.pick, picked_at: updated.picked_at } : job)))
    // Seçilen ilan bu turun ilanı olur: adım çubuğu onunla ilerler.
    if (updated.pick === 'picked') {
      setSelectedJobId(jobId)
      setJobPicked(true)
      const existing = applicationsRef.current.find((app) => app.job_id === jobId)
      setApplication(existing ? (existing as unknown as TailoredApplication) : null)
    }
  }, [])

  // Adım çubuğu tüm geçmişi değil, şu an üzerinde çalışılan ilanı izler:
  // ilan seçilince 2, o ilanın CV'si üretilince 3, onaylanınca 4 tamamlanır.
  const cycleApplication = useMemo(() => {
    if (!jobPicked || !selectedJobId) return null
    const latest = applications.find((app) => app.job_id === selectedJobId)
    if (latest) return latest
    return application && application.job_id === selectedJobId ? application : null
  }, [jobPicked, selectedJobId, applications, application])
  const cycleApproved = cycleApplication?.approval_status === 'approved'

  // Bir ilanın döngüsü bittikten sonra İlan seç'e dönülünce çubuk baştan başlar.
  useEffect(() => {
    if (section === 'review' && cycleApproved) {
      setJobPicked(false)
      setApplication(null)
    }
  }, [section, cycleApproved])

  const workflowSteps: WorkflowStep<StepKey>[] = useMemo(() => {
    const hasBaseCv = Boolean(baseCv.full_name || baseCv.experience.length || baseCv.raw_text)
    return [
      { key: 'basecv', label: 'Ana CV', hint: 'Referans özgeçmişinizi yükleyin', done: hasBaseCv },
      {
        key: 'review',
        label: 'İlan seç',
        hint: 'İlanları inceleyip seçin',
        done: jobPicked && selectedJobId !== null,
      },
      {
        key: 'studio',
        label: 'İlana özel CV',
        hint: 'CV ve kapak yazısını üretin',
        done: cycleApplication !== null,
      },
      {
        key: 'approval',
        label: 'Onay & başvuru',
        hint: 'Onaylayın ve ilana başvurun',
        done: cycleApproved,
      },
    ]
  }, [baseCv, jobPicked, selectedJobId, cycleApplication, cycleApproved])

  const selectedJob = useMemo(
    () => jobs.find((job) => job.id === selectedJobId) ?? null,
    [jobs, selectedJobId],
  )

  // İlan detayları katmanı (Genel Bakış ve Seçtiklerim'den açılır).
  const [peekJobId, setPeekJobId] = useState<string | null>(null)
  // Genel Bakış daha uzun listeyle çalışır; bellekteki ilk 100 ilanda yoksa ilan ayrıca alınır.
  const [peekExtra, setPeekExtra] = useState<JobPostingView | null>(null)
  const peekJob = useMemo(
    () => jobs.find((job) => job.id === peekJobId) ?? (peekExtra?.id === peekJobId ? peekExtra : null),
    [jobs, peekJobId, peekExtra],
  )
  const openPeek = useCallback(
    (jobId: string) => {
      markViewed(jobId)
      setPeekJobId(jobId)
      if (!jobs.some((job) => job.id === jobId)) {
        api
          .listJobs({ limit: 500 })
          .then((list) => setPeekExtra(list.find((job) => job.id === jobId) ?? null))
          .catch(() => setPeekExtra(null))
      }
    },
    [markViewed, jobs],
  )
  const closePeek = useCallback(() => setPeekJobId(null), [])

  const selectJob = useCallback(
    (jobId: string) => {
      setSelectedJobId(jobId)
      setJobPicked(true)
      const existing = applications.find((app) => app.job_id === jobId)
      setApplication(existing ? (existing as unknown as TailoredApplication) : null)
      markViewed(jobId)
      setSection('studio')
    },
    [applications, markViewed, setSection],
  )

  const handleTailored = useCallback((app: TailoredApplication | null) => {
    setApplication(app)
    void reloadApplications()
    void reloadJobs()
  }, [reloadApplications, reloadJobs])

  /** E-posta bildirimi önerisi kabul edildi: Ayarlar › Otomasyon'daki e-posta kartına gidilir. */
  const openEmailSettings = () => {
    setSection('automation')
    let tries = 0
    const find = () => {
      const card = document.getElementById(EMAIL_DIGEST_ANCHOR)
      if (card) {
        card.scrollIntoView({ behavior: 'smooth', block: 'start' })
        card.classList.add('flash')
        window.setTimeout(() => card.classList.remove('flash'), 1800)
      } else if (tries++ < 30) window.setTimeout(find, 100)
    }
    window.setTimeout(find, 50)
  }

  const finishWelcome = useCallback(() => {
    clearIntroOnSignIn()
    try {
      localStorage.setItem(introSeenKey(user.id), new Date().toISOString())
    } catch {
      /* gizli pencere: yalnızca bu oturum için kapanır */
    }
    setWelcome(false)
    setSection('overview')
  }, [user.id, setSection])
  // Geri tuşu karşılamayı kapatır (uygulamadan çıkmaz).
  useBackClose(welcome, finishWelcome)
  useAmbientLight()

  return (
    <div className="app app-top">
      <div className="ambient-glow" aria-hidden="true" />
      <StarField />
      <JobPeek
        job={peekJob}
        onClose={closePeek}
        onReview={(jobId) => {
          setPeekJobId(null)
          openReview(jobId)
        }}
        onGenerate={(jobId) => {
          setPeekJobId(null)
          selectJob(jobId)
        }}
        onPick={pickJob}
        onNext={(jobId) => {
          // Sıradaki incelenmemiş ilan: en yüksek uyumdan başlayarak.
          const next = jobs
            .filter((job) => !job.pick && job.id !== jobId)
            .sort((a, b) => (b.analysis?.match_score ?? -1) - (a.analysis?.match_score ?? -1))[0]
          setPeekJobId(next ? next.id : null)
        }}
        offline={offline}
      />
      {exitHint && (
        <div className="exit-hint" role="status">
          Uygulamadan çıkmak için tekrar Geri’ye basın
        </div>
      )}
      {welcome && (
        <Welcome
          baseCv={baseCv}
          onBaseCvChange={(cv) => {
            setBaseCv(cv)
            void reloadJobs()
          }}
          onDone={finishWelcome}
          introOnly={introOnly}
        />
      )}
      <TopNav
        groups={NAV_GROUPS.filter((group) => isAdmin || !group.admin)}
        current={section}
        onGo={setSection}
        user={user}
        roleLabel={ROLE_LABELS[user.role]}
        theme={theme}
        onToggleTheme={() => setTheme(theme === 'light' ? 'dark' : 'light')}
        onLogout={onLogout}
        onAccount={() => setSection('account')}
        onReplayIntro={() => {
          setIntroOnly(false)
          setWelcome(true)
        }}
        llmConfigured={Boolean(health?.crowdai.configured)}
        picked={pickedJobs}
        onOpenPicked={() => setSection('picked')}
        onGenerate={selectJob}
        onReviewJob={(jobId) => openReview(jobId)}
        onUnpick={pickJob}
        onSettings={() => setSection('automation')}
        extra={isAdmin ? <NotificationBell onOpenAdmin={() => setSection('admin')} /> : null}
      />

      <main className="main main-top">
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

        {WORKFLOW_SECTIONS.has(section) && (
          <StepProgress
            steps={workflowSteps}
            current={STEP_OF[section] ?? null}
            onGo={(key) => setSection(key)}
          />
        )}

        {/* Her ekran değişiminde içerik canlı biçimde girer (kartlar sırayla belirir). */}
        <div className="page-anim" key={section}>
        {section === 'overview' && (
          <Dashboard
            baseCv={baseCv}
            applications={applications}
            offline={offline}
            refreshKey={refreshKey}
            onOpenJob={openPeek}
            viewedIds={viewedIds}
            adminMode={adminMode}
            onNavigate={setSection}
            onReplayIntro={() => {
          setIntroOnly(false)
          setWelcome(true)
        }}
          />
        )}

        {section === 'find' && (
          <FindJobs
            jobs={jobs}
            sources={sources}
            baseCv={baseCv}
            offline={offline}
            onJobsChanged={reloadJobs}
            onStartReview={() => setSection('review')}
          />
        )}

        {section === 'review' && !welcome && <EmailPrompt userId={user.id} onAccept={openEmailSettings} />}

        {section === 'review' && (
          <ReviewJobs
            jobs={jobs}
            currentId={reviewJobId}
            offline={offline}
            viewedIds={viewedIds}
            externalQuery=""
            onOpen={openReview}
            onPick={pickJob}
            onGenerate={selectJob}
            onFind={() => setSection('find')}
            onJobsChanged={reloadJobs}
          />
        )}

        {section === 'picked' && (
          <PickedJobs
            jobs={jobs}
            offline={offline}
            onGenerate={selectJob}
            onReview={openPeek}
            viewedIds={viewedIds}
            onPick={pickJob}
            onStartReview={() => setSection('review')}
          />
        )}

        {section === 'kpss' && (
          <KpssJobs
            offline={offline}
            onOpenJob={openPeek}
            onPick={pickJob}
            onGenerate={selectJob}
            onGoProfile={() => setSection('kpssprofil')}
            onJobsChanged={reloadJobs}
          />
        )}

        {section === 'kpssprofil' && <KpssProfileEditor offline={offline} onGoJobs={() => setSection('kpss')} />}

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
            pickedJobs={jobs.filter((item) => item.pick === 'picked')}
            onSelectJob={selectJob}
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

        {inAdminZone && !adminMode && (
          <AdminGate
            user={user}
            onEntered={(updated) => {
              onUserChange(updated)
            }}
          />
        )}

        {inAdminZone && adminMode && (
          <div className="admin-banner" role="status">
            <span>Yönetici modu açık · çıkış yapana kadar sürer</span>
            <span className="spacer" />
            <button className="btn btn-sm" type="button" onClick={() => void exitAdminMode()}>
              Yönetici modundan çık
            </button>
          </div>
        )}

        {section === 'proxy' && adminMode && (
          proxy ? (
            <ProxySettings proxy={proxy} sources={sources} onRefresh={loadAll} />
          ) : (
            <Alert kind="warning">Proxy bilgisi için backend bağlantısı gerekiyor.</Alert>
          )
        )}

        {(section === 'automation' || section === 'inbox') && <SettingsTabs current={section} onGo={setSection} />}

        {section === 'automation' && (
          <Automation
            sources={sources}
            liveScrapingEnabled={health?.live_scraping ?? false}
            onJobsChanged={reloadJobs}
            canManage={adminMode}
            userEmail={user.email}
          />
        )}

        {section === 'inbox' && <Inbox onJobsChanged={() => void reloadJobs()} />}

        {section === 'admin' && adminMode && (
          <AdminPanel currentUserId={user.id} offline={offline} refreshKey={refreshKey} onDataChanged={loadAll} />
        )}

        {section === 'account' && (
          <Account user={user} onUserChange={onUserChange} onLogout={onLogout} onNavigate={setSection} />
        )}
        </div>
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
    document.documentElement.setAttribute('data-theme', localStorage.getItem(THEME_KEY) ?? 'light')
    api
      .me()
      .then((me) => {
        try {
          localStorage.setItem('kariyerizi:known-account', '1') // Google/LinkedIn dönüşü dahil
        } catch {
          /* yok say */
        }
        setUser(me)
      })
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
          if (window.location.hash.startsWith(ADMIN_LOGIN_HASH)) skipIntroOnce()
          setOffline(false)
          setUser(signedIn)
        }}
      />
    )
  }
  // key: farklı bir hesapla girişte önceki kullanıcının verisi bellekte kalmasın.
  return <Workspace key={user.id} user={user} onUserChange={setUser} onLogout={() => void logout()} />
}
