import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { api } from '../services/api'
import { Badge, ScorePill } from './ui'
import OverviewHero from './OverviewHero'
import {
  IconAlert,
  IconBolt,
  IconBriefcase,
  IconCheckCircle,
  IconRefresh,
  IconSend,
  IconSparkles,
  IconStar,
  IconTrend,
} from './icons'
import type { ApplicationView, BaseCV, JobPostingView, ScrapeRunView } from '../types'

interface Props {
  baseCv: BaseCV
  applications: ApplicationView[]
  offline: boolean
  refreshKey: number
  onOpenJob: (jobId: string) => void
  onNavigate: (section: 'review' | 'automation' | 'approval' | 'basecv' | 'cvs' | 'admin') => void
  onReplayIntro: () => void
  /** Daha önce açılmış ilanlar soluk görünür. */
  viewedIds?: ReadonlySet<string>
  /** Canlı kayıt geçmişi (toplama turları) yalnızca yönetici modunda görünür. */
  adminMode?: boolean
}

/** "Yeni gelen" sayılan ilanlar: son 3 gün. */
const NEW_WINDOW_MS = 3 * 86_400_000

const MIN_DAYS = 7
const MAX_DAYS = 30
const DAY_MS = 86_400_000

function dayKey(date: Date): string {
  return `${date.getFullYear()}-${date.getMonth()}-${date.getDate()}`
}

function relativeTime(iso: string): string {
  const time = Date.parse(iso)
  if (Number.isNaN(time)) return ''
  const diff = Math.max(0, Date.now() - time)
  const minutes = Math.round(diff / 60_000)
  if (minutes < 1) return 'az önce'
  if (minutes < 60) return `${minutes} dk önce`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `${hours} sa önce`
  return `${Math.round(hours / 24)} gün önce`
}

function seconds(run: ScrapeRunView): number | null {
  const start = Date.parse(run.started_at)
  const end = Date.parse(run.finished_at)
  if (Number.isNaN(start) || Number.isNaN(end) || end < start) return null
  return Math.round((end - start) / 1000)
}

/** Basit, bağımlılıksız alan grafiği. */
function AreaChart({
  labels,
  series,
}: {
  labels: string[]
  series: { name: string; color: string; values: number[]; fill?: boolean }[]
}) {
  const [hover, setHover] = useState<number | null>(null)
  const width = 720
  const height = 260
  const pad = { top: 12, right: 12, bottom: 26, left: 34 }
  const max = Math.max(4, ...series.flatMap((s) => s.values))
  const niceMax = Math.ceil(max / 4) * 4
  const innerW = width - pad.left - pad.right
  const innerH = height - pad.top - pad.bottom
  const x = (i: number) => pad.left + (labels.length <= 1 ? 0 : (i / (labels.length - 1)) * innerW)
  const y = (v: number) => pad.top + innerH - (v / niceMax) * innerH

  const path = (values: number[]) => {
    // Yumuşak eğri (Catmull-Rom → Bezier)
    const pts = values.map((v, i) => [x(i), y(v)] as const)
    if (pts.length === 0) return ''
    let d = `M${pts[0][0]},${pts[0][1]}`
    for (let i = 0; i < pts.length - 1; i++) {
      const p0 = pts[i - 1] ?? pts[i]
      const p1 = pts[i]
      const p2 = pts[i + 1]
      const p3 = pts[i + 2] ?? p2
      const c1x = p1[0] + (p2[0] - p0[0]) / 6
      const c1y = p1[1] + (p2[1] - p0[1]) / 6
      const c2x = p2[0] - (p3[0] - p1[0]) / 6
      const c2y = p2[1] - (p3[1] - p1[1]) / 6
      d += ` C${c1x},${Math.min(c1y, pad.top + innerH)} ${c2x},${Math.min(c2y, pad.top + innerH)} ${p2[0]},${p2[1]}`
    }
    return d
  }

  const ticks = [0, 1, 2, 3, 4].map((i) => (niceMax / 4) * i)

  return (
    <div>
      <svg
        className="chart"
        viewBox={`0 0 ${width} ${height}`}
        preserveAspectRatio="none"
        role="img"
        aria-label="Günlük ilan grafiği"
        onMouseLeave={() => setHover(null)}
        onMouseMove={(event) => {
          const rect = event.currentTarget.getBoundingClientRect()
          const relative = ((event.clientX - rect.left) / rect.width) * width
          const index = Math.round(((relative - pad.left) / innerW) * (labels.length - 1))
          setHover(Math.max(0, Math.min(labels.length - 1, index)))
        }}
      >
        <defs>
          {series.map((s, i) => (
            <linearGradient key={s.name} id={`area-${i}`} x1="0" x2="0" y1="0" y2="1">
              <stop offset="0%" stopColor={s.color} stopOpacity={0.45} />
              <stop offset="100%" stopColor={s.color} stopOpacity={0} />
            </linearGradient>
          ))}
        </defs>
        {ticks.map((tick) => (
          <g key={tick}>
            <line className="grid-line" x1={pad.left} x2={width - pad.right} y1={y(tick)} y2={y(tick)} />
            <text className="axis" x={pad.left - 8} y={y(tick) + 4} textAnchor="end">
              {tick}
            </text>
          </g>
        ))}
        {labels.map((label, i) =>
          i % 2 === 0 || i === labels.length - 1 ? (
            <text key={label + i} className="axis" x={x(i)} y={height - 6} textAnchor="middle">
              {label}
            </text>
          ) : null,
        )}
        {series.map((s, i) => {
          const line = path(s.values)
          return (
            <g key={s.name}>
              {s.fill && (
                <path
                  d={`${line} L${x(s.values.length - 1)},${pad.top + innerH} L${x(0)},${pad.top + innerH} Z`}
                  fill={`url(#area-${i})`}
                />
              )}
              <path d={line} fill="none" stroke={s.color} strokeWidth={2.2} vectorEffect="non-scaling-stroke" />
            </g>
          )
        })}
        {hover !== null && (
          <g>
            <line
              x1={x(hover)}
              x2={x(hover)}
              y1={pad.top}
              y2={pad.top + innerH}
              stroke="var(--border-strong)"
              vectorEffect="non-scaling-stroke"
            />
            {series.map((s) => (
              <circle key={s.name} cx={x(hover)} cy={y(s.values[hover])} r={4} fill={s.color} />
            ))}
          </g>
        )}
      </svg>
      <div className="chart-tip">
        {hover !== null
          ? `${labels[hover]} · ` + series.map((s) => `${s.name}: ${s.values[hover]}`).join(' · ')
          : 'Günlere göre değerleri görmek için grafiğin üzerine gelin.'}
      </div>
    </div>
  )
}

function Sparkline({ values, color }: { values: number[]; color: string }) {
  if (values.length < 2) return <div className="spark" />
  const max = Math.max(1, ...values)
  const pts = values.map((v, i) => `${(i / (values.length - 1)) * 100},${30 - (v / max) * 26}`)
  return (
    <svg className="spark" viewBox="0 0 100 32" preserveAspectRatio="none" aria-hidden="true">
      <polygon points={`0,32 ${pts.join(' ')} 100,32`} fill={color} opacity={0.15} />
      <polyline points={pts.join(' ')} fill="none" stroke={color} strokeWidth={1.8} vectorEffect="non-scaling-stroke" />
    </svg>
  )
}

export default function Dashboard({ baseCv, applications, offline, refreshKey, onOpenJob, onNavigate, onReplayIntro, viewedIds, adminMode = false }: Props) {
  const [jobs, setJobs] = useState<JobPostingView[] | null>(null)
  const [pdfCount, setPdfCount] = useState(0)
  const [runs, setRuns] = useState<ScrapeRunView[]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    Promise.all([
      api.listJobs({ limit: 500 }),
      adminMode ? api.autoCollectRuns(30).catch(() => [] as ScrapeRunView[]) : Promise.resolve([] as ScrapeRunView[]),
      api.listGeneratedCvs().catch(() => []),
    ])
      .then(([jobList, runList, cvList]) => {
        if (cancelled) return
        setJobs(jobList)
        setRuns(runList)
        setPdfCount(cvList.filter((cv) => cv.status !== 'failed').length)
        setError(null)
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Veriler yüklenemedi.')
      })
    return () => {
      cancelled = true
    }
  }, [refreshKey, adminMode])

  const stats = useMemo(() => {
    const list = jobs ?? []
    const weekAgo = Date.now() - 7 * DAY_MS
    const analyzed = list.filter((j) => j.analysis)
    const avg = analyzed.length
      ? Math.round(analyzed.reduce((sum, j) => sum + (j.analysis?.match_score ?? 0), 0) / analyzed.length)
      : null
    return {
      total: list.length,
      newThisWeek: list.filter((j) => Date.parse(j.created_at) >= weekAgo).length,
      selected: list.filter((j) => j.selection?.verdict === 'selected').length,
      review: list.filter((j) => j.selection?.verdict === 'review').length,
      analyzed: analyzed.length,
      avg,
      approved: applications.filter((a) => a.approval_status === 'approved').length,
      selectedAvg: (() => {
        const chosen = list.filter((j) => j.selection?.verdict === 'selected')
        return chosen.length
          ? Math.round(chosen.reduce((sum, j) => sum + (j.selection?.match_score ?? 0), 0) / chosen.length)
          : null
      })(),
    }
  }, [jobs, applications])

  const chart = useMemo(() => {
    const today = new Date()
    today.setHours(0, 0, 0, 0)
    // Aralık verinin başladığı güne göre: en az 7, en çok 30 gün.
    const earliest = Math.min(
      today.getTime(),
      ...(jobs ?? []).map((j) => Date.parse(j.created_at)).filter((t) => !Number.isNaN(t)),
    )
    const span = Math.max(MIN_DAYS, Math.min(MAX_DAYS, Math.ceil((today.getTime() - earliest) / DAY_MS) + 2))
    const days = Array.from({ length: span }, (_, i) => new Date(today.getTime() - (span - 1 - i) * DAY_MS))
    const index = new Map(days.map((d, i) => [dayKey(d), i]))
    const added = new Array(span).fill(0)
    const suitable = new Array(span).fill(0)
    for (const job of jobs ?? []) {
      const created = Date.parse(job.created_at)
      if (!Number.isNaN(created)) {
        const i = index.get(dayKey(new Date(created)))
        if (i !== undefined) added[i] += 1
      }
      if (job.selection && job.selection.verdict !== 'rejected') {
        const at = Date.parse(job.selection.created_at)
        const i = Number.isNaN(at) ? undefined : index.get(dayKey(new Date(at)))
        if (i !== undefined) suitable[i] += 1
      }
    }
    const labels = days.map((d) => d.toLocaleDateString('tr-TR', { day: '2-digit', month: 'short' }))
    return { labels, added, suitable, span }
  }, [jobs])

  const recentRuns = useMemo(() => [...runs].sort((a, b) => b.started_at.localeCompare(a.started_at)), [runs])
  const lastRun = recentRuns[0]
  const sparkRuns = [...recentRuns].slice(0, 12).reverse()

  // Yeni gelen ilanlar: uyum puanına göre yüksekten düşüğe (puanı olmayanlar en sonda).
  const newJobs = useMemo(() => {
    const since = Date.now() - NEW_WINDOW_MS
    return (jobs ?? [])
      .filter((j) => Date.parse(j.created_at) >= since)
      .sort(
        (a, b) =>
          (b.analysis?.match_score ?? -1) - (a.analysis?.match_score ?? -1) || b.created_at.localeCompare(a.created_at),
      )
  }, [jobs])

  const topJobs = useMemo(
    () =>
      (jobs ?? [])
        .filter((j) => j.selection && j.selection.verdict !== 'rejected')
        .sort((a, b) => (b.selection?.match_score ?? 0) - (a.selection?.match_score ?? 0))
        .slice(0, 5),
    [jobs],
  )

  const events = useMemo(() => {
    type Event = {
      id: string
      at: string
      tone: string
      icon: ReactNode
      title: string
      text: string
      go: () => void
      action: string
    }
    const items: Event[] = []
    // Yeni ilan getirmeyen sıradan turlar akışı doldurmasın: yalnızca en sonuncusu,
    // yeni ilan/uygun ilan getirenler ve hatalı turlar gösterilir.
    const notable = recentRuns.filter(
      (run, i) => i === 0 || run.inserted > 0 || run.selected > 0 || run.status === 'failed',
    )
    for (const run of notable.slice(0, 4)) {
      const failed = run.status === 'failed'
      items.push({
        id: `run-${run.id}`,
        at: run.finished_at || run.started_at,
        tone: failed ? 'tone-danger' : run.selected > 0 ? 'tone-success' : 'tone-accent',
        icon: failed ? <IconAlert /> : <IconRefresh />,
        title: failed ? 'Toplama turu başarısız' : 'Toplama turu tamamlandı',
        text: failed
          ? run.errors[0] ?? 'Kaynaklara ulaşılamadı.'
          : `${run.inserted} yeni ilan · ${run.selected} uygun bulundu · ${run.duplicates} tekrar`,
        go: () => onNavigate('admin'),
        action: 'Canlı kayıt geçmişini aç',
      })
    }
    for (const app of applications.slice(0, 8)) {
      const approved = app.approval_status === 'approved'
      items.push({
        id: `app-${app.id}`,
        at: app.updated_at || app.created_at,
        tone: approved ? 'tone-success' : 'tone-accent',
        icon: approved ? <IconCheckCircle /> : <IconSparkles />,
        title: approved ? 'Başvuru onaylandı' : 'İlana özel CV hazırlandı',
        text: `${app.job_title}${app.job_company ? ` · ${app.job_company}` : ''}`,
        go: () => onNavigate(approved ? 'cvs' : 'approval'),
        action: approved ? 'Üretilen CV’leri aç' : 'Onay ekranında incele',
      })
    }
    return items.sort((a, b) => b.at.localeCompare(a.at)).slice(0, 6)
  }, [recentRuns, applications, onNavigate])

  const firstName = baseCv.full_name.trim().split(/\s+/)[0]
  const loading = jobs === null && !error

  return (
    <div className="dash">
      <OverviewHero
        cvState={
          baseCv.full_name || baseCv.experience.length || baseCv.raw_text ? (baseCv.is_demo ? 'demo' : 'own') : 'none'
        }
        matched={stats.selected}
        matchAvg={stats.selectedAvg}
        pdfCount={pdfCount}
        loading={loading}
        firstName={firstName}
        onNavigate={onNavigate}
        onReplayIntro={onReplayIntro}
      />
      {lastRun && (
        <p className="small muted dash-lastrun">
          Son toplama: {relativeTime(lastRun.finished_at || lastRun.started_at)}
        </p>
      )}

      {error && !offline && <div className="alert alert-error">{error}</div>}

      <div className="stat-grid">
        {[
          {
            icon: <IconBriefcase />,
            tone: 'pink',
            label: 'Toplam ilan',
            value: jobs && jobs.length >= 500 ? '500+' : String(stats.total),
            delta: `+${stats.newThisWeek} bu hafta`,
            up: stats.newThisWeek > 0,
          },
          {
            icon: <IconStar />,
            tone: 'violet',
            label: 'CV’ye uygun (seçildi)',
            value: String(stats.selected),
            delta: `${stats.review} incelemede`,
            up: stats.selected > 0,
          },
          {
            icon: <IconTrend />,
            tone: 'blue',
            label: 'Ortalama uyum puanı',
            value: stats.avg === null ? '—' : `%${stats.avg}`,
            delta: `${stats.analyzed} analiz`,
            up: false,
          },
          {
            icon: <IconSend />,
            tone: 'fuchsia',
            label: 'Hazırlanan başvuru',
            value: String(applications.length),
            delta: `${stats.approved} onaylı`,
            up: stats.approved > 0,
          },
        ].map((card) => (
          <section key={card.label} className="card stat">
            <div className={`stat-icon ${card.tone}`}>{card.icon}</div>
            <div>
              <div className="stat-label">{card.label}</div>
              <div className="stat-value-row" style={{ marginTop: 6 }}>
                {loading ? (
                  <div className="skeleton" style={{ width: 70, height: 26 }} />
                ) : (
                  <span className="stat-value">{card.value}</span>
                )}
                <span className={`delta ${card.up ? 'up' : ''}`}>{card.delta}</span>
              </div>
            </div>
          </section>
        ))}
      </div>

      <div className="dash-main">
        <div className="dash-left">
          <section className="card">
            <header className="card-head">
              <div>
                <h2 className="card-title">İlan akışı</h2>
                <p className="card-sub">Son {chart.span} gün · günlük yeni ilan ve CV&apos;ye uygun bulunan ilan sayısı</p>
              </div>
              <div className="legend">
                <span>
                  <i style={{ background: 'var(--brand-peach)' }} /> Yeni ilan
                </span>
                <span>
                  <i style={{ background: 'var(--brand-aqua)' }} /> Uygun bulunan
                </span>
              </div>
            </header>
            <div className="card-body">
              {loading ? (
                <div className="skeleton" style={{ height: 260 }} />
              ) : (
                <AreaChart
                  labels={chart.labels}
                  series={[
                    { name: 'Yeni ilan', color: '#e59379', values: chart.added, fill: true },
                    { name: 'Uygun bulunan', color: '#62b5b8', values: chart.suitable, fill: true },
                  ]}
                />
              )}
            </div>
          </section>

          {adminMode && (
          <div className="mini-grid">
            <section className="card mini">
              <div className="stat-value-row">
                <span className="stat-label">Son turda çekilen</span>
                {lastRun && <span className="delta">{lastRun.inserted} yeni</span>}
              </div>
              <span className="stat-value">{lastRun ? lastRun.fetched : '—'}</span>
              <Sparkline values={sparkRuns.map((r) => r.fetched)} color="#e59379" />
            </section>
            <section className="card mini">
              <div className="stat-value-row">
                <span className="stat-label">Analiz kapsamı</span>
                <span className="delta">{stats.analyzed}/{stats.total}</span>
              </div>
              <span className="stat-value">
                {stats.total ? `%${Math.round((stats.analyzed / stats.total) * 100)}` : '—'}
              </span>
              <Sparkline values={sparkRuns.map((r) => r.analyzed)} color="#62b5b8" />
            </section>
            <section className="card mini">
              <div className="stat-value-row">
                <span className="stat-label">Tur süresi</span>
                {lastRun && <span className="delta">{lastRun.trigger === 'auto' ? 'otomatik' : 'elle'}</span>}
              </div>
              <span className="stat-value">
                {lastRun && seconds(lastRun) !== null ? `${seconds(lastRun)} sn` : '—'}
              </span>
              <Sparkline values={sparkRuns.map((r) => seconds(r) ?? 0)} color="#8591c8" />
            </section>
          </div>
          )}

          <section className="card new-jobs">
            <header className="card-head">
              <div>
                <h2 className="card-title">
                  Yeni gelen ilanlar {newJobs.length > 0 && <span className="new-jobs-count">{newJobs.length}</span>}
                </h2>
                <p className="card-sub">Son 3 gün · uyum puanına göre yüksekten düşüğe</p>
              </div>
              <button className="btn btn-sm btn-ghost" type="button" onClick={() => onNavigate('review')}>
                İncele &amp; seç
              </button>
            </header>
            <div className="card-body" style={{ paddingTop: 4, paddingBottom: 4 }}>
              {loading ? (
                <div className="skeleton" style={{ height: 120, margin: '12px 0' }} />
              ) : newJobs.length === 0 ? (
                <div className="empty">Son 3 günde yeni ilan gelmedi.</div>
              ) : (
                newJobs.slice(0, 8).map((job, i) => (
                  <div
                    key={job.id}
                    className={`recent-row${viewedIds?.has(job.id) ? ' is-viewed' : ''}`}
                    role="button"
                    tabIndex={0}
                    onClick={() => onOpenJob(job.id)}
                    onKeyDown={(e) => e.key === 'Enter' && onOpenJob(job.id)}
                  >
                    <div style={{ minWidth: 0 }}>
                      <h3 className="job-title truncate">
                        <span className="new-jobs-rank">{i + 1}</span>
                        {job.title || 'Başlıksız ilan'}
                      </h3>
                      <div className="job-meta truncate">
                        {[job.company, job.location, job.source, relativeTime(job.created_at)].filter(Boolean).join(' · ')}
                      </div>
                    </div>
                    <div className="row-tight">
                      {!viewedIds?.has(job.id) && <Badge tone="accent">Yeni</Badge>}
                      {job.analysis ? (
                        <ScorePill score={job.analysis.match_score} />
                      ) : (
                        <span className="muted small">puanlanmadı</span>
                      )}
                    </div>
                  </div>
                ))
              )}
              {newJobs.length > 8 && (
                <div className="muted small" style={{ padding: '8px 0' }}>
                  +{newJobs.length - 8} ilan daha · tümü “İncele &amp; seç”te
                </div>
              )}
            </div>
          </section>

          <section className="card">
            <header className="card-head">
              <div>
                <h2 className="card-title">En uygun fırsatlar</h2>
                <p className="card-sub">Seçilen ve incelemedeki ilanlar, uyum puanına göre</p>
              </div>
              <button className="btn btn-sm btn-ghost" type="button" onClick={() => onNavigate('review')}>
                Tüm ilanlar
              </button>
            </header>
            <div className="card-body" style={{ paddingTop: 4, paddingBottom: 4 }}>
              {loading ? (
                <div className="skeleton" style={{ height: 120, margin: '12px 0' }} />
              ) : topJobs.length === 0 ? (
                <div className="empty">
                  Henüz CV&apos;nize uygun bulunan ilan yok. Otomatik toplama yeni ilanları getirdikçe burada görünür.
                </div>
              ) : (
                topJobs.map((job) => (
                  <div
                    key={job.id}
                    className={`recent-row${viewedIds?.has(job.id) ? ' is-viewed' : ''}`}
                    role="button"
                    tabIndex={0}
                    onClick={() => onOpenJob(job.id)}
                    onKeyDown={(e) => e.key === 'Enter' && onOpenJob(job.id)}
                  >
                    <div style={{ minWidth: 0 }}>
                      <h3 className="job-title truncate">{job.title || 'Başlıksız ilan'}</h3>
                      <div className="job-meta truncate">
                        {[job.company, job.location, job.source].filter(Boolean).join(' · ')}
                      </div>
                    </div>
                    <div className="row-tight">
                      <Badge tone={job.selection?.verdict === 'selected' ? 'success' : 'accent'}>
                        {job.selection?.verdict === 'selected' ? 'Seçildi' : 'İnceleme'}
                      </Badge>
                      {job.analysis && <ScorePill score={job.analysis.match_score} />}
                    </div>
                  </div>
                ))
              )}
            </div>
          </section>
        </div>

        <section className="card">
          <header className="card-head">
            <div className="row-tight">
              <div className="stat-icon violet" style={{ width: 30, height: 30, borderRadius: 9 }}>
                <IconBolt />
              </div>
              <div>
                <h2 className="card-title">Etkinlikler</h2>
                <p className="card-sub" style={{ margin: 0 }}>
                  {adminMode ? 'Son toplama turları ve başvurular' : 'Başvurularınız ve hazırlanan CV’ler'}
                </p>
              </div>
            </div>
          </header>
          <div className="card-body">
            {events.length === 0 ? (
              <div className="empty">Henüz etkinlik yok.</div>
            ) : (
              <div className="feed">
                {events.map((event) => (
                  <div
                    key={event.id}
                    className={`feed-item is-link ${event.tone}`}
                    role="button"
                    tabIndex={0}
                    title={event.action}
                    aria-label={`${event.title}: ${event.text}. ${event.action}`}
                    onClick={event.go}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault()
                        event.go()
                      }
                    }}
                  >
                    <div className="feed-icon">{event.icon}</div>
                    <div style={{ minWidth: 0 }}>
                      <div className="feed-title">{event.title}</div>
                      <div className="feed-text">{event.text}</div>
                      <div className="feed-time">
                        {relativeTime(event.at)} <span className="feed-go">· {event.action} →</span>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
            <button
              className="btn btn-block"
              type="button"
              style={{ marginTop: 14 }}
              onClick={() => onNavigate(adminMode ? 'admin' : 'approval')}
            >
              {adminMode ? 'Canlı kayıt geçmişi' : 'Tüm başvurularım'}
            </button>
          </div>
        </section>
      </div>
    </div>
  )
}
