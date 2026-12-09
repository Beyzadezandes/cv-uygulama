import { useMemo, useState } from 'react'
import { useSessionState } from '../../hooks/useSessionState'
import { api } from '../../services/api'
import type { BaseCV, JobPostingView, SourceInfo } from '../../types'
import { IconChevronRight, IconRefresh, IconSearch } from '../icons'
import { Alert, Card, Field, Spinner } from '../ui'

type Provider = 'auto' | 'crowdai' | 'local'

interface Props {
  jobs: JobPostingView[]
  sources: SourceInfo[]
  baseCv: BaseCV
  offline: boolean
  onJobsChanged: () => Promise<void> | void
  onStartReview: () => void
}

/** 1. sayfa — İlan bul: kaynak seçimi, çekim ve toplu analiz. */
export default function FindJobs({ jobs, sources, baseCv, offline, onJobsChanged, onStartReview }: Props) {
  const [activeSources, setActiveSources] = useSessionState<string[]>('find.sources', [])
  const [query, setQuery] = useSessionState('find.query', '')
  const [provider, setProvider] = useSessionState<Provider>('find.provider', 'auto')
  const [message, setMessage] = useSessionState<string | null>('find.message', null)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const counts = useMemo(
    () => ({
      total: jobs.length,
      todo: jobs.filter((job) => !job.pick).length,
      picked: jobs.filter((job) => job.pick === 'picked').length,
      unanalyzed: jobs.filter((job) => !job.analysis).length,
    }),
    [jobs],
  )

  const toggleSource = (key: string) =>
    setActiveSources((prev) => (prev.includes(key) ? prev.filter((s) => s !== key) : [...prev, key]))

  const run = async (key: string, action: () => Promise<string>) => {
    setBusy(key)
    setError(null)
    try {
      setMessage(await action())
      await onJobsChanged()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'İşlem tamamlanamadı.')
    } finally {
      setBusy(null)
    }
  }

  const scrape = (analyze: boolean) =>
    run(analyze ? 'scrape-analyze' : 'scrape', async () => {
      const { run: result } = await api.scrape({
        sources: activeSources.length ? activeSources : undefined,
        query,
        limit: 25,
        analyze_after: analyze,
        provider,
      })
      const parts = [`${result.fetched} ilan bulundu`, `${result.inserted} yeni`, `${result.duplicates} zaten kayıtlı`]
      return parts.join(' · ') + (result.errors.length ? ` · Uyarı: ${result.errors.join(' | ')}` : '')
    })

  const analyze = (scope: 'new' | 'all') =>
    run(`analyze-${scope}`, async () => {
      const response = await api.analyze(
        scope === 'all' ? { all: true, limit: 100, provider } : { all_new: true, limit: 50, provider },
      )
      return `${response.analyses.length} ilan analiz edildi.`
    })

  const disabled = busy !== null || offline

  return (
    <div className="page-narrow stack-lg">
      <div className="page-head">
        <div>
          <div className="page-kicker">İlanlar · 1 / 3</div>
          <h1 className="page-title">İlan bul</h1>
          <p className="page-desc">
            Kaynakları ve arama terimini seçin, yeni ilanları çekin. Çekilen ilanlar CV’nize göre puanlanır; sonra
            <strong> İncele &amp; seç</strong> sayfasında tek tek gözden geçirirsiniz.
          </p>
        </div>
      </div>

      <div className="find-stats">
        <div className="find-stat">
          <span className="find-stat-value">{counts.total}</span>
          <span className="find-stat-label">kayıtlı ilan</span>
        </div>
        <div className="find-stat accent">
          <span className="find-stat-value">{counts.todo}</span>
          <span className="find-stat-label">incelenmeyi bekliyor</span>
        </div>
        <div className="find-stat">
          <span className="find-stat-value">{counts.picked}</span>
          <span className="find-stat-label">seçtiğiniz</span>
        </div>
        <div className="find-stat">
          <span className="find-stat-value">{counts.unanalyzed}</span>
          <span className="find-stat-label">analiz edilmemiş</span>
        </div>
      </div>

      <Card title="1. Nerede arayalım?" subtitle="Hiçbiri seçili değilse etkin kaynakların hepsinde aranır.">
        <div className="source-grid">
          {sources.map((source) => {
            const on = activeSources.includes(source.key)
            return (
              <button
                key={source.key}
                type="button"
                className={`source-tile ${on ? 'on' : ''}`}
                aria-pressed={on}
                onClick={() => toggleSource(source.key)}
                title={source.search_url}
              >
                <span className="source-check" aria-hidden="true">
                  {on ? '✓' : ''}
                </span>
                {source.display_name}
              </button>
            )
          })}
        </div>
      </Card>

      <Card title="2. Ne arıyorsunuz?">
        <div className="find-query">
          <Field label="Arama terimi" hint="Ör. python backend, veri analisti, stajyer">
            <div className="input-icon">
              <IconSearch />
              <input
                className="input"
                value={query}
                placeholder="Pozisyon, teknoloji veya şehir"
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !disabled) void scrape(true)
                }}
              />
            </div>
          </Field>
          <Field label="Analiz motoru">
            <select className="select" value={provider} onChange={(e) => setProvider(e.target.value as Provider)}>
              <option value="auto">Otomatik</option>
              <option value="crowdai">Dil modeli</option>
              <option value="local">Yerel</option>
            </select>
          </Field>
        </div>
        <p className="small muted" style={{ margin: '10px 0 0' }}>
          Puanlama Referans Ana CV’nize göre yapılır: <strong>{baseCv.full_name || 'Ana CV henüz yok'}</strong>
          {baseCv.skills.length ? ` · ${baseCv.skills.length} yetkinlik` : ''}
        </p>
      </Card>

      <Card title="3. Çek ve puanla">
        <div className="stack">
          <div className="row">
            <button className="btn btn-primary btn-lg" type="button" disabled={disabled} onClick={() => void scrape(true)}>
              {busy === 'scrape-analyze' ? <Spinner /> : <IconSearch className="btn-icon" />} Yeni ilanları çek ve puanla
            </button>
            <button className="btn" type="button" disabled={disabled} onClick={() => void scrape(false)}>
              {busy === 'scrape' && <Spinner />} Yalnızca çek
            </button>
          </div>
          <details className="more">
            <summary>Diğer işlemler</summary>
            <div className="row" style={{ marginTop: 10 }}>
              <button className="btn btn-sm" type="button" disabled={disabled} onClick={() => void analyze('new')}>
                {busy === 'analyze-new' ? <Spinner /> : <IconRefresh className="btn-icon" />} Analiz edilmemişleri puanla
              </button>
              <button className="btn btn-sm" type="button" disabled={disabled} onClick={() => void analyze('all')}>
                {busy === 'analyze-all' && <Spinner />} Tümünü yeniden puanla
              </button>
            </div>
          </details>
          {message && <Alert kind="success">{message}</Alert>}
          {error && <Alert kind="error">{error}</Alert>}
        </div>
      </Card>

      <div className="next-cta">
        <div>
          <strong>{counts.todo} ilan incelenmeyi bekliyor</strong>
          <div className="small muted">İlanları tek tek okuyup beğendiklerinizi seçin.</div>
        </div>
        <button className="btn btn-primary" type="button" onClick={onStartReview} disabled={!counts.total}>
          İncelemeye geç <IconChevronRight className="btn-icon" />
        </button>
      </div>
    </div>
  )
}
