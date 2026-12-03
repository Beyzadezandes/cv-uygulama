import { useEffect, useMemo, useState } from 'react'
import { api } from '../services/api'
import {
  ACTION_LABELS,
  Alert,
  Badge,
  Card,
  EmptyState,
  Field,
  ScoreBar,
  ScorePill,
  STATUS_LABELS,
} from './ui'
import type { BaseCV, JobPostingView, SelectionVerdict, SourceInfo } from '../types'

const SELECTION_LABELS: Record<SelectionVerdict, string> = {
  selected: 'AI: Seçildi',
  review: 'AI: İncelemeye Alındı',
  rejected: 'AI: Reddedildi',
}

const SELECTION_TONES: Record<SelectionVerdict, 'success' | 'warning' | 'danger'> = {
  selected: 'success',
  review: 'warning',
  rejected: 'danger',
}

interface Props {
  jobs: JobPostingView[]
  sources: SourceInfo[]
  baseCv: BaseCV
  offline: boolean
  selectedJobId: string | null
  onSelect: (jobId: string) => void
  onJobsChanged: () => Promise<void> | void
  /** Üst çubuktaki aramadan gelen terim (değiştikçe filtreye yansır). */
  initialQuery?: string
}

export default function JobFeed({
  jobs,
  sources,
  baseCv,
  offline,
  selectedJobId,
  onSelect,
  onJobsChanged,
  initialQuery = '',
}: Props) {
  const [activeSources, setActiveSources] = useState<string[]>([])
  const [minScore, setMinScore] = useState(0)
  const [query, setQuery] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [provider, setProvider] = useState<'auto' | 'crowdai' | 'local'>('auto')
  const [selectionFilter, setSelectionFilter] = useState<SelectionVerdict | 'all'>('all')

  useEffect(() => {
    setQuery(initialQuery)
  }, [initialQuery])

  const filtered = useMemo(() => {
    return jobs.filter((job) => {
      if (activeSources.length && !activeSources.includes(job.source)) return false
      if (minScore > 0 && (job.analysis?.match_score ?? 0) < minScore) return false
      if (selectionFilter !== 'all' && job.selection?.verdict !== selectionFilter) return false
      if (query) {
        const needle = query.toLocaleLowerCase('tr')
        const haystack = `${job.title} ${job.company} ${job.location} ${job.description}`.toLocaleLowerCase('tr')
        if (!haystack.includes(needle)) return false
      }
      return true
    })
  }, [jobs, activeSources, minScore, selectionFilter, query])

  const toggleSource = (key: string) => {
    setActiveSources((prev) => (prev.includes(key) ? prev.filter((s) => s !== key) : [...prev, key]))
  }

  const runScrape = async (analyze: boolean) => {
    setBusy(true)
    setMessage(null)
    setError(null)
    try {
      const response = await api.scrape({
        sources: activeSources.length ? activeSources : undefined,
        query,
        limit: 25,
        analyze_after: analyze,
        provider,
      })
      const run = response.run
      setMessage(
        `Çalışma ${run.id} · mod: ${run.mode} · çekilen: ${run.fetched} · kaydedilen: ${run.inserted} · tekrar: ${run.duplicates}` +
          (run.errors.length ? ` · ${run.errors.join(' | ')}` : ''),
      )
      await onJobsChanged()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Çekim başarısız.')
    } finally {
      setBusy(false)
    }
  }

  const analyzeAll = async (scope: 'new' | 'all') => {
    setBusy(true)
    setError(null)
    try {
      const response = await api.analyze(
        scope === 'all' ? { all: true, limit: 100, provider } : { all_new: true, limit: 50, provider },
      )
      setMessage(`${response.analyses.length} ilan analiz edildi.`)
      await onJobsChanged()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Analiz başarısız.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1 className="page-title">İlanlar</h1>
          <p className="page-desc">
            Kaynaklardan ilan çekilir, içerik hash ile tekilleştirilir ve CrowdAI (anahtar yoksa
            yerel deterministik motor) ile Referans Ana CV&apos;ye göre eşleştirme analizi yapılır.
          </p>
        </div>
        <div className="row-tight">
          <Field label="Analiz motoru">
            <select
              className="select"
              value={provider}
              onChange={(e) => setProvider(e.target.value as typeof provider)}
              style={{ width: 140 }}
            >
              <option value="auto">Otomatik</option>
              <option value="crowdai">CrowdAI</option>
              <option value="local">Yerel</option>
            </select>
          </Field>
        </div>
      </div>

      <Card
        title="Kaynak filtreleri ve çekim"
        subtitle="Yalnızca izin verilen kaynaklar listelenir; LinkedIn varsayılan olarak kapalıdır."
      >
        <div className="stack">
          <div className="row-tight">
            {sources.map((source) => (
              <button
                key={source.key}
                type="button"
                className={`chip-toggle ${activeSources.includes(source.key) ? 'on' : ''}`}
                onClick={() => toggleSource(source.key)}
                title={source.search_url}
              >
                {source.display_name}
              </button>
            ))}
          </div>

          <div className="row-tight">
            <span className="small muted">AI seçim filtresi:</span>
            {(
              [
                ['all', 'Tümü'],
                ['selected', 'Seçildi'],
                ['review', 'İnceleme'],
                ['rejected', 'Reddedildi'],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                className={`chip-toggle ${selectionFilter === key ? 'on' : ''}`}
                onClick={() => setSelectionFilter(key)}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="grid grid-3">
            <Field label="Arama terimi">
              <input
                className="input"
                value={query}
                placeholder="ör. python backend"
                onChange={(e) => setQuery(e.target.value)}
              />
            </Field>
            <Field label={`Minimum eşleşme skoru: ${minScore}`}>
              <input
                type="range"
                min={0}
                max={100}
                step={5}
                value={minScore}
                onChange={(e) => setMinScore(Number(e.target.value))}
              />
            </Field>
            <Field label="İlan sayısı" hint="Çekilen kayıtların sınırı">
              <input className="input" value={25} readOnly />
            </Field>
          </div>

          <div className="row">
            <button className="btn btn-primary" type="button" disabled={busy || offline} onClick={() => runScrape(true)}>
              {busy ? <span className="spinner" /> : null}
              Yeni İlanları Çek ve CrowdAI ile Analiz Et
            </button>
            <button className="btn" type="button" disabled={busy || offline} onClick={() => runScrape(false)}>
              Sadece Çek
            </button>
            <button className="btn" type="button" disabled={busy || offline} onClick={() => analyzeAll('new')}>
              Yeni İlanları Analiz Et
            </button>
            <button className="btn" type="button" disabled={busy || offline} onClick={() => analyzeAll('all')}>
              Tümünü Yeniden Analiz Et
            </button>
            <span className="muted small">
              Referans Ana CV: <strong>{baseCv.full_name || 'tanımlı değil'}</strong> ·{' '}
              {baseCv.skills.length} yetkinlik
            </span>
          </div>

          {message && <Alert kind="success">{message}</Alert>}
          {error && <Alert kind="error">{error}</Alert>}
        </div>
      </Card>

      <Card
        title={`İlan listesi (${filtered.length}/${jobs.length})`}
        subtitle="Kart seçildiğinde ilan detayı ve içerik üretimi açılır."
        bodyless
      >
        {filtered.length === 0 ? (
          <EmptyState message="Filtrelere uyan ilan bulunamadı. Kaynak seçimini genişletin veya çekim yapın." />
        ) : (
          <div className="card-body">
            <div className="job-list">
              {filtered.map((job) => (
                <article
                  key={job.id}
                  className={`job-card ${job.id === selectedJobId ? 'selected' : ''}`}
                  onClick={() => onSelect(job.id)}
                >
                  <div className="spread">
                    <div style={{ minWidth: 0 }}>
                      <h3 className="job-title">{job.title || 'Başlıksız ilan'}</h3>
                      <div className="job-meta">
                        {job.company || 'Şirket belirtilmemiş'} · {job.location || 'Konum yok'} ·{' '}
                        {job.source}
                      </div>
                    </div>
                    <div className="row-tight">
                      {job.analysis ? <ScorePill score={job.analysis.match_score} /> : <Badge>Analiz yok</Badge>}
                      {job.selection && (
                        <Badge tone={SELECTION_TONES[job.selection.verdict]}>
                          {SELECTION_LABELS[job.selection.verdict]}
                        </Badge>
                      )}
                    </div>
                  </div>

                  {job.analysis && (
                    <>
                      <ScoreBar score={job.analysis.match_score} />
                      <div className="row-tight">
                        <Badge tone="accent">{ACTION_LABELS[job.analysis.recommended_action]}</Badge>
                        <Badge tone="success">{job.analysis.matched_skills.length} eşleşen</Badge>
                        <Badge tone="warning">{job.analysis.gap_skills.length} eşleşmeyen</Badge>
                        <Badge>{STATUS_LABELS[job.status] ?? job.status}</Badge>
                        {job.approval_status && (
                          <Badge tone={job.approval_status === 'approved' ? 'success' : 'default'}>
                            {job.approval_status === 'approved'
                              ? 'Onaylandı'
                              : job.approval_status === 'rejected'
                                ? 'Reddedildi'
                                : 'Onay bekliyor'}
                          </Badge>
                        )}
                      </div>
                      <div className="row-tight">
                        {job.analysis.matched_skills.slice(0, 6).map((skill) => (
                          <Badge key={`m-${skill}`} tone="success">
                            {skill}
                          </Badge>
                        ))}
                        {job.analysis.gap_skills.slice(0, 4).map((skill) => (
                          <Badge key={`g-${skill}`} tone="warning">
                            {skill}
                          </Badge>
                        ))}
                      </div>
                      <p className="job-desc">{job.analysis.fit_summary}</p>
                    </>
                  )}

                  <div className="spread">
                    <span className="small muted truncate">{job.apply_url}</span>
                    <button
                      className="btn btn-sm btn-primary"
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation()
                        onSelect(job.id)
                      }}
                    >
                      İçerik Üret
                    </button>
                  </div>
                </article>
              ))}
            </div>
          </div>
        )}
      </Card>
    </div>
  )
}
