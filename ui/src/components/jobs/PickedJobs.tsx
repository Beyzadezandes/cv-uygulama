import { useMemo, useState } from 'react'
import { useSessionState } from '../../hooks/useSessionState'
import type { JobPostingView, PickDecision } from '../../types'
import { IconEye, IconExternal, IconSparkles, IconX } from '../icons'
import { EmptyState, ScorePill, Spinner } from '../ui'
import { applyUrlOf, formatDate, ProgressBadge } from './shared'

type Sort = 'score' | 'picked'
type ExpiryFilter = 'all' | 'active' | 'expired'

const EXPIRY_LABEL = { active: 'Aktif', expired: 'Süresi geçti', stale: 'Süresi geçmiş olabilir' } as const

/** İlanın süre durumu rozeti. */
export function ExpiryBadge({ job }: { job: JobPostingView }) {
  const state = job.expiry ?? 'active'
  if (state === 'active' && !job.expires_at) return null
  return (
    <span className={`expiry-badge ${state}`} title={job.expiry_note || undefined}>
      {state === 'active' ? `Son başvuru ${formatDay(job.expires_at)}` : EXPIRY_LABEL[state]}
    </span>
  )
}

function formatDay(iso: string) {
  const [y, m, d] = iso.split('-')
  return y && m && d ? `${d}.${m}.${y}` : iso
}

interface Props {
  jobs: JobPostingView[]
  offline: boolean
  onGenerate: (jobId: string) => void
  onReview: (jobId: string) => void
  onPick: (jobId: string, decision: PickDecision) => Promise<void>
  onStartReview: () => void
  viewedIds?: ReadonlySet<string>
}

/** 3. sayfa — Seçtiğim ilanlar: yalnızca kullanıcının seçtikleri; buradan CV üretilir. */
export default function PickedJobs({ jobs, offline, onGenerate, onReview, onPick, onStartReview, viewedIds }: Props) {
  const [sort, setSort] = useSessionState<Sort>('picked.sort', 'score')
  const [expiryFilter, setExpiryFilter] = useSessionState<ExpiryFilter>('picked.expiry', 'all')
  const [removing, setRemoving] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const allPicked = useMemo(() => jobs.filter((job) => job.pick === 'picked'), [jobs])
  const expiredCount = allPicked.filter((job) => job.expiry && job.expiry !== 'active').length
  const picked = useMemo(() => {
    const list = allPicked.filter((job) =>
      expiryFilter === 'all'
        ? true
        : expiryFilter === 'active'
          ? !job.expiry || job.expiry === 'active'
          : job.expiry === 'expired' || job.expiry === 'stale',
    )
    return list.sort((a, b) =>
      sort === 'score'
        ? (b.analysis?.match_score ?? -1) - (a.analysis?.match_score ?? -1)
        : b.picked_at.localeCompare(a.picked_at),
    )
  }, [allPicked, sort, expiryFilter])
  const withCv = picked.filter((job) => job.application_id).length

  const remove = async (jobId: string) => {
    setRemoving(jobId)
    setError(null)
    try {
      await onPick(jobId, '')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Listeden çıkarılamadı.')
    } finally {
      setRemoving(null)
    }
  }

  return (
    <div className="page-narrow stack-lg">
      <div className="page-head">
        <div>
          <div className="page-kicker">İlanlar · 3 / 3</div>
          <h1 className="page-title">Seçtiğim ilanlar</h1>
          <p className="page-desc">
            İncelerken seçtiğiniz ilanlar. Her biri için ilana özel CV ve kapak yazısı üretebilirsiniz.
          </p>
        </div>
        {picked.length > 0 && (
          <select className="select" value={sort} onChange={(e) => setSort(e.target.value as Sort)} aria-label="Sıralama">
            <option value="score">Uyuma göre</option>
            <option value="picked">Seçilme tarihine göre</option>
          </select>
        )}
      </div>

      {allPicked.length > 0 && (
        <div className="region-bar">
          <div className="segmented" role="tablist" aria-label="Süre durumu">
            {(
              [
                ['all', 'Tümü', allPicked.length],
                ['active', 'Aktif', allPicked.length - expiredCount],
                ['expired', 'Süresi geçmiş', expiredCount],
              ] as const
            ).map(([key, label, count]) => (
              <button
                key={key}
                type="button"
                role="tab"
                aria-selected={expiryFilter === key}
                className={expiryFilter === key ? 'on' : ''}
                onClick={() => setExpiryFilter(key)}
              >
                {label} <span className="segmented-count">{count}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      {allPicked.length > 0 && (
        <div className="picked-summary">
          <span>
            <strong>{allPicked.length}</strong> ilan seçildi
          </span>
          <span>
            <strong>{withCv}</strong> tanesinin CV’si hazır
          </span>
          <span>
            <strong>{picked.length - withCv}</strong> tanesi CV bekliyor
          </span>
          {expiredCount > 0 && (
            <span className="expired-sum">
              <strong>{expiredCount}</strong> tanesinin süresi geçmiş olabilir
            </span>
          )}
        </div>
      )}

      {error && <div className="alert alert-error">{error}</div>}

      {allPicked.length > 0 && picked.length === 0 ? (
        <div className="card">
          <EmptyState message="Bu süzgece uyan seçili ilan yok." />
        </div>
      ) : picked.length === 0 ? (
        <div className="card">
          <EmptyState message="Henüz ilan seçmediniz. İncele & seç sayfasında beğendiğiniz ilanlarda Seç düğmesine basın.">
            <button className="btn btn-primary" type="button" onClick={onStartReview}>
              İncelemeye başla
            </button>
          </EmptyState>
        </div>
      ) : (
        <ul className="picked-list">
          {picked.map((job) => {
            const applyUrl = applyUrlOf(job)
            return (
              <li
                key={job.id}
                className={`picked-row${viewedIds?.has(job.id) ? ' is-viewed' : ''}${job.expiry === 'expired' ? ' is-expired' : ''}`}
              >
                <div className="picked-score">
                  {job.analysis ? <ScorePill score={job.analysis.match_score} /> : <span className="small muted">Puan yok</span>}
                </div>
                <div className="picked-main">
                  <button className="picked-title" type="button" onClick={() => onReview(job.id)}>
                    {job.title || 'Başlıksız ilan'}
                  </button>
                  <div className="picked-meta">
                    {job.company || 'Şirket belirtilmemiş'} · {job.location || 'Konum yok'} · {job.source}
                    {job.picked_at && ` · ${formatDate(job.picked_at)} tarihinde seçildi`}
                  </div>
                  {job.analysis?.fit_summary && <p className="picked-summary-text">{job.analysis.fit_summary}</p>}
                  <div className="row-tight">
                    <ProgressBadge job={job} />
                    <ExpiryBadge job={job} />
                  </div>
                  {job.expiry !== 'active' && job.expiry_note && <p className="small expiry-note">{job.expiry_note}</p>}
                </div>
                <div className="picked-actions">
                  <button
                    className={`btn btn-sm ${job.application_id ? '' : 'btn-primary'}`}
                    type="button"
                    onClick={() => onGenerate(job.id)}
                  >
                    <IconSparkles className="btn-icon" /> {job.application_id ? 'CV’yi aç' : 'CV üret'}
                  </button>
                  <div className="row-tight">
                    <button className="icon-btn sm" type="button" title="İlanı oku" onClick={() => onReview(job.id)}>
                      <IconEye />
                    </button>
                    {applyUrl && (
                      <a
                        className="icon-btn sm"
                        href={applyUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        title="Kaynağında aç"
                      >
                        <IconExternal />
                      </a>
                    )}
                    <button
                      className="icon-btn sm"
                      type="button"
                      title="Listeden çıkar"
                      disabled={offline || removing === job.id}
                      onClick={() => void remove(job.id)}
                    >
                      {removing === job.id ? <Spinner /> : <IconX />}
                    </button>
                  </div>
                </div>
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
