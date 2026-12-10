import { DecisionBuddy, Mascot } from '../Mascot'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useSessionState } from '../../hooks/useSessionState'
import type { JobPostingView, PickDecision } from '../../types'
import { IconCheck, IconChevronLeft, IconChevronRight, IconRefresh, IconSearch, IconSparkles, IconX } from '../icons'
import { api } from '../../services/api'
import { EmptyState, Spinner } from '../ui'
import { JobReader } from './shared'
import { cityOf, regionOf, type Region } from '../../lib/region'

type Queue = 'todo' | 'picked' | 'passed' | 'all'

/** Uyum puanı bunun altındaysa ilan küçülür ve "şansınız %50'nin altında" uyarısı çıkar. */
export const LOW_CHANCE_SCORE = 50
type Sort = 'score' | 'newest'
type RegionFilter = 'all' | Region

const REGION_LABELS: Record<RegionFilter, string> = { all: 'Tümü', tr: 'Türkiye', abroad: 'Yurt dışı' }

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
  /** "Yeni ilan çek"ten sonra ilan listesini yeniler. */
  onJobsChanged?: () => Promise<void> | void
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
  onJobsChanged,
}: Props) {
  const [queue, setQueue] = useSessionState<Queue>('review.queue', 'todo')
  const [sort, setSort] = useSessionState<Sort>('review.sort', 'score')
  const [query, setQuery] = useSessionState('review.query', '')
  const [minScore, setMinScore] = useSessionState('review.minScore', 0)
  const [region, setRegion] = useSessionState<RegionFilter>('review.region', 'all')
  const [city, setCity] = useSessionState('review.city', '')

  // Her ilanın bölgesi ve şehri bir kez hesaplanır.
  const places = useMemo(() => {
    const map = new Map<string, { region: Region; city: string | null }>()
    for (const job of jobs) map.set(job.id, { region: regionOf(job.location || ''), city: cityOf(job.location || '') })
    return map
  }, [jobs])
  const regionCounts = useMemo(() => {
    let tr = 0
    const cities = new Map<string, number>()
    for (const place of places.values()) {
      if (place.region !== 'tr') continue
      tr++
      if (place.city) cities.set(place.city, (cities.get(place.city) ?? 0) + 1)
    }
    return {
      all: jobs.length,
      tr,
      abroad: jobs.length - tr,
      cities: [...cities.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], 'tr')),
    }
  }, [places, jobs.length])
  const [busy, setBusy] = useState<PickDecision | null>(null)
  const [fetching, setFetching] = useState(false)
  const [fetchNote, setFetchNote] = useState<string | null>(null)

  const fetchNow = async () => {
    setFetching(true)
    setFetchNote(null)
    try {
      const result = await api.fetchJobsNow()
      setFetchNote(result.message)
      await onJobsChanged?.()
      // Çekim arka planda sürer: yeni ilanlar geldikçe listeyi birkaç kez yenile.
      for (const delay of [45_000, 120_000, 240_000]) window.setTimeout(() => void onJobsChanged?.(), delay)
    } catch (err) {
      setFetchNote(err instanceof Error ? err.message : 'İlanlar çekilemedi.')
    } finally {
      setFetching(false)
    }
  }
  const [error, setError] = useState<string | null>(null)
  const readerRef = useRef<HTMLDivElement>(null)
  // Odak modu: ilan seçerken yalnızca ilanlar kalır (adım çubuğu ve açıklamalar gizlenir,
  // ilan penceresi ve Geç / Seç büyür).
  const [focus, setFocus] = useSessionState('review.focus', true)

  useEffect(() => {
    document.body.classList.toggle('review-focus', focus)
    return () => document.body.classList.remove('review-focus')
  }, [focus])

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
      const place = places.get(job.id)
      if (region !== 'all' && place?.region !== region) return false
      if (region === 'tr' && city && place?.city !== city) return false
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
  }, [jobs, queue, sort, query, minScore, region, city, places])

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
      if (document.querySelector('.peek')) return // ilan penceresi açıkken kısayollar ona ait
      if (event.key === 'ArrowRight' || event.key === 'j') go(1)
      else if (event.key === 'ArrowLeft' || event.key === 'k') go(-1)
      else if (event.key === 's' || event.key === 'S') void decide('picked')
      else if (event.key === 'g' || event.key === 'G') void decide('passed')
      else if (event.key === 'f' || event.key === 'F') setFocus((v) => !v)
      else return
      event.preventDefault()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [go, decide, setFocus])

  const score = current?.analysis?.match_score
  const low = typeof score === 'number' && score < LOW_CHANCE_SCORE

  // Test görünümündeki gibi ilerleme: karar verilen ilan sayısı / tüm ilanlar.
  const decided = counts.picked + counts.passed
  const position = current ? (current.pick ? decided : Math.min(decided + 1, counts.all)) : decided
  const segments = Math.min(counts.all, 24)
  const filledSegments = counts.all ? Math.round((decided / counts.all) * segments) : 0
  const [listOpen, setListOpen] = useSessionState('review.listOpen', false)
  const showList = low || listOpen

  return (
    <div className="review quiz">
      <div className="quiz-top">
        <div className="quiz-progress" aria-hidden="true">
          {segments <= 1 ? (
            <span className={`quiz-seg ${decided ? 'on' : ''}`} />
          ) : (
            Array.from({ length: segments }, (_, i) => (
              <span key={i} className={`quiz-seg ${i < filledSegments ? 'on' : ''} ${i === filledSegments ? 'now' : ''}`} />
            ))
          )}
        </div>
        <span className="quiz-count" aria-label={`${counts.all} ilanın ${position}. sırasındasınız`}>
          {position}/{counts.all}
        </span>
        <span className="quiz-pill pass" title="Geçtiklerim">
          <IconX /> {counts.passed}
        </span>
        <span className="quiz-pill pick" title="Seçtiklerim">
          <IconCheck /> {counts.picked}
        </span>
      </div>

      <div className="region-bar">
        <button
          className="btn btn-sm fetch-now"
          type="button"
          disabled={offline || fetching}
          onClick={() => void fetchNow()}
          title="Kaynaklardan yeni ilanları hemen çeker"
        >
          {fetching ? <Spinner /> : <IconRefresh className="btn-icon" />} Yeni ilan çek
        </button>
        {fetchNote && <span className="small muted fetch-note">{fetchNote}</span>}
        <div className="segmented" role="tablist" aria-label="Bölge">
          {(Object.keys(REGION_LABELS) as RegionFilter[]).map((key) => (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={region === key}
              className={region === key ? 'on' : ''}
              onClick={() => {
                setRegion(key)
                if (key !== 'tr') setCity('')
              }}
            >
              {REGION_LABELS[key]} <span className="segmented-count">{regionCounts[key]}</span>
            </button>
          ))}
        </div>
        {region === 'tr' && (
          <select
            className="select region-city"
            value={city}
            onChange={(e) => setCity(e.target.value)}
            aria-label="Şehir"
          >
            <option value="">Tüm şehirler ({regionCounts.tr})</option>
            {regionCounts.cities.map(([name, n]) => (
              <option key={name} value={name}>
                {name} ({n})
              </option>
            ))}
          </select>
        )}
        {region === 'tr' && regionCounts.tr === 0 && (
          <span className="small muted">Türkiye’de ilan yok; İlan bul’dan Türkiye kaynaklarını seçip ilan çekebilirsiniz.</span>
        )}
      </div>

      <div className="review-toolbar quiz-toolbar">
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
        <button
          className={`btn btn-sm ${showList ? 'on' : ''}`}
          type="button"
          aria-pressed={showList}
          disabled={low}
          onClick={() => setListOpen(!listOpen)}
          title={low ? 'Düşük uyumlu ilanda liste açık kalır' : 'İlan listesini göster / gizle'}
        >
          {showList ? 'Listeyi gizle' : 'İlan listesi'}
        </button>
        <button
          className={`btn btn-sm focus-toggle ${focus ? 'on' : ''}`}
          type="button"
          aria-pressed={focus}
          onClick={() => setFocus(!focus)}
          title="Odak modu: yalnızca ilanlar (F)"
        >
          {focus ? 'Odaktan çık' : 'Odak modu'}
        </button>
      </div>

      {jobs.length === 0 ? (
        <EmptyState message="Henüz ilan yok. Önce İlan bul sayfasından ilan çekin.">
          <button className="btn btn-primary" type="button" onClick={onFind}>
            İlan bul
          </button>
        </EmptyState>
      ) : (
        <div className={`quiz-layout ${showList ? 'with-list' : ''}`}>
          <section className="quiz-main">
            {current ? (
              <div key={current.id} className={`quiz-card ${low ? 'is-low' : ''}`}>
                <div className="quiz-card-head">
                  <span className="quiz-no">{index >= 0 ? `${index + 1}. ilan` : 'İlan'}</span>
                  {typeof score === 'number' && (
                    <span className={`quiz-score ${low ? 'low' : ''}`}>Uyum %{score}</span>
                  )}
                  {current.pick === 'picked' && <span className="quiz-state pick">Seçildi</span>}
                  {current.pick === 'passed' && <span className="quiz-state pass">Geçildi</span>}
                </div>
                {low && (
                  <div className="low-chance" role="alert">
                    <Mascot
                name="dongu"
                size={30}
                className="low-chance-mascot"
                fallback={<span className="low-chance-icon" aria-hidden="true">!</span>}
              />
                    <div>
                      <strong>İlan şansınız yüzde 50’nin altına düştü.</strong>
                      <span>Uyumunuz %{score}; yine de seçebilirsiniz.</span>
                    </div>
                  </div>
                )}
                <div className="quiz-body" ref={readerRef} tabIndex={0} aria-label="İlan içeriği (kaydırılabilir)">
                  <JobReader job={current} />
                </div>
                {error && <div className="alert alert-error">{error}</div>}
                <div className="quiz-actions" role="toolbar" aria-label="İlan kararı">
                  <DecisionBuddy pick={current.pick} low={low} />
                  <button
                    className={`quiz-choice pass ${current.pick === 'passed' ? 'on' : ''}`}
                    type="button"
                    disabled={offline || busy !== null}
                    aria-pressed={current.pick === 'passed'}
                    onClick={() => void decide('passed')}
                    title={current.pick === 'passed' ? 'Geçme kararını geri al (G)' : 'İlgilenmiyorum (G)'}
                  >
                    <span className="quiz-key">G</span>
                    {busy === 'passed' ? <Spinner /> : <IconX className="btn-icon" />}
                    {current.pick === 'passed' ? 'Geçildi' : 'Geç'}
                  </button>
                  <button
                    className={`quiz-choice pick ${current.pick === 'picked' ? 'on' : ''}`}
                    type="button"
                    disabled={offline || busy !== null}
                    aria-pressed={current.pick === 'picked'}
                    onClick={() => void decide('picked')}
                    title={current.pick === 'picked' ? 'Seçimi geri al (S)' : 'Seçtiklerime ekle (S)'}
                  >
                    <span className="quiz-key">S</span>
                    {busy === 'picked' ? <Spinner /> : <IconCheck className="btn-icon" />}
                    {current.pick === 'picked' ? 'Seçildi' : 'Seç'}
                  </button>
                </div>
                <div className="quiz-nav">
                  <button className="btn btn-ghost btn-sm" type="button" onClick={() => go(-1)} disabled={index <= 0}>
                    <IconChevronLeft className="btn-icon" /> Önceki
                  </button>
                  {current.pick === 'picked' && (
                    <button className="btn btn-sm" type="button" onClick={() => onGenerate(current.id)}>
                      <IconSparkles className="btn-icon" /> CV üret
                    </button>
                  )}
                  <button
                    className="btn btn-ghost btn-sm"
                    type="button"
                    onClick={() => go(1)}
                    disabled={index < 0 || index >= list.length - 1}
                  >
                    Sonraki <IconChevronRight className="btn-icon" />
                  </button>
                </div>
              </div>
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

          <aside className="review-list quiz-list" aria-label="İlan sırası" aria-hidden={!showList}>
            <div className="review-list-head small muted">
              {list.length} ilan · puana göre sıralı{index >= 0 ? ` · ${index + 1}. sırada` : ''}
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
                      tabIndex={showList ? 0 : -1}
                      className={`review-item ${job.id === current?.id ? 'active' : ''} ${
                        viewedIds.has(job.id) && job.id !== current?.id ? 'viewed' : ''
                      } ${job.analysis && job.analysis.match_score < LOW_CHANCE_SCORE ? 'low' : ''}`}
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
        </div>
      )}
    </div>
  )
}
