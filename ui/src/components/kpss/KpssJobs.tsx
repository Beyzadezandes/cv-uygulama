import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useSessionState } from '../../hooks/useSessionState'
import { api } from '../../services/api'
import type { KpssCollectResponse, KpssJobsResponse, KpssVerdict, PickDecision } from '../../types'
import { IconExternal, IconEye, IconRefresh, IconSparkles } from '../icons'
import { applyUrlOf, formatDate } from '../jobs/shared'
import { Alert, Badge, EmptyState, Spinner } from '../ui'
import { EvaluationPanel, KpssScore } from './shared'

type Filter = 'all' | KpssVerdict

/** Son çekimden bu kadar dakika geçtiyse sayfa açılınca kamu ilanları kendiliğinden yenilenir. */
const AUTO_COLLECT_MINUTES = 60

interface Props {
  offline: boolean
  onOpenJob: (jobId: string) => void
  onPick: (jobId: string, decision: PickDecision) => Promise<void>
  onGenerate: (jobId: string) => void
  onGoProfile: () => void
  onJobsChanged: () => Promise<void> | void
}

function minutesSince(iso: string): number {
  const time = Date.parse(iso)
  return Number.isNaN(time) ? Infinity : (Date.now() - time) / 60_000
}

function collectMessage(result: KpssCollectResponse): string {
  if (!result.live) return 'Canlı çekim kapalı (.env › SCRAPER_LIVE_ENABLED=true ile açılır); kayıtlı ilanlar gösteriliyor.'
  const parts = [`${result.kpss_found} KPSS ilanı bulundu`, `${result.inserted} yeni`]
  if (result.already_known) parts.push(`${result.already_known} zaten kayıtlı`)
  if (result.detailed) parts.push(`${result.detailed} ilanın ayrıntısı okundu`)
  return parts.join(' · ')
}

/** KPSS Atama · 1 / 2 — KPSS puanı isteyen ilanlar, uygunluk ve gerekçeler. */
export default function KpssJobs({ offline, onOpenJob, onPick, onGenerate, onGoProfile, onJobsChanged }: Props) {
  const [data, setData] = useState<KpssJobsResponse | null>(null)
  const [filter, setFilter] = useSessionState<Filter>('kpss.filter', 'all')
  const [loading, setLoading] = useState(true)
  const [collecting, setCollecting] = useState(false)
  const [collectInfo, setCollectInfo] = useState<KpssCollectResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busyPick, setBusyPick] = useState<string | null>(null)
  const autoTried = useRef(false)

  const load = useCallback(async () => {
    try {
      const response = await api.kpssJobs()
      setData(response)
      setError(null)
      return response
    } catch (err) {
      setError(err instanceof Error ? err.message : 'KPSS ilanları yüklenemedi.')
      return null
    } finally {
      setLoading(false)
    }
  }, [])

  const collect = useCallback(async () => {
    setCollecting(true)
    setError(null)
    try {
      const result = await api.collectKpss()
      setCollectInfo(result)
      await load()
      if (result.inserted) await onJobsChanged()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Kamu ilanları çekilemedi.')
    } finally {
      setCollecting(false)
    }
  }, [load, onJobsChanged])

  // Sayfa açılınca: önce kayıtlı ilanlar, son çekim eskiyse Kariyer Kapısı'ndan otomatik yenileme.
  // Sunucu kaynağın istek aralığına ayrıca uyar; aralık dolmadıysa ağa çıkmaz.
  useEffect(() => {
    if (offline) return
    void load().then((response) => {
      if (!response || autoTried.current) return
      autoTried.current = true
      if (minutesSince(response.last_collect_at) >= AUTO_COLLECT_MINUTES) void collect()
    })
  }, [offline, load, collect])

  const jobs = useMemo(
    () => (data?.jobs ?? []).filter((item) => filter === 'all' || item.evaluation.verdict === filter),
    [data, filter],
  )
  const counts = data?.counts ?? { uygun: 0, kontrol: 0, uygun_degil: 0 }
  const total = counts.uygun + counts.kontrol + counts.uygun_degil

  const togglePick = async (jobId: string, picked: boolean) => {
    setBusyPick(jobId)
    try {
      await onPick(jobId, picked ? '' : 'picked')
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Seçim kaydedilemedi.')
    } finally {
      setBusyPick(null)
    }
  }

  return (
    <div className="page-narrow stack-lg">
      <div className="page-head">
        <div>
          <div className="page-kicker">KPSS Atama · 1 / 2</div>
          <h1 className="page-title">KPSS ilanları</h1>
          <p className="page-desc">
            Yalnızca KPSS (veya EKPSS) puanı isteyen kamu ilanları. Her ilan KPSS bilgileriniz ve Referans Ana
            CV’nizle karşılaştırılır; karşılamadığınız şartlar gerekçesiyle gösterilir.
          </p>
        </div>
        <button className="btn" type="button" disabled={offline || collecting} onClick={() => void collect()}>
          {collecting ? <Spinner /> : <IconRefresh className="btn-icon" />} Kamu ilanlarını yenile
        </button>
      </div>

      <div className="find-stats">
        <div className="find-stat">
          <span className="find-stat-value">{total}</span>
          <span className="find-stat-label">KPSS ilanı</span>
        </div>
        <div className="find-stat accent">
          <span className="find-stat-value">{counts.uygun}</span>
          <span className="find-stat-label">uygunsunuz</span>
        </div>
        <div className="find-stat">
          <span className="find-stat-value">{counts.kontrol}</span>
          <span className="find-stat-label">kontrol edin</span>
        </div>
        <div className="find-stat">
          <span className="find-stat-value">{counts.uygun_degil}</span>
          <span className="find-stat-label">uygun değilsiniz</span>
        </div>
      </div>

      {data && !data.has_scores && (
        <Alert kind="info">
          KPSS puanınızı girmediniz; ilanlar puan şartı dışındaki şartlara göre değerlendiriliyor. Puan girmek
          isteğe bağlıdır.{' '}
          <button className="link-btn" type="button" onClick={onGoProfile}>
            KPSS bilgilerimi gir
          </button>
        </Alert>
      )}
      {data && data.has_scores && data.missing.length > 0 && (
        <p className="small muted" style={{ margin: 0 }}>
          Eksik bilgiler ({data.missing.join(', ')}) ile ilgili şartlar “bilgi eksik” olarak gösterilir.{' '}
          <button className="link-btn" type="button" onClick={onGoProfile}>
            Tamamla
          </button>
        </p>
      )}

      {collecting && (
        <div className="row">
          <Spinner />
          <span className="small muted">Kariyer Kapısı’ndan KPSS isteyen kamu ilanları çekiliyor…</span>
        </div>
      )}
      {collectInfo && !collecting && (
        <div className="kpss-collect-note small muted">
          {collectMessage(collectInfo)}
          {collectInfo.notes.map((note) => (
            <div key={note}>{note}</div>
          ))}
        </div>
      )}
      {collectInfo && collectInfo.live && collectInfo.errors.length > 0 && !collecting && (
        <Alert kind="warning">{collectInfo.errors.join(' · ')}</Alert>
      )}
      {error && <Alert kind="error">{error}</Alert>}

      {total > 0 && (
        <div className="region-bar">
          <div className="segmented" role="tablist" aria-label="Uygunluk">
            {(
              [
                ['all', 'Tümü', total],
                ['uygun', 'Uygun', counts.uygun],
                ['kontrol', 'Kontrol edin', counts.kontrol],
                ['uygun_degil', 'Uygun değil', counts.uygun_degil],
              ] as const
            ).map(([key, label, count]) => (
              <button
                key={key}
                type="button"
                role="tab"
                aria-selected={filter === key}
                className={filter === key ? 'on' : ''}
                onClick={() => setFilter(key)}
              >
                {label} <span className="segmented-count">{count}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      {loading ? (
        <div className="row">
          <Spinner /> <span className="small muted">KPSS ilanları yükleniyor…</span>
        </div>
      ) : jobs.length === 0 ? (
        <div className="card">
          <EmptyState
            message={
              total
                ? 'Bu süzgece uyan KPSS ilanı yok.'
                : 'Kayıtlı KPSS ilanı yok. Kamu ilanlarını yenileyin ya da bir ilan / kadro metnini KPSS bilgilerim sayfasında kontrol edin.'
            }
          >
            {!total && (
              <button className="btn btn-primary" type="button" disabled={offline || collecting} onClick={() => void collect()}>
                Kamu ilanlarını çek
              </button>
            )}
          </EmptyState>
        </div>
      ) : (
        <ul className="kpss-list">
          {jobs.map(({ job, evaluation }) => {
            const applyUrl = applyUrlOf(job)
            const picked = job.pick === 'picked'
            return (
              <li key={job.id} className={`kpss-item is-${evaluation.verdict}`}>
                <div className="kpss-item-score">
                  <KpssScore evaluation={evaluation} />
                </div>
                <div className="kpss-item-main">
                  <button className="picked-title" type="button" onClick={() => onOpenJob(job.id)}>
                    {job.title || 'Başlıksız ilan'}
                  </button>
                  <div className="picked-meta">
                    {job.company || 'Kurum belirtilmemiş'}
                    {job.expires_at && ` · Son başvuru: ${formatDate(job.expires_at)}`}
                    {job.analysis && ` · CV uyumu ${job.analysis.match_score}/100`}
                  </div>
                  <EvaluationPanel evaluation={evaluation} />
                </div>
                <div className="kpss-item-actions">
                  <button
                    className={`btn btn-sm ${picked ? '' : 'btn-primary'}`}
                    type="button"
                    disabled={offline || busyPick === job.id}
                    onClick={() => void togglePick(job.id, picked)}
                  >
                    {busyPick === job.id ? <Spinner /> : picked ? 'Seçildi ✓' : 'Seç'}
                  </button>
                  {picked && (
                    <button className="btn btn-sm" type="button" onClick={() => onGenerate(job.id)}>
                      <IconSparkles className="btn-icon" /> {job.application_id ? 'CV’yi aç' : 'CV üret'}
                    </button>
                  )}
                  <div className="row-tight">
                    <button className="icon-btn sm" type="button" title="İlanı oku" onClick={() => onOpenJob(job.id)}>
                      <IconEye />
                    </button>
                    {applyUrl && (
                      <a className="icon-btn sm" href={applyUrl} target="_blank" rel="noopener noreferrer" title="Kaynağında aç">
                        <IconExternal />
                      </a>
                    )}
                  </div>
                  {job.expiry !== 'active' && <Badge tone="warning">{job.expiry === 'expired' ? 'Süresi geçti' : 'Eski olabilir'}</Badge>}
                </div>
              </li>
            )
          })}
        </ul>
      )}

      <p className="small muted" style={{ margin: 0 }}>
        Kamu ilanları Kariyer Kapısı (T.C. Cumhurbaşkanlığı İK Ofisi) kaynaklıdır. Şartlar ilan metninden otomatik
        okunur; başvurmadan önce ilanın tamamını kurumun sayfasından kontrol edin.
      </p>
    </div>
  )
}
