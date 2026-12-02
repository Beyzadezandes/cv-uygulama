import { useEffect, useState } from 'react'
import { api } from '../services/api'
import { Alert, Badge, Card, EmptyState, Field } from './ui'
import type { ProxyOverview, SourceInfo } from '../types'

interface Props {
  proxy: ProxyOverview
  sources: SourceInfo[]
  onRefresh: () => Promise<void> | void
}

export default function ProxySettings({ proxy, sources, onRefresh }: Props) {
  const [logs, setLogs] = useState<import('../types').ScraperLogEntry[]>([])
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const [url, setUrl] = useState('')
  const [label, setLabel] = useState('')
  const [checkOnAdd, setCheckOnAdd] = useState(true)
  const [strategy, setStrategy] = useState(proxy.rotation_strategy)
  const [allowDirect, setAllowDirect] = useState(proxy.allow_direct)

  useEffect(() => {
    setStrategy(proxy.rotation_strategy)
    setAllowDirect(proxy.allow_direct)
  }, [proxy.rotation_strategy, proxy.allow_direct])

  const loadLogs = async () => {
    try {
      const response = await api.scraperLogs(120)
      setLogs(response.logs)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Loglar alınamadı.')
    }
  }

  useEffect(() => {
    void loadLogs()
  }, [])

  const run = async (action: () => Promise<unknown>, successMessage?: string) => {
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      await action()
      await onRefresh()
      await loadLogs()
      if (successMessage) setMessage(successMessage)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'İşlem başarısız.')
    } finally {
      setBusy(false)
    }
  }

  const addProxy = () =>
    run(async () => {
      await api.addProxy({ url, label, check: checkOnAdd })
      setUrl('')
      setLabel('')
    }, 'Proxy havuza eklendi.')

  const healthCheck = () => run(() => api.proxyHealthCheck(), 'Sağlık kontrolü tamamlandı.')

  const validateOne = (proxyUrl: string) =>
    run(() => api.validateProxy(proxyUrl), 'Proxy doğrulandı.')

  const removeProxy = (proxyUrl: string) =>
    run(() => api.removeProxy(proxyUrl), 'Proxy havuzdan çıkarıldı.')

  const toggleProxy = (proxyUrl: string, enabled: boolean) =>
    run(() => api.toggleProxy(proxyUrl, enabled))

  const saveSettings = () =>
    run(
      () => api.updateProxySettings({ rotation_strategy: strategy, allow_direct: allowDirect }),
      'Proxy ayarları kaydedildi.',
    )

  const errors = logs.filter((log) => log.level !== 'info')
  const stats = proxy.stats

  // API işlemleri maskeli adresle yapılır; sunucu ham adresi kendisi çözer.
  const handle = (entry: { url: string; masked_url: string }) => entry.masked_url || entry.url

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1 className="page-title">Proxy &amp; Scraper Ayarları</h1>
          <p className="page-desc">
            Proxy havuzu sağlık kontrolünden geçirilir; 403/429 yanıtlarında otomatik rotasyon ve
            backoff uygulanır. İstekler arasında jitter ile beklenir, hatalar loglanır ve içerik
            <span className="mono"> content_hash </span> ile tekilleştirilir.
          </p>
        </div>
        <div className="row-tight">
          <Badge tone={proxy.settings.live_enabled ? 'success' : 'default'}>
            Canlı çekim {proxy.settings.live_enabled ? 'açık' : 'kapalı'}
          </Badge>
          <Badge tone={proxy.allow_direct ? 'default' : 'accent'}>
            Doğrudan bağlantı {proxy.allow_direct ? 'izinli' : 'kapalı'}
          </Badge>
          <button className="btn btn-sm" type="button" disabled={busy} onClick={healthCheck}>
            {busy ? <span className="spinner" /> : null}
            Sağlık Kontrolü
          </button>
          <button
            className="btn btn-sm btn-ghost"
            type="button"
            onClick={() => {
              void loadLogs()
              void onRefresh()
            }}
          >
            Yenile
          </button>
        </div>
      </div>

      {message && <Alert kind="success">{message}</Alert>}
      {error && <Alert kind="error">{error}</Alert>}

      <div className="grid grid-4">
        <Card>
          <p className="section-title">Havuz</p>
          <div className="score-pill high">
            {stats.enabled}
            <small>/{stats.total} aktif</small>
          </div>
          <p className="small muted" style={{ margin: '6px 0 0' }}>
            {stats.healthy} sağlıklı · {stats.in_cooldown} beklemede
          </p>
        </Card>
        <Card>
          <p className="section-title">İstek</p>
          <div className="score-pill">{stats.requests}</div>
          <p className="small muted" style={{ margin: '6px 0 0' }}>
            {stats.success_count} başarılı · {stats.failure_count} hatalı
          </p>
        </Card>
        <Card>
          <p className="section-title">Başarı oranı</p>
          <div className={`score-pill ${stats.success_rate >= 0.8 ? 'high' : stats.success_rate >= 0.5 ? 'mid' : 'low'}`}>
            {Math.round(stats.success_rate * 100)}
            <small>%</small>
          </div>
          <p className="small muted" style={{ margin: '6px 0 0' }}>
            {stats.rotations} rotasyon · {stats.blocks} engelleme
          </p>
        </Card>
        <Card>
          <p className="section-title">Gecikme</p>
          <div className="score-pill">
            {stats.avg_latency_ms !== null ? Math.round(stats.avg_latency_ms) : '—'}
            <small>ms</small>
          </div>
          <p className="small muted" style={{ margin: '6px 0 0' }}>
            ortalama proxy gecikmesi
          </p>
        </Card>
      </div>

      <div className="split">
        <div className="stack">
          <Card title="Proxy ekle" subtitle="host:port, http://host:port veya socks5://kullanici:sifre@host:port">
            <div className="stack">
              <Field label="Proxy adresi">
                <input
                  className="input"
                  value={url}
                  placeholder="http://proxy.example.com:8080"
                  onChange={(e) => setUrl(e.target.value)}
                />
              </Field>
              <Field label="Etiket (opsiyonel)">
                <input
                  className="input"
                  value={label}
                  placeholder="ör. TR-ISP-1"
                  onChange={(e) => setLabel(e.target.value)}
                />
              </Field>
              <label className="row-tight small">
                <input
                  type="checkbox"
                  checked={checkOnAdd}
                  onChange={(e) => setCheckOnAdd(e.target.checked)}
                />
                Eklendikten sonra sağlık kontrolü yap
              </label>
              <button
                className="btn btn-primary"
                type="button"
                disabled={busy || url.trim().length < 3}
                onClick={addProxy}
              >
                {busy ? <span className="spinner" /> : null}
                Havuza Ekle
              </button>
            </div>
          </Card>

          <Card title="Havuz ayarları">
            <div className="stack">
              <Field label="Rotasyon stratejisi">
                <select
                  className="select"
                  value={strategy}
                  onChange={(e) => setStrategy(e.target.value)}
                >
                  <option value="random">Rastgele</option>
                  <option value="round_robin">Sırayla (round-robin)</option>
                  <option value="least_failures">En az hataya sahip</option>
                </select>
              </Field>
              <label className="row-tight small">
                <input
                  type="checkbox"
                  checked={allowDirect}
                  onChange={(e) => setAllowDirect(e.target.checked)}
                />
                Doğrudan bağlantıya izin ver (kapalıyken trafik yalnızca proxy üzerinden akar)
              </label>
              <button className="btn" type="button" disabled={busy} onClick={saveSettings}>
                Ayarları Kaydet
              </button>
              <p className="small muted" style={{ margin: 0 }}>
                Sağlık kontrolü hedefi: <span className="mono">{proxy.health_url}</span>
              </p>
            </div>
          </Card>

          <Card title="İstek ve kaynak ayarları" subtitle="Ortam değişkenlerinden okunur.">
            <dl className="kv">
              <dt>İstek aralığı</dt>
              <dd>
                {proxy.settings.min_delay_seconds} – {proxy.settings.max_delay_seconds} sn (jitter)
              </dd>
              <dt>Azami deneme</dt>
              <dd>{proxy.settings.max_retries}</dd>
              <dt>Zaman aşımı</dt>
              <dd>{proxy.settings.timeout_seconds} sn</dd>
              <dt>Backoff tabanı</dt>
              <dd>{proxy.settings.backoff_base_seconds} sn (üstel)</dd>
              <dt>Detay çekimi</dt>
              <dd>ilan başına en fazla {proxy.settings.detail_fetch_limit} sayfa</dd>
              <dt>LinkedIn</dt>
              <dd>{proxy.settings.enable_linkedin ? 'açık' : 'kapalı'}</dd>
              <dt>İstatistik kalıcılığı</dt>
              <dd>{proxy.settings.persist_stats ? 'açık' : 'kapalı'}</dd>
              <dt>Canlı kaynaklar</dt>
              <dd>
                <div className="row-tight">
                  {proxy.live_allowed_sources.map((key) => (
                    <Badge key={key} tone="accent">
                      {sources.find((s) => s.key === key)?.display_name ?? key}
                    </Badge>
                  ))}
                </div>
              </dd>
            </dl>
          </Card>
        </div>

        <Card title="Proxy havuzu" subtitle={`${proxy.proxies.length} kayıt`} bodyless>
          <div className="card-body stack" style={{ gap: 10 }}>
            {proxy.proxies.map((entry) => (
              <div
                key={handle(entry)}
                style={{
                  border: '1px solid var(--border)',
                  borderRadius: 'var(--radius-sm)',
                  padding: '10px 12px',
                }}
              >
                <div className="spread">
                  <div style={{ minWidth: 0 }}>
                    <div className="small" style={{ fontWeight: 600 }}>
                      {entry.label || entry.masked_url || entry.url}
                    </div>
                    <div className="mono small muted truncate" title={entry.masked_url || entry.url}>
                      {entry.masked_url || entry.url}
                    </div>
                  </div>
                  <div className="row-tight">
                    <button
                      className="btn btn-sm"
                      type="button"
                      disabled={busy || entry.is_direct}
                      onClick={() => validateOne(handle(entry))}
                    >
                      Doğrula
                    </button>
                    <button
                      className="btn btn-sm"
                      type="button"
                      disabled={busy || entry.is_direct}
                      onClick={() => removeProxy(handle(entry))}
                    >
                      Kaldır
                    </button>
                    <button
                      className="btn btn-sm"
                      type="button"
                      disabled={busy || entry.is_direct}
                      onClick={() => toggleProxy(handle(entry), !entry.enabled)}
                    >
                      {entry.enabled ? 'Pasif Yap' : 'Aktif Yap'}
                    </button>
                  </div>
                </div>
                <div className="row-tight" style={{ marginTop: 6 }}>
                  <Badge tone={entry.healthy ? 'success' : 'danger'}>
                    {entry.healthy ? 'sağlıklı' : 'kararsız'}
                  </Badge>
                  <Badge tone={entry.enabled ? 'accent' : 'default'}>
                    {entry.enabled ? 'aktif' : 'pasif'}
                  </Badge>
                  {entry.in_cooldown && <Badge tone="warning">beklemede</Badge>}
                  {entry.is_direct && <Badge>doğrudan</Badge>}
                  {entry.origin === 'env' && <Badge>env</Badge>}
                  <Badge>başarılı: {entry.success_count}</Badge>
                  <Badge tone="warning">hata: {entry.failure_count}</Badge>
                  <Badge>başarı: %{Math.round(entry.success_rate * 100)}</Badge>
                  {entry.avg_latency_ms !== null && <Badge>{Math.round(entry.avg_latency_ms)} ms</Badge>}
                </div>
                {entry.last_error && (
                  <div className="small" style={{ color: 'var(--danger)', marginTop: 6 }}>
                    {entry.last_error}
                  </div>
                )}
              </div>
            ))}
          </div>
        </Card>
      </div>

      <Card
        title="Son çalışma logları"
        subtitle={`${logs.length} kayıt · ${errors.length} hata/uyarı`}
        actions={
          <button className="btn btn-sm btn-ghost" type="button" onClick={() => void loadLogs()}>
            Logları Yenile
          </button>
        }
        bodyless
      >
        {logs.length === 0 ? (
          <EmptyState message="Henüz scraper çalışması yok. Canlı çekimi etkinleştirip bir çekim başlatın." />
        ) : (
          <div className="card-body scroll-y">
            {logs.map((log, index) => (
              <div key={`${log.timestamp}-${index}`} className="log-line">
                <span className="muted">{log.timestamp}</span>
                <span className="muted">{log.source}</span>
                <span className={log.level === 'error' ? 'log-error' : log.level === 'warning' ? 'log-warning' : ''}>
                  {log.message}
                  {log.proxy && log.proxy !== 'direct' ? ` · proxy=${log.proxy}` : ''}
                  {log.status_code ? ` · HTTP ${log.status_code}` : ''}
                  {log.duration_ms !== null ? ` · ${Math.round(log.duration_ms)} ms` : ''}
                </span>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  )
}
