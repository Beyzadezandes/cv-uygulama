/**
 * Mock veri desteği.
 *
 * Backend'e ulaşılamadığında arayüzün tam işlevselliyle çalışmasını sağlar.
 * `VITE_USE_MOCK=true` ile mock modu kalıcı olarak açılabilir.
 */
import type {
  ApplicationView,
  AutoCollectStatus,
  BaseCV,
  DispatchLogView,
  JobPostingView,
  JobSelection,
  ProxyOverview,
  ScrapeRunView,
  SourceInfo,
  TailoredApplication,
} from '../types'

export const MOCK_BASE_CV: BaseCV = {
  id: 'base',
  full_name: 'Demo Aday',
  contact_info: {
    email: 'demo.aday@example.com',
    phone: '+90 555 000 00 00',
    location: 'Konya, Türkiye',
    linkedin: 'https://linkedin.com/in/demo-aday',
    github: 'https://github.com/demo-aday',
    website: '',
  },
  summary:
    'Yazılım geliştirme alanında 2 yıllık staj ve proje deneyimine sahip, Python ve modern web teknolojileriyle çalışan aday.',
  education: [
    {
      institution: 'Konya Teknik Üniversitesi',
      degree: 'Bilgisayar Mühendisliği',
      field: 'Bilgisayar Mühendisliği',
      start_date: '2021',
      end_date: '2025',
      description: 'GPA: 3.45/4.00',
    },
  ],
  experience: [
    {
      id: 'exp_1',
      company: 'ABC Yazılım A.Ş.',
      title: 'Stajyer Yazılım Geliştirici',
      start_date: '2023-06',
      end_date: '2023-12',
      location: 'Konya',
      bullets: [
        'Python ve FastAPI ile REST API servisleri geliştirildi.',
        'PostgreSQL veritabanı şemaları tasarlandı ve sorgular optimize edildi.',
        'Git ile sürüm kontrolü ve ekip içi code review süreçleri kullanıldı.',
      ],
    },
  ],
  projects: [
    {
      id: 'prj_1',
      name: 'İlan Takip Otomasyonu',
      role: 'Geliştirici',
      period: '2024',
      link: 'https://github.com/demo-aday/ilan-takip',
      bullets: [
        'BeautifulSoup ve Playwright ile çoklu kaynaktan ilan toplayan Python scraper geliştirildi.',
        'Proxy havuzu, jitter ve retry mekanizmaları ile 429/403 hatalarının azaltılması sağlandı.',
        'FastAPI ve SQLite ile REST API ve kalıcı veri katmanı kuruldu.',
      ],
    },
  ],
  skills: [
    'Python',
    'FastAPI',
    'JavaScript',
    'TypeScript',
    'React',
    'SQL',
    'PostgreSQL',
    'REST API',
    'Git',
    'Docker',
    'Linux',
    'Web Scraping',
  ],
  certifications: [
    { name: 'Python ile Programlama', issuer: 'BTK Akademi', date: '2023' },
    { name: 'Docker ve Kubernetes', issuer: 'Udemy', date: '2024' },
  ],
  languages: [
    { name: 'Türkçe', level: 'Ana dil' },
    { name: 'İngilizce', level: 'B2' },
  ],
  activities: [],
  raw_text: '',
  is_reference: true,
  is_demo: true,
  updated_at: new Date().toISOString(),
}

const MOCK_JOBS: JobPostingView[] = [
  {
    id: 'job_mock_1',
    source: 'kariyer.net',
    external_id: '1001',
    title: 'Backend Geliştirici (Python)',
    company: 'Nova Teknoloji A.Ş.',
    location: 'İstanbul / Hybrid',
    employment_type: 'Tam Zamanlı',
    description:
      'Python ve FastAPI ile mikroservis tabanlı backend servisleri geliştirecek Backend Geliştirici arıyoruz. PostgreSQL, Redis ve Docker deneyimi beklenir. Kubernetes ortamlarında çalışma tecrübesi artı puan olacaktır.',
    apply_url: 'https://www.kariyer.net/ilan/demo-kariyer-1001',
    content_hash: 'mockhash1',
    status: 'analyzed',
    query: 'python',
    is_demo: true,
    created_at: new Date().toISOString(),
    analysis: {
      id: 'anl_mock_1',
      match_score: 82,
      matched_skills: ['Python', 'FastAPI', 'PostgreSQL', 'Docker', 'REST API'],
      gap_skills: ['Redis', 'Kubernetes', 'Microservices'],
      fit_summary:
        'Backend yığınında güçlü; Redis ve mikroservis deneyimi Ana CV’de yer almıyor.',
      recommended_action: 'tailor_and_review',
      provider: 'mock',
      created_at: new Date().toISOString(),
    },
    application_id: 'app_mock_1',
    approval_status: 'pending',
    selection: {
      verdict: 'selected',
      match_score: 82,
      rank: 1,
      reasons: [
        'Backend yığınında güçlü eşleşme: Python, FastAPI, PostgreSQL.',
        'Ana CV’de doğrulanamayan Redis deneyimi raporlanmadı.',
      ],
      provider: 'mock',
      created_at: new Date().toISOString(),
    },
    apply: {
      apply_url: 'https://www.kariyer.net/ilan/demo-kariyer-1001',
      canonical_url: 'https://www.kariyer.net/ilan/demo-kariyer-1001',
      source: 'kariyer.net',
      external_id: '1001',
      is_direct: true,
      search_fallback_url: 'https://www.kariyer.net/is-ilanlari?q=Backend+Geliştirici',
      tracking: { source: 'kariyer.net' },
      instructions: 'Bu bağlantı doğrudan başvuru formuna gider.',
    },
  },
  {
    id: 'job_mock_2',
    source: 'iskur',
    external_id: '2002',
    title: 'Full Stack Yazılım Geliştirici',
    company: 'Ege Teknoloji',
    location: 'Konya',
    employment_type: 'Tam Zamanlı',
    description:
      'React ve TypeScript ile ön uygulama, Python ile backend geliştirecek yazılım geliştirici arıyoruz. Agile çalışma modeline uyum önemlidir.',
    apply_url: 'https://esube.iskur.gov.tr/isara/demo-iskur-2002',
    content_hash: 'mockhash2',
    status: 'analyzed',
    query: 'full stack',
    is_demo: true,
    created_at: new Date().toISOString(),
    analysis: {
      id: 'anl_mock_2',
      match_score: 74,
      matched_skills: ['React', 'TypeScript', 'Python', 'SQL'],
      gap_skills: ['Agile / Scrum', 'Test / QA'],
      fit_summary: 'Full stack yığını örtüşüyor; test ve süreç yönetimi deneyimi belirtilmemiş.',
      recommended_action: 'tailor_and_review',
      provider: 'mock',
      created_at: new Date().toISOString(),
    },
    application_id: null,
    approval_status: null,
    selection: {
      verdict: 'review',
      match_score: 74,
      rank: 2,
      reasons: ['React/TypeScript örtüşüyor; test ve süreç yönetimi boşluğu var.'],
      provider: 'mock',
      created_at: new Date().toISOString(),
    },
    apply: {
      apply_url: 'https://esube.iskur.gov.tr/isara/demo-iskur-2002',
      canonical_url: 'https://esube.iskur.gov.tr/isara/demo-iskur-2002',
      source: 'iskur',
      external_id: '2002',
      is_direct: true,
      search_fallback_url: 'https://esube.iskur.gov.tr/Istihdam/AcikIsIlanAra.aspx?q=Full+Stack',
      tracking: { source: 'iskur' },
      instructions: 'Bu bağlantı doğrudan başvuru formuna gider.',
    },
  },
]

export const MOCK_SOURCES: SourceInfo[] = [
  {
    key: 'kariyer.net',
    display_name: 'Kariyer.net',
    search_url: 'https://www.kariyer.net/is-ilanlari',
    enabled_by_default: true,
    live_allowed: true,
  },
  {
    key: 'linkedin',
    display_name: 'LinkedIn',
    search_url: 'https://www.linkedin.com/jobs/search',
    enabled_by_default: false,
    live_allowed: false,
  },
  {
    key: 'iskur',
    display_name: 'İŞKUR',
    search_url: 'https://esube.iskur.gov.tr/Istihdam/AcikIsIlanAra.aspx',
    enabled_by_default: true,
    live_allowed: true,
  },
  {
    key: 'kariyer_kapisi',
    display_name: 'Kariyer Kapısı',
    search_url: 'https://kariyerkapisi.gov.tr/isealim',
    enabled_by_default: true,
    live_allowed: true,
  },
  {
    key: 'isin_olsun',
    display_name: 'İşin Olsun',
    search_url: 'https://isinolsun.com/is-ilanlari',
    enabled_by_default: true,
    live_allowed: true,
  },
]

export const MOCK_PROXY: ProxyOverview = {
  proxies: [
    {
      url: 'direct',
      masked_url: 'direct',
      enabled: true,
      healthy: true,
      success_count: 12,
      failure_count: 0,
      consecutive_failures: 0,
      avg_latency_ms: 240,
      cooldown_until: 0,
      last_checked_at: new Date().toISOString(),
      last_error: '',
      label: 'Doğrudan bağlantı',
      origin: 'system',
      added_at: new Date().toISOString(),
      is_direct: true,
      success_rate: 1,
      in_cooldown: false,
    },
    {
      url: 'http://proxy.example.com:8080',
      masked_url: 'http://proxy.example.com:8080',
      enabled: true,
      healthy: true,
      success_count: 7,
      failure_count: 1,
      consecutive_failures: 0,
      avg_latency_ms: 510,
      cooldown_until: 0,
      last_checked_at: new Date().toISOString(),
      last_error: '',
      label: 'TR-ISP-1',
      origin: 'manual',
      added_at: new Date().toISOString(),
      is_direct: false,
      success_rate: 0.875,
      in_cooldown: false,
    },
    {
      url: 'http://proxy2.example.com:3128',
      masked_url: 'http://proxy2.example.com:3128',
      enabled: true,
      healthy: false,
      success_count: 1,
      failure_count: 4,
      consecutive_failures: 3,
      avg_latency_ms: 1200,
      cooldown_until: 0,
      last_checked_at: new Date().toISOString(),
      last_error: 'HTTP 429',
      label: 'DE-ISP-2',
      origin: 'manual',
      added_at: new Date().toISOString(),
      is_direct: false,
      success_rate: 0.2,
      in_cooldown: false,
    },
  ],
  settings: {
    live_enabled: false,
    sources: ['kariyer.net', 'iskur', 'kariyer_kapisi', 'isin_olsun'],
    enable_linkedin: false,
    min_delay_seconds: 0.8,
    max_delay_seconds: 2.5,
    max_retries: 3,
    timeout_seconds: 20,
    backoff_base_seconds: 2,
    detail_fetch_limit: 5,
    proxy_urls: ['http://proxy.example.com:8080', 'http://proxy2.example.com:3128'],
    rotation_strategy: 'random',
    allow_direct: true,
    persist_stats: true,
  },
  live_allowed_sources: ['kariyer.net', 'iskur', 'kariyer_kapisi', 'isin_olsun'],
  stats: {
    total: 3,
    enabled: 3,
    healthy: 2,
    in_cooldown: 0,
    success_count: 20,
    failure_count: 5,
    requests: 25,
    success_rate: 0.8,
    avg_latency_ms: 650,
    rotations: 3,
    blocks: 2,
  },
  rotation_strategy: 'random',
  allow_direct: true,
  health_url: 'https://example.com/',
}

export const MOCK_APPLICATION: TailoredApplication = {
  id: 'app_mock_1',
  job_id: 'job_mock_1',
  tailored_cv_text: `DEMO ADAY
demo.aday@example.com | +90 555 000 00 00 | Konya, Türkiye
Stajyer Yazılım Geliştirici | Backend Geliştirici (Python)

ÖZET
Python ve FastAPI ile backend servisleri geliştirme deneyimi.

DENEYİM
Stajyer Yazılım Geliştirici @ ABC Yazılım A.Ş. (2023-06 - 2023-12)
- Python ve FastAPI ile REST API servisleri geliştirildi.

PROJELER
İlan Takip Otomasyonu - Geliştirici (2024)
- FastAPI ve SQLite ile REST API ve kalıcı veri katmanı kuruldu.

YETKİNLİKLER
Python, FastAPI, PostgreSQL, Docker, REST API, Git`,
  tailored_cv_structured: {
    headline: 'Stajyer Yazılım Geliştirici | Backend Geliştirici (Python)',
    summary: 'Python ve FastAPI ile backend servisleri geliştirme deneyimi.',
    experience: [],
    projects: [],
    education: [],
    skills: ['Python', 'FastAPI', 'PostgreSQL', 'Docker', 'REST API', 'Git'],
    certifications: [],
    languages: [],
  },
  cover_letter:
    'Sayın Yetkili,\n\nBackend Geliştirici pozisyonu için başvurduğuma memnun oldum. Ana özgeçmişimde yer alan Python, FastAPI ve PostgreSQL yetkinlikleri rolün ihtiyaçlarıyla örtüşmektedir.\n\nSaygılarımla,\nDemo Aday',
  grounding_audit: [
    {
      claim: 'Python ve FastAPI ile REST API servisleri geliştirildi',
      source_section: 'experience',
      source_ref: 'exp_1',
      source_excerpt: 'Python ve FastAPI ile REST API servisleri geliştirildi.',
      method: 'verbatim',
    },
    {
      claim: 'Beceri listesi',
      source_section: 'skills',
      source_ref: 'base_cv.skills',
      source_excerpt: 'Python, FastAPI, PostgreSQL, Docker',
      method: 'reordered',
    },
  ],
  approval_status: 'pending',
  approved_at: null,
  content_fingerprint: 'mock-fingerprint',
  provider: 'mock',
  model: 'mock-model',
  integrity: {
    verified: true,
    dropped_claims: [],
    replaced_with_base: [],
    notes: ['Mock içerik: tüm vurgular Ana CV’den doğrulandı.'],
    checked_at: new Date().toISOString(),
  },
  created_at: new Date().toISOString(),
  updated_at: new Date().toISOString(),
}

export const MOCK_APPLICATIONS: ApplicationView[] = [
  {
    ...MOCK_APPLICATION,
    job_title: 'Backend Geliştirici (Python)',
    job_company: 'Nova Teknoloji A.Ş.',
    job_source: 'kariyer.net',
    apply_url: 'https://www.kariyer.net/ilan/demo-kariyer-1001',
    match_score: 82,
  },
]

export const MOCK_LOGS: DispatchLogView[] = [
  {
    id: 'dsp_mock_1',
    application_id: 'app_mock_1',
    channel: 'email',
    recipient_or_endpoint: 'ik@nova-ornek.com',
    delivery_status: 'queued',
    response_payload: { mode: 'outbox', note: 'Mock kayıt' },
    message_id: '<mock@jobmatch>',
    dispatched_at: new Date().toISOString(),
    job_title: 'Backend Geliştirici (Python)',
    job_company: 'Nova Teknoloji A.Ş.',
    application_approval_status: 'approved',
  },
]

export const MOCK_JOBS_LIST = MOCK_JOBS

export const MOCK_SELECTIONS: JobSelection[] = [
  {
    id: 'sel_mock_1',
    job_id: 'job_mock_1',
    verdict: 'selected',
    match_score: 82,
    rank: 1,
    reasons: [
      'Backend yığınında güçlü eşleşme: Python, FastAPI, PostgreSQL, Docker.',
      'Ana CV’de doğrulanamayan Redis deneyimi raporlanmadı.',
    ],
    matched_skills: ['Python', 'FastAPI', 'PostgreSQL', 'Docker'],
    gap_skills: ['Redis', 'Kubernetes'],
    provider: 'mock',
    model: 'mock-model',
    created_at: new Date().toISOString(),
    job_title: 'Backend Geliştirici (Python)',
    job_company: 'Nova Teknoloji A.Ş.',
    job_source: 'kariyer.net',
    apply_url: 'https://www.kariyer.net/ilan/demo-kariyer-1001',
  },
  {
    id: 'sel_mock_2',
    job_id: 'job_mock_2',
    verdict: 'review',
    match_score: 74,
    rank: 2,
    reasons: ['React/TypeScript örtüşüyor; test ve süreç yönetimi boşluğu var.'],
    matched_skills: ['React', 'TypeScript', 'Python'],
    gap_skills: ['Agile / Scrum'],
    provider: 'mock',
    model: 'mock-model',
    created_at: new Date().toISOString(),
    job_title: 'Full Stack Yazılım Geliştirici',
    job_company: 'Ege Teknoloji',
    job_source: 'iskur',
    apply_url: 'https://esube.iskur.gov.tr/isara/demo-iskur-2002',
  },
  {
    id: 'sel_mock_3',
    job_id: 'job_mock_3',
    verdict: 'rejected',
    match_score: 12,
    rank: 3,
    reasons: ['İlan ile Ana CV arasında doğrulanabilir ortak yetkinlik yok.'],
    matched_skills: [],
    gap_skills: ['Catia', 'SolidWorks'],
    provider: 'mock',
    model: 'mock-model',
    created_at: new Date().toISOString(),
    job_title: 'Makine Tasarım Mühendisi',
    job_company: 'Anadolu Makine A.Ş.',
    job_source: 'kariyer.net',
    apply_url: 'https://www.kariyer.net/ilan/demo-kariyer-3003',
  },
]

export const MOCK_SCRAPE_RUNS: ScrapeRunView[] = [
  {
    id: 'run_mock_1',
    started_at: new Date().toISOString(),
    finished_at: new Date().toISOString(),
    mode: 'seed',
    sources: ['kariyer.net', 'iskur'],
    query: 'python backend',
    location: '',
    requested: 20,
    fetched: 0,
    inserted: 0,
    duplicates: 0,
    errors: ['Canlı çekim kapalı (SCRAPER_LIVE_ENABLED=false); yalnızca kayıtlı ilanlar işlendi.'],
    status: 'partial',
    trigger: 'manual',
    analyzed: 3,
    selected: 1,
  },
]

export const MOCK_AUTO_COLLECT: AutoCollectStatus = {
  config: {
    enabled: false,
    interval_minutes: 30,
    sources: ['kariyer.net', 'iskur'],
    query: 'python backend',
    limit: 20,
    live: false,
    analyze: true,
    select: true,
    provider: 'auto',
    min_score: 60,
    review_score: 40,
  },
  running: false,
  last_run: MOCK_SCRAPE_RUNS[0],
  next_run_at: '',
  runs: MOCK_SCRAPE_RUNS,
}
