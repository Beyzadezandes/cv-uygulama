import { useEffect, useState } from 'react'
import { api } from '../services/api'
import { Alert, Badge, Card, EmptyState } from './ui'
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

  const healthCheck = async () => {
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      await api.proxyHealthCheck()
      await onRefresh()
      setMessage('Proxy sağlık kontrolü tamamlandı.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sağlık kontrolü başarısız.')
    } finally {
      setBusy(false)
    }
  }

  const toggle = async (url: string, enabled: boolean) => {
    setBusy(true)
    try {
      await api.toggleProxy(url, enabled)
      await onRefresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Proxy güncellenemedi.')
    } finally {
      setBusy(false)
    }
  }

  const errors = logs.filter((log) => log.level !== 'info')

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

      <div className="grid grid-2">
        <Card title="Proxy havuzu" subtitle={`${proxy.proxies.length} kayıt`}>
          <div className="stack" style={{ gap: 10 }}>
            {proxy.proxies.map((entry) => (
              <div
                key={entry.url}
                className="spread"
                style={{
                  border: '1px solid var(--border)',
                  borderRadius: 'var(--radius-sm)',
                  padding: '10px 12px',
                }}
              >
                <div style={{ minWidth: 0 }}>
                  <div className="mono small truncate" title={entry.url}>
                    {entry.url}
                  </div>
                  <div className="row-tight" style={{ marginTop: 6 }}>
                    <Badge tone={entry.healthy ? 'success' : 'danger'}>
                      {entry.healthy ? 'sağlıklı' : 'kararsız'}
                    </Badge>
                    <Badge tone={entry.enabled ? 'accent' : 'default'}>
                      {entry.enabled ? 'aktif' : 'pasif'}
                    </Badge>
                    <Badge>başarılı: {entry.success_count}</Badge>
                    <Badge tone="warning">hata: {entry.failure_count}</Badge>
                    {entry.avg_latency_ms !== null && (
                      <Badge>{Math.round(entry.avg_latency_ms)} ms</Badge>
                    )}
                  </div>
                  {entry.last_error && (
                    <div className="small" style={{ color: 'var(--danger)', marginTop: 6 }}>
                      {entry.last_error}
                    </div>
                  )}
                </div>
                <button
                  className="btn btn-sm"
                  type="button"
                  disabled={busy}
                  onClick={() => toggle(entry.url, !entry.enabled)}
                >
                  {entry.enabled ? 'Pasif Yap' : 'Aktif Yap'}
                </button>
              </div>
            ))}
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
