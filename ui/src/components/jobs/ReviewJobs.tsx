import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useSessionState } from '../../hooks/useSessionState'
import type { JobPostingView, PickDecision } from '../../types'
import { IconCheck, IconChevronLeft, IconChevronRight, IconSearch, IconSparkles, IconX } from '../icons'
import { EmptyState, Spinner } from '../ui'
import { JobReader } from './shared'

type Queue = 'todo' | 'picked' | 'passed' | 'all'
type Sort = 'score' | 'newest'

const QUEUE_LABELS: Record<Queue, string> = {
  todo: 'İncelenmemiş',
  picked: 'Seçtiklerim',
  passed: 'Geçtiklerim',
  all: 'Tümü',
}

interface Props {
  jobs: JobPostingView[]
  /** Adres çubuğundaki ilan (#/review/<id>); yoksa sıradaki ilk ilan gösterilir. */
  currentId: string | null
  offline: boolean
  viewedIds: ReadonlySet<string>
  /** Üst çubuktaki aramadan gelen terim. */
  externalQuery: string
  /** İlanı açar. `replace`: geçmişe yeni adım eklemeden (ilk açılış). */
  onOpen: (jobId: string, replace?: boolean) => void
  onPick: (jobId: string, decision: PickDecision) => Promise<void>
  onGenerate: (jobId: string) => void
  onFind: () => void
}

function isTyping(target: EventTarget | null): boolean {
  const el = target as HTMLElement | null
  return !!el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.tagName === 'SELECT' || el.isContentEditable)
}

/** 2. sayfa — İncele & seç: ilanlar tek tek, büyük ve okunaklı; her birinde Seç / Geç. */
export default function ReviewJobs({
  jobs,
  currentId,
  offline,
  viewedIds,
  externalQuery,
  onOpen,
  onPick,
  onGenerate,
  onFind,
}: Props) {
  const [queue, setQueue] = useSessionState<Queue>('review.queue', 'todo')
  const [sort, setSort] = useSessionState<Sort>('review.sort', 'score')
  const [query, setQuery] = useSessionState('review.query', '')
  const [minScore, setMinScore] = useSessionState('review.minScore', 0)
  const [busy, setBusy] = useState<PickDecision | null>(null)
  const [error, setError] = useState<string | null>(null)
  const readerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (externalQuery) setQuery(externalQuery)
  }, [externalQuery, setQuery])

  const counts = useMemo(
    () => ({
      todo: jobs.filter((job) => !job.pick).length,
      picked: jobs.filter((job) => job.pick === 'picked').length,
      passed: jobs.filter((job) => job.pick === 'passed').length,
      all: jobs.length,
    }),
    [jobs],
  )

  const list = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase('tr')
    const filtered = jobs.filter((job) => {
      if (queue === 'todo' && job.pick) return false
      if (queue === 'picked' && job.pick !== 'picked') return false
      if (queue === 'passed' && job.pick !== 'passed') return false
      if (minScore > 0 && (job.analysis?.match_score ?? 0) < minScore) return false
      if (needle) {
        const hay = `${job.title} ${job.company} ${job.location} ${job.description}`.toLocaleLowerCase('tr')
        if (!hay.includes(needle)) return false
      }
      return true
    })
    return filtered.sort((a, b) =>
      sort === 'score'
        ? (b.analysis?.match_score ?? -1) - (a.analysis?.match_score ?? -1)
        : b.created_at.localeCompare(a.created_at),
    )
  }, [jobs, queue, sort, query, minScore])

  // Gösterilen ilan: adresteki ilan (listede olmasa da, ör. Seçtiklerim'den açıldıysa) ya da sıradaki ilk ilan.
  const current = useMemo(
    () => (currentId ? jobs.find((job) => job.id === currentId) ?? null : null) ?? list[0] ?? null,
    [currentId, jobs, list],
  )
  const index = current ? list.findIndex((job) => job.id === current.id) : -1

  // Adreste ilan yoksa ilk ilan adrese yazılır (geçmişe yeni adım eklenmez).
  useEffect(() => {
    if (!currentId && current) onOpen(current.id, true)
  }, [currentId, current, onOpen])

  useEffect(() => {
    readerRef.current?.scrollTo({ top: 0 })
  }, [current?.id])

  const go = useCallback(
    (delta: number) => {
      if (!list.length) return
      const base = index < 0 ? 0 : index + delta
      const target = list[Math.min(Math.max(base, 0), list.length - 1)]
      if (target && target.id !== current?.id) onOpen(target.id)
    },
    [list, index, current, onOpen],
  )

  const decide = useCallback(
    async (decision: PickDecision) => {
      if (!current || busy) return
      const next = current.pick === decision ? '' : decision // aynı düğmeye tekrar basmak geri alır
      // Karar sonrası sıradaki ilana geçilir (karar geri alınıyorsa yerinde kalınır).
      const following = next ? list[index + 1] ?? (queue === 'todo' || queue === 'all' ? null : list[index - 1]) : null
      setBusy(decision)
      setError(null)
      try {
        await onPick(current.id, next)
        if (following && following.id !== current.id) onOpen(following.id)
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Karar kaydedilemedi.')
      } finally {
        setBusy(null)
      }
    },
    [current, busy, list, index, queue, onPick, onOpen],
  )

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (isTyping(event.target) || event.metaKey || event.ctrlKey || event.altKey) return
      if (event.key === 'ArrowRight' || event.key === 'j') go(1)
      else if (event.key === 'ArrowLeft' || event.key === 'k') go(-1)
      else if (event.key === 's' || event.key === 'S') void decide('picked')
      else if (event.key === 'g' || event.key === 'G') void decide('passed')
      else return
      event.preventDefault()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [go, decide])

  return (
    <div className="review">
      <div className="page-head">
        <div>
          <div className="page-kicker">İlanlar · 2 / 3</div>
          <h1 className="page-title">İncele &amp; seç</h1>
          <p className="page-desc">
            İlanları tek tek okuyun. Beğendiğinizi <strong>Seç</strong>, ilgilenmediğinizi <strong>Geç</strong>. Kısayollar:
            <kbd>←</kbd> <kbd>→</kbd> gezin, <kbd>S</kbd> seç, <kbd>G</kbd> geç.
          </p>
        </div>
      </div>

      <div className="review-toolbar">
        <div className="segmented" role="tablist" aria-label="Hangi ilanlar">
          {(Object.keys(QUEUE_LABELS) as Queue[]).map((key) => (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={queue === key}
              className={queue === key ? 'on' : ''}
              onClick={() => setQueue(key)}
            >
              {QUEUE_LABELS[key]} <span className="segmented-count">{counts[key]}</span>
            </button>
          ))}
        </div>
        <div className="input-icon review-search">
          <IconSearch />
          <input
            className="input"
            value={query}
            placeholder="Bu listede ara"
            aria-label="İlanlarda ara"
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <select className="select" value={sort} onChange={(e) => setSort(e.target.value as Sort)} aria-label="Sıralama">
          <option value="score">Uyuma göre</option>
          <option value="newest">En yeni</option>
        </select>
        <select
          className="select"
          value={minScore}
          onChange={(e) => setMinScore(Number(e.target.value))}
          aria-label="En düşük uyum"
        >
          <option value={0}>Her puan</option>
          <option value={50}>50 ve üstü</option>
          <option value={65}>65 ve üstü</option>
          <option value={80}>80 ve üstü</option>
        </select>
      </div>

      {jobs.length === 0 ? (
        <EmptyState message="Henüz ilan yok. Önce İlan bul sayfasından ilan çekin.">
          <button className="btn btn-primary" type="button" onClick={onFind}>
            İlan bul
          </button>
        </EmptyState>
      ) : (
        <div className="review-layout">
          <aside className="review-list" aria-label="İlan sırası">
            <div className="review-list-head small muted">
              {list.length} ilan{index >= 0 ? ` · ${index + 1}. sırada` : ''}
            </div>
            {list.length === 0 ? (
              <p className="small muted review-list-empty">
                {queue === 'todo' ? 'İncelenmemiş ilan kalmadı. 🎉' : 'Bu filtreye uyan ilan yok.'}
              </p>
            ) : (
              <ol>
                {list.map((job) => (
                  <li key={job.id}>
                    <button
                      type="button"
                      className={`review-item ${job.id === current?.id ? 'active' : ''} ${
                        viewedIds.has(job.id) && job.id !== current?.id ? 'viewed' : ''
                      }`}
                      aria-current={job.id === current?.id ? 'true' : undefined}
                      onClick={() => onOpen(job.id)}
                    >
                      <span className={`review-item-score ${job.analysis ? '' : 'none'}`}>
                        {job.analysis ? job.analysis.match_score : '–'}
                      </span>
                      <span className="review-item-text">
                        <span className="review-item-title">{job.title || 'Başlıksız ilan'}</span>
                        <span className="review-item-sub">
                          {job.company || 'Şirket yok'} · {job.location || 'Konum yok'}
                        </span>
                      </span>
                      {job.pick === 'picked' && <IconCheck className="review-item-mark picked" />}
                      {job.pick === 'passed' && <IconX className="review-item-mark" />}
                    </button>
                  </li>
                ))}
              </ol>
            )}
          </aside>

          <section className="review-main">
            {current ? (
              <>
                <div className="review-reader" ref={readerRef}>
                  <JobReader job={current} />
                </div>
                {error && <div className="alert alert-error">{error}</div>}
                <div className="review-actions" role="toolbar" aria-label="İlan kararı">
                  <button
                    className="btn btn-ghost"
                    type="button"
                    onClick={() => go(-1)}
                    disabled={index <= 0}
                    title="Önceki ilan (←)"
                  >
                    <IconChevronLeft className="btn-icon" /> Önceki
                  </button>
                  <span className="spacer" />
                  <button
                    className={`btn btn-lg decision pass ${current.pick === 'passed' ? 'on' : ''}`}
                    type="button"
                    disabled={offline || busy !== null}
                    aria-pressed={current.pick === 'passed'}
                    onClick={() => void decide('passed')}
                    title={current.pick === 'passed' ? 'Geçme kararını geri al (G)' : 'İlgilenmiyorum (G)'}
                  >
                    {busy === 'passed' ? <Spinner /> : <IconX className="btn-icon" />}
                    {current.pick === 'passed' ? 'Geçildi' : 'Geç'}
                  </button>
                  <button
                    className={`btn btn-lg decision pick ${current.pick === 'picked' ? 'on' : ''}`}
                    type="button"
                    disabled={offline || busy !== null}
                    aria-pressed={current.pick === 'picked'}
                    onClick={() => void decide('picked')}
                    title={current.pick === 'picked' ? 'Seçimi geri al (S)' : 'Seçtiklerime ekle (S)'}
                  >
                    {busy === 'picked' ? <Spinner /> : <IconCheck className="btn-icon" />}
                    {current.pick === 'picked' ? 'Seçildi' : 'Seç'}
                  </button>
                  <span className="spacer" />
                  {current.pick === 'picked' ? (
                    <button className="btn" type="button" onClick={() => onGenerate(current.id)}>
                      <IconSparkles className="btn-icon" /> CV üret
                    </button>
                  ) : (
                    <button
                      className="btn btn-ghost"
                      type="button"
                      onClick={() => go(1)}
                      disabled={index < 0 || index >= list.length - 1}
                      title="Sonraki ilan (→)"
                    >
                      Sonraki <IconChevronRight className="btn-icon" />
                    </button>
                  )}
                </div>
              </>
            ) : (
              <EmptyState
                message={
                  queue === 'todo'
                    ? 'Tüm ilanları incelediniz. Seçtiklerinize geçebilir ya da yeni ilan çekebilirsiniz.'
                    : 'Bu filtreye uyan ilan yok.'
                }
              >
                <button className="btn" type="button" onClick={onFind}>
                  Yeni ilan bul
                </button>
              </EmptyState>
            )}
          </section>
        </div>
      )}
    </div>
  )
}
