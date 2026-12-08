import { useCallback, useEffect, useMemo, useState } from 'react'
import { api } from '../services/api'
import { Alert, Badge, Card, EmptyState, Field, ScorePill } from './ui'
import EmailDigest from './EmailDigest'
import type {
  AutoCollectConfig,
  AutoCollectStatus,
  JobSelection,
  ProviderChoice,
  ScrapeRunView,
  SelectionVerdict,
  SourceInfo,
} from '../types'

interface Props {
  sources: SourceInfo[]
  liveScrapingEnabled: boolean
  onJobsChanged: () => Promise<void> | void
  /** Ortak toplama ayarları yalnızca geliştiricilere (admin) açıktır. */
  canManage?: boolean
}

const VERDICT_LABELS: Record<SelectionVerdict, string> = {
  selected: 'Seçildi',
  review: 'İncelemeye Alındı',
  rejected: 'Reddedildi',
}

const VERDICT_TONES: Record<SelectionVerdict, 'success' | 'warning' | 'danger'> = {
  selected: 'success',
  review: 'warning',
  rejected: 'danger',
}

const PROVIDER_LABELS: Record<string, string> = {
  auto: 'Otomatik (CrowdAI varsa)',
  crowdai: 'CrowdAI',
  local: 'Yerel (deterministik)',
}

const TRIGGER_LABELS: Record<string, string> = {
  manual: 'Elle',
  auto: 'Zamanlanmış',
  selection: 'Seçim tetikli',
}

const DEFAULT_CONFIG: AutoCollectConfig = {
  enabled: false,
  interval_minutes: 30,
  sources: [],
  query: '',
  limit: 20,
  live: false,
  analyze: true,
  select: true,
  provider: 'auto',
  min_score: 60,
  review_score: 40,
}

export default function Automation({ sources, liveScrapingEnabled, onJobsChanged, canManage = true }: Props) {
  const [status, setStatus] = useState<AutoCollectStatus | null>(null)
  const [config, setConfig] = useState<AutoCollectConfig>(DEFAULT_CONFIG)
  const [selections, setSelections] = useState<JobSelection[]>([])
  const [runs, setRuns] = useState<ScrapeRunView[]>([])
  const [filter, setFilter] = useState<SelectionVerdict | 'all'>('all')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const [selectionLimit, setSelectionLimit] = useState(50)
  const [selectionProvider, setSelectionProvider] = useState<ProviderChoice>('auto')
  const [minScore, setMinScore] = useState(60)
  const [reviewScore, setReviewScore] = useState(40)
  const [onlyUnspecified, setOnlyUnspecified] = useState(true)
  const [applySkipped, setApplySkipped] = useState(true)

  const load = useCallback(async () => {
    try {
      const [autoStatus, selectionList, runList] = await Promise.all([
        api.autoCollect(),
        api.listSelections({ limit: 200 }),
        api.autoCollectRuns(30),
      ])
      setStatus(autoStatus)
      setConfig(autoStatus.config)
      setSelections(selectionList)
      setRuns(runList)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Otomasyon durumu alınamadı.')
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  // Çalışma geçmişi ve sonraki çalışma zamanı canlı kalsın (form düzenlenirken ezilmez).
  useEffect(() => {
    const timer = window.setInterval(() => {
      if (document.hidden) return
      void Promise.all([api.autoCollect(), api.autoCollectRuns(30)])
        .then(([autoStatus, runList]) => {
          setStatus(autoStatus)
          setRuns(runList)
        })
        .catch(() => undefined)
    }, 20_000)
    return () => window.clearInterval(timer)
  }, [])

  const act = async (action: () => Promise<unknown>, successMessage?: string) => {
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      await action()
      await load()
      if (successMessage) setMessage(successMessage)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'İşlem başarısız.')
    } finally {
      setBusy(false)
    }
  }

  const saveConfig = (patch: Partial<AutoCollectConfig>) =>
    act(async () => {
      const next = { ...config, ...patch }
      const updated = await api.updateAutoCollect(next)
      setConfig(updated.config)
      setStatus(updated)
    }, 'Otomatik toplama ayarları kaydedildi.')

  const runNow = () =>
    act(async () => {
      await api.runAutoCollect()
      await onJobsChanged()
    }, 'Toplama + analiz + seçim döngüsü çalıştırıldı.')

  const runSelection = () =>
    act(async () => {
      const response = await api.selectJobs({
        all: true,
        limit: selectionLimit,
        provider: selectionProvider,
        min_score: minScore,
        review_score: reviewScore,
        apply: applySkipped,
        only_unspecified: onlyUnspecified,
      })
      setMessage(
        `Seçim tamamlandı: ${response.selected_count} seçildi, ${response.review_count} incelemeye alındı, ${response.rejected_count} reddedildi (${response.provider}${
          response.model ? ` / ${response.model}` : ''
        }).`,
      )
      await onJobsChanged()
    })

  const counts = useMemo(
    () => ({
      selected: selections.filter((item) => item.verdict === 'selected').length,
      review: selections.filter((item) => item.verdict === 'review').length,
      rejected: selections.filter((item) => item.verdict === 'rejected').length,
    }),
    [selections],
  )

  const visible = useMemo(
    () => (filter === 'all' ? selections : selections.filter((item) => item.verdict === filter)),
    [selections, filter],
  )

  const nextRun = status?.next_run_at
    ? new Date(status.next_run_at).toLocaleString('tr-TR')
    : '—'

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1 className="page-title">Otomatik İlan Toplama &amp; Yapay Zekâ Destekli Seçim</h1>
          <p className="page-desc">
            Kaynaklar periyodik olarak taranır; toplanan ilanlar Referans Ana CV’ye göre analiz
            edilir ve <span className="mono">selected / review / rejected</span> kararlarına ayrılır.
            Model gerekçesi CrowdAI’dan gelir; CrowdAI yoksa deterministik yerel motor devreye girer.
          </p>
        </div>
        <div className="row-tight">
          <Badge tone={status?.running ? 'success' : 'default'}>
            Zamanlayıcı {status?.running ? 'çalışıyor' : 'durduruldu'}
          </Badge>
          <Badge tone={liveScrapingEnabled ? 'success' : 'warning'}>
            Canlı çekim {liveScrapingEnabled ? 'açık' : 'kapalı'}
          </Badge>
          <button className="btn btn-sm" type="button" disabled={busy || !canManage} onClick={runNow}>
            {busy ? <span className="spinner" /> : null}
            Şimdi Çalıştır
          </button>
          <button className="btn btn-sm btn-ghost" type="button" onClick={() => void load()}>
            Yenile
          </button>
        </div>
      </div>

      {message && <Alert kind="success">{message}</Alert>}
      {error && <Alert kind="error">{error}</Alert>}
      {!liveScrapingEnabled && (
        <Alert kind="warning">
          Canlı çekim kapalı (SCRAPER_LIVE_ENABLED=false). Zamanlayıcı yalnızca kayıtlı ilanları
          analiz edip seçer; dış kaynaklardan yeni ilan çekilmez.
        </Alert>
      )}
      {liveScrapingEnabled && config.live && (
        <Alert kind="info">
          Otomatik döngü dış kaynaklardan canlı çekim yapacak ve yalnızca izin verilen kaynakları
          tarayacak (LinkedIn varsayılan olarak kapalıdır).
        </Alert>
      )}
      {liveScrapingEnabled && !config.live && (
        <Alert kind="info">
          Zamanlayıcı çalışsa bile canlı çekim ayarı kapalı olduğundan yalnızca kayıtlı ilanlar
          analiz edilip seçilir.
        </Alert>
      )}

      <div className="grid grid-4">
        <Card>
          <p className="section-title">Seçildi</p>
          <div className="score-pill high">
            {counts.selected}
            <small>/{selections.length}</small>
          </div>
          <p className="small muted" style={{ margin: '6px 0 0' }}>
            CV’ye uygun, öne çıkarıldı
          </p>
        </Card>
        <Card>
          <p className="section-title">İnceleme</p>
          <div className="score-pill mid">
            {counts.review}
            <small>/{selections.length}</small>
          </div>
          <p className="small muted" style={{ margin: '6px 0 0' }}>
            Kararsız, insan bakışı gerekir
          </p>
        </Card>
        <Card>
          <p className="section-title">Reddedildi</p>
          <div className="score-pill low">
            {counts.rejected}
            <small>/{selections.length}</small>
          </div>
          <p className="small muted" style={{ margin: '6px 0 0' }}>
            Uyumsuz, <span className="mono">skipped</span> işaretlendi
          </p>
        </Card>
        <Card>
          <p className="section-title">Sonraki çalışma</p>
          <div className="score-pill">{config.interval_minutes}</div>
          <p className="small muted" style={{ margin: '6px 0 0' }}>
            dakika · {nextRun}
          </p>
        </Card>
      </div>

      <EmailDigest />

      <div className="split">
        <div className="stack">
          <fieldset className="plain-fieldset" disabled={!canManage}>
          <Card
            title="Otomatik toplama ayarları"
            subtitle={
              canManage
                ? 'Ayarlar kalıcıdır; uygulama yeniden başlatıldığında zamanlayıcı kendiliğinden açılır.'
                : 'Ortak ilan toplama ayarlarını yalnızca geliştiriciler değiştirebilir. Toplanan ilanlar sizin Ana CV’nize göre ayrıca analiz edilir.'
            }
          >
            <div className="stack">
              <label className="row-tight small">
                <input
                  type="checkbox"
                  checked={config.enabled}
                  onChange={(e) => void saveConfig({ enabled: e.target.checked })}
                />
                Zamanlayıcıyı etkinleştir (periyodik toplama)
              </label>

              <Field label="Periyot (dakika)" hint="1 – 1440 dakika arası.">
                <input
                  className="input"
                  type="number"
                  min={1}
                  max={1440}
                  value={config.interval_minutes}
                  onChange={(e) =>
                    setConfig({ ...config, interval_minutes: Number(e.target.value) || 1 })
                  }
                />
              </Field>

              <Field
                label="Ek sorgular"
                hint="Ana CV'den türetilen aramalara eklenir (virgülle ayırın)."
              >
                <input
                  className="input"
                  value={config.query}
                  placeholder="ör. bilişim, yazılım"
                  onChange={(e) => setConfig({ ...config, query: e.target.value })}
                />
              </Field>

              <Field label="Limit (ilan başına)">
                <input
                  className="input"
                  type="number"
                  min={1}
                  max={200}
                  value={config.limit}
                  onChange={(e) => setConfig({ ...config, limit: Number(e.target.value) || 1 })}
                />
              </Field>

              <div className="field">
                <span className="field-label">Kaynaklar</span>
                <div className="row-tight" style={{ flexWrap: 'wrap' }}>
                  {sources.map((source) => {
                    const active = config.sources.includes(source.key)
                    return (
                      <button
                        key={source.key}
                        type="button"
                        className={`btn btn-sm ${active ? 'btn-primary' : 'btn-ghost'}`}
                        onClick={() =>
                          setConfig({
                            ...config,
                            sources: active
                              ? config.sources.filter((item) => item !== source.key)
                              : [...config.sources, source.key],
                          })
                        }
                      >
                        {source.display_name}
                      </button>
                    )
                  })}
                </div>
                <div className="stack" style={{ gap: 2 }}>
                  {sources.map((source) => (
                    <span key={`st-${source.key}`} className="small muted">
                      {source.display_name}: {source.job_count ?? 0} ilan
                      {source.last_fetch_at
                        ? ` · son çekim ${new Date(source.last_fetch_at).toLocaleString('tr-TR')}`
                        : ' · henüz çekilmedi'}
                      {source.min_interval_seconds
                        ? ` · en az ${Math.round(source.min_interval_seconds / 60)} dk arayla`
                        : ''}
                      {source.configured === false ? ' · API anahtarı eksik' : ''}
                    </span>
                  ))}
                </div>
                <span className="small muted">
                  Hiçbir kaynak seçilmezse kaynakların varsayılan listesi kullanılır.
                </span>
              </div>

              <label className="row-tight small">
                <input
                  type="checkbox"
                  checked={config.live}
                  onChange={(e) => void saveConfig({ live: e.target.checked })}
                />
                Canlı çekim yap (kapalıyken yalnızca kayıtlı ilanlar işlenir)
              </label>
              {!liveScrapingEnabled && (
                <p className="small muted" style={{ margin: 0 }}>
                  Ortam anahtarı <span className="mono">SCRAPER_LIVE_ENABLED=false</span> olduğu için
                  canlı çekim kapalıdır; ayar açılsa bile dış kaynaklardan yeni ilan çekilmez.
                </p>
              )}

              <label className="row-tight small">
                <input
                  type="checkbox"
                  checked={config.analyze}
                  onChange={(e) => void saveConfig({ analyze: e.target.checked })}
                />
                Toplanan ilanları analiz et (CV uyum puanı)
              </label>

              <label className="row-tight small">
                <input
                  type="checkbox"
                  checked={config.select}
                  onChange={(e) => void saveConfig({ select: e.target.checked })}
                />
                Analiz sonrası CV’ye göre seçim yap (selected / review / rejected)
              </label>

              <Field label="Model sağlayıcısı">
                <select
                  className="select"
                  value={config.provider}
                  onChange={(e) =>
                    void saveConfig({ provider: e.target.value as ProviderChoice })
                  }
                >
                  <option value="auto">Otomatik (CrowdAI varsa)</option>
                  <option value="crowdai">CrowdAI</option>
                  <option value="local">Yerel (deterministik)</option>
                </select>
              </Field>

              <div className="grid grid-2">
                <Field label="Seçim eşiği (min_score)" hint="Bu puanın üstü “selected” olur.">
                  <input
                    className="input"
                    type="number"
                    min={0}
                    max={100}
                    value={config.min_score}
                    onChange={(e) =>
                      setConfig({ ...config, min_score: Number(e.target.value) || 0 })
                    }
                  />
                </Field>
                <Field label="İnceleme eşiği (review_score)" hint="Bu puanın üstü “review” olur.">
                  <input
                    className="input"
                    type="number"
                    min={0}
                    max={100}
                    value={config.review_score}
                    onChange={(e) =>
                      setConfig({ ...config, review_score: Number(e.target.value) || 0 })
                    }
                  />
                </Field>
              </div>

              <div className="row-tight">
                <button
                  className="btn btn-primary"
                  type="button"
                  disabled={busy}
                  onClick={() => void saveConfig({})}
                >
                  Ayarları Kaydet
                </button>
                <button
                  className="btn"
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    setConfig(DEFAULT_CONFIG)
                    void saveConfig(DEFAULT_CONFIG)
                  }}
                >
                  Varsayılanlara Dön
                </button>
              </div>
            </div>
          </Card>
          </fieldset>

          <Card
            title="Elle seçim çalıştır"
            subtitle="Mevcut ilanlar analiz edilir ve Referans Ana CV’ye uygunluğa göre sınıflandırılır."
          >
            <div className="stack">
              <div className="grid grid-2">
                <Field label="İlan sayısı">
                  <input
                    className="input"
                    type="number"
                    min={1}
                    max={200}
                    value={selectionLimit}
                    onChange={(e) => setSelectionLimit(Number(e.target.value) || 1)}
                  />
                </Field>
                <Field label="Model sağlayıcısı">
                  <select
                    className="select"
                    value={selectionProvider}
                    onChange={(e) => setSelectionProvider(e.target.value as ProviderChoice)}
                  >
                    <option value="auto">Otomatik (CrowdAI varsa)</option>
                    <option value="crowdai">CrowdAI</option>
                    <option value="local">Yerel (deterministik)</option>
                  </select>
                </Field>
              </div>

              <div className="grid grid-2">
                <Field label="Seçim eşiği (min_score)">
                  <input
                    className="input"
                    type="number"
                    min={0}
                    max={100}
                    value={minScore}
                    onChange={(e) => setMinScore(Number(e.target.value) || 0)}
                  />
                </Field>
                <Field label="İnceleme eşiği (review_score)">
                  <input
                    className="input"
                    type="number"
                    min={0}
                    max={100}
                    value={reviewScore}
                    onChange={(e) => setReviewScore(Number(e.target.value) || 0)}
                  />
                </Field>
              </div>

              <label className="row-tight small">
                <input
                  type="checkbox"
                  checked={onlyUnspecified}
                  onChange={(e) => setOnlyUnspecified(e.target.checked)}
                />
                Yalnızca henüz seçilmemiş ilanlar
              </label>

              <label className="row-tight small">
                <input
                  type="checkbox"
                  checked={applySkipped}
                  onChange={(e) => setApplySkipped(e.target.checked)}
                />
                Reddedilen ilanları <span className="mono">skipped</span> olarak işaretle
              </label>

              <button className="btn btn-primary" type="button" disabled={busy} onClick={runSelection}>
                {busy ? <span className="spinner" /> : null}
                Seçimi Çalıştır
              </button>
              <p className="small muted" style={{ margin: 0 }}>
                Modelin listeleri Ana CV’de doğrulanamayan yetkinliklerden arındırılır; yerel puan
                eşiğin altındaysa karar “selected” olamaz.
              </p>
            </div>
          </Card>
        </div>

        <Card
          title="Seçim kararları"
          subtitle={`${visible.length} kayıt · ${counts.selected} seçildi / ${counts.review} inceleme / ${counts.rejected} reddedildi`}
          actions={
            <>
              <button
                className={`btn btn-sm ${filter === 'all' ? 'btn-primary' : 'btn-ghost'}`}
                type="button"
                onClick={() => setFilter('all')}
              >
                Tümü
              </button>
              <button
                className={`btn btn-sm ${filter === 'selected' ? 'btn-primary' : 'btn-ghost'}`}
                type="button"
                onClick={() => setFilter('selected')}
              >
                Seçildi
              </button>
              <button
                className={`btn btn-sm ${filter === 'review' ? 'btn-primary' : 'btn-ghost'}`}
                type="button"
                onClick={() => setFilter('review')}
              >
                İnceleme
              </button>
              <button
                className={`btn btn-sm ${filter === 'rejected' ? 'btn-primary' : 'btn-ghost'}`}
                type="button"
                onClick={() => setFilter('rejected')}
              >
                Reddedildi
              </button>
            </>
          }
          bodyless
        >
          {visible.length === 0 ? (
            <EmptyState message="Henüz seçim kararı yok. “Seçimi Çalıştır” ile başlayın." />
          ) : (
            <div className="card-body stack" style={{ gap: 10 }}>
              {visible.map((item) => (
                <div
                  key={item.id}
                  style={{
                    border: '1px solid var(--border)',
                    borderRadius: 'var(--radius-sm)',
                    padding: '10px 12px',
                  }}
                >
                  <div className="spread">
                    <div style={{ minWidth: 0 }}>
                      <div className="small" style={{ fontWeight: 600 }}>
                        {item.job_title || item.job_id}
                      </div>
                      <div className="small muted">
                        {item.job_company || '—'} · {item.job_source || '—'}
                      </div>
                    </div>
                    <div className="row-tight">
                      <Badge tone={VERDICT_TONES[item.verdict]}>{VERDICT_LABELS[item.verdict]}</Badge>
                      <ScorePill score={item.match_score} />
                    </div>
                  </div>

                  {item.reasons.length > 0 && (
                    <ul className="small" style={{ margin: '8px 0 0', paddingLeft: 18 }}>
                      {item.reasons.map((reason, index) => (
                        <li key={index}>{reason}</li>
                      ))}
                    </ul>
                  )}

                  <div className="row-tight" style={{ marginTop: 8, flexWrap: 'wrap' }}>
                    {item.matched_skills.slice(0, 6).map((skill) => (
                      <Badge key={`m-${skill}`} tone="success">
                        {skill}
                      </Badge>
                    ))}
                    {item.gap_skills.slice(0, 6).map((skill) => (
                      <Badge key={`g-${skill}`} tone="warning">
                        {skill}
                      </Badge>
                    ))}
                    <Badge>{PROVIDER_LABELS[item.provider] ?? item.provider}</Badge>
                    {item.model && <Badge tone="accent">{item.model}</Badge>}
                    {item.rank > 0 && <Badge>#{item.rank}</Badge>}
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      <Card
        title="Çalışma geçmişi"
        subtitle={`${runs.length} kayıt`}
        actions={
          <button className="btn btn-sm btn-ghost" type="button" onClick={() => void load()}>
            Geçmişi Yenile
          </button>
        }
        bodyless
      >
        {runs.length === 0 ? (
          <EmptyState message="Henüz otomatik toplama çalışması kaydedilmedi." />
        ) : (
          <div className="card-body scroll-y">
            <table className="table">
              <thead>
                <tr>
                  <th>Başlangıç</th>
                  <th>Tetik</th>
                  <th>Mod</th>
                  <th>Kaynak</th>
                  <th>Çekilen</th>
                  <th>Eklenen</th>
                  <th>Güncellenen</th>
                  <th>Analiz</th>
                  <th>Seçilen</th>
                  <th>Durum</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((run) => (
                  <tr key={run.id}>
                    <td className="small">{new Date(run.started_at).toLocaleString('tr-TR')}</td>
                    <td className="small">{TRIGGER_LABELS[run.trigger] ?? run.trigger}</td>
                    <td className="small">{run.mode === 'live' ? 'canlı' : 'kayıtlı'}</td>
                    <td className="small">{run.sources.length ? run.sources.join(', ') : '—'}</td>
                    <td className="small">{run.fetched}</td>
                    <td className="small">{run.inserted}</td>
                    <td className="small">{run.updated ?? 0}</td>
                    <td className="small">{run.analyzed}</td>
                    <td className="small">{run.selected}</td>
                    <td>
                      <Badge
                        tone={
                          run.status === 'ok'
                            ? 'success'
                            : run.status === 'partial'
                              ? 'warning'
                              : 'danger'
                        }
                      >
                        {run.status}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {runs.some((run) => (run.notes ?? []).length > 0) && (
              <div className="stack" style={{ gap: 6, marginTop: 12 }}>
                {runs
                  .filter((run) => (run.notes ?? []).length > 0)
                  .slice(0, 5)
                  .map((run) => (
                    <div key={`note-${run.id}`} className="small muted">
                      {new Date(run.started_at).toLocaleString('tr-TR')} — {(run.notes ?? []).join(' · ')}
                    </div>
                  ))}
              </div>
            )}
            {runs.some((run) => run.errors.length > 0) && (
              <div className="stack" style={{ gap: 6, marginTop: 12 }}>
                {runs
                  .filter((run) => run.errors.length > 0)
                  .slice(0, 5)
                  .map((run) => (
                    <div key={`err-${run.id}`} className="small" style={{ color: 'var(--danger)' }}>
                      {new Date(run.started_at).toLocaleString('tr-TR')} — {run.errors.join(' · ')}
                    </div>
                  ))}
              </div>
            )}
          </div>
        )}
      </Card>
    </div>
  )
}
