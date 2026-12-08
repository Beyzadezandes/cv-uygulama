import { useCallback, useEffect, useMemo, useState } from 'react'
import { api } from '../services/api'
import type { AdminOverview, AdminUserView, DispatchLogView, ScraperLogEntry } from '../types'
import { Alert, Badge, Card, CHANNEL_LABELS, DELIVERY_LABELS, EmptyState, Spinner } from './ui'
import { IconAlert, IconDatabase, IconRefresh, IconShield, IconTrash } from './icons'

const TABLE_LABELS: Record<string, string> = {
  job_postings: 'İlanlar',
  job_analyses: 'Uyum analizleri',
  job_selections: 'AI seçim kararları',
  tailored_applications: 'İlana özel başvurular',
  generated_cvs: 'Üretilen CV kayıtları',
  dispatch_logs: 'Aktarım logları',
  scrape_runs: 'Toplama turları',
  base_cv: 'Referans Ana CV',
  users: 'Kullanıcı hesapları',
  sessions: 'Açık oturumlar',
  app_settings: 'Uygulama ayarları',
}

const CHECK_TONE = { ok: 'success', info: 'accent', warning: 'warning' } as const
const CHECK_LABEL = { ok: 'Tamam', info: 'Bilgi', warning: 'Dikkat' } as const
const LOG_TONE = { info: 'default', warning: 'warning', error: 'danger' } as const

function formatSize(bytes: number): string {
  if (bytes <= 0) return '0 KB'
  if (bytes >= 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`
  return `${Math.max(1, Math.round(bytes / 1024))} KB`
}

function formatUptime(seconds: number): string {
  const days = Math.floor(seconds / 86400)
  const hours = Math.floor((seconds % 86400) / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  if (days > 0) return `${days} g ${hours} sa`
  if (hours > 0) return `${hours} sa ${minutes} dk`
  return `${Math.max(1, minutes)} dk`
}

function formatDate(iso: string): string {
  const date = new Date(iso)
  return Number.isNaN(date.getTime())
    ? iso || '—'
    : date.toLocaleString('tr-TR', { dateStyle: 'short', timeStyle: 'short' })
}

export default function AdminPanel({
  currentUserId,
  offline,
  refreshKey,
  onDataChanged,
}: {
  currentUserId: string
  offline: boolean
  refreshKey: number
  onDataChanged: () => void
}) {
  const [data, setData] = useState<AdminOverview | null>(null)
  const [scraperLogs, setScraperLogs] = useState<ScraperLogEntry[]>([])
  const [dispatchLogs, setDispatchLogs] = useState<DispatchLogView[]>([])
  const [users, setUsers] = useState<AdminUserView[]>([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const load = useCallback(async () => {
    try {
      const [overview, userList, scraper, dispatch] = await Promise.all([
        api.adminOverview(),
        api.adminUsers(),
        api.scraperLogs(8),
        api.logs({ limit: 8 }),
      ])
      setData(overview)
      setUsers(userList)
      setScraperLogs(scraper.logs)
      setDispatchLogs(dispatch)
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Yönetim bilgileri yüklenemedi.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load, refreshKey])

  const run = async (key: string, action: () => Promise<{ message: string }>, changesData = false) => {
    setBusy(key)
    setNotice(null)
    setError(null)
    try {
      const result = await action()
      setNotice(result.message)
      if (changesData) onDataChanged()
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'İşlem tamamlanamadı.')
    } finally {
      setBusy(null)
    }
  }

  const backup = () => run('backup', () => api.adminBackup())
  const vacuum = () =>
    run('vacuum', async () => {
      const result = await api.adminVacuum()
      return {
        message: `${result.message} ${formatSize(result.size_before_bytes)} → ${formatSize(result.size_after_bytes)}`,
      }
    })
  const clearDemo = () => {
    if (!data || data.demo_jobs === 0) return
    const ok = window.confirm(
      `${data.demo_jobs} demo ilan silinecek. Gerçek ilanlar ve başvurularınız korunur. Devam edilsin mi?`,
    )
    if (ok) void run('demo', () => api.clearDemoJobs(), true)
  }

  const changeRole = (target: AdminUserView) => {
    const next = target.role === 'admin' ? 'user' : 'admin'
    const ok = window.confirm(
      next === 'admin'
        ? `${target.email} geliştirici (admin) yapılsın mı? Yönetim Paneline, proxy ve sistem ayarlarına erişebilecek.`
        : `${target.email} normal kullanıcı yapılsın mı? Açık oturumları kapatılacak.`,
    )
    if (ok) void run(`role-${target.id}`, async () => {
      await api.adminUpdateUser(target.id, { role: next })
      return { message: `${target.email} artık ${next === 'admin' ? 'geliştirici' : 'kullanıcı'}.` }
    })
  }

  const toggleActive = (target: AdminUserView) => {
    const next = !target.is_active
    if (!next && !window.confirm(`${target.email} devre dışı bırakılsın mı? Giriş yapamayacak; verileri silinmez.`)) return
    void run(`active-${target.id}`, async () => {
      await api.adminUpdateUser(target.id, { is_active: next })
      return { message: `${target.email} ${next ? 'etkinleştirildi' : 'devre dışı bırakıldı'}.` }
    })
  }

  const removeUser = (target: AdminUserView) => {
    const ok = window.confirm(
      `${target.email} hesabı KALICI olarak silinsin mi?\n\nAna CV’si, başvuruları ve üretilen CV PDF’leri de silinir. Bu işlem geri alınamaz.`,
    )
    if (ok) void run(`delete-${target.id}`, () => api.adminDeleteUser(target.id))
  }

  const totals = useMemo(() => {
    if (!data) return { records: 0, warnings: 0 }
    return {
      records: Object.values(data.table_counts).reduce((sum, n) => sum + n, 0),
      warnings: data.checks.filter((c) => c.level === 'warning').length,
    }
  }, [data])

  const settingGroups = useMemo(() => {
    const groups = new Map<string, AdminOverview['settings']>()
    for (const item of data?.settings ?? []) {
      groups.set(item.group, [...(groups.get(item.group) ?? []), item])
    }
    return [...groups.entries()]
  }, [data])

  if (loading) {
    return (
      <div className="row">
        <Spinner /> <span className="muted">Yönetim bilgileri yükleniyor…</span>
      </div>
    )
  }

  if (!data) {
    return <Alert kind={offline ? 'warning' : 'error'}>{error ?? 'Yönetim paneli için backend bağlantısı gerekiyor.'}</Alert>
  }

  return (
    <div className="stack admin">
      <div className="page-head">
        <div>
          <h1 className="page-title">Yönetim Paneli</h1>
          <p className="page-desc">
            Sistem durumu, güvenlik denetimleri, veri envanteri ve bakım işlemleri. Ayarlar .env dosyasından okunur;
            gizli değerler burada hiçbir zaman gösterilmez.
          </p>
        </div>
        <button className="btn btn-sm" type="button" onClick={() => void load()} disabled={busy !== null}>
          <IconRefresh /> Yenile
        </button>
      </div>

      {error && <Alert kind="error">{error}</Alert>}
      {notice && <Alert kind="success">{notice}</Alert>}

      <div className="stat-grid">
        {[
          {
            tone: 'violet',
            icon: <IconRefresh />,
            label: 'Çalışma süresi',
            value: formatUptime(data.uptime_seconds),
            delta: `sürüm ${data.version} · ${data.app_env}`,
          },
          {
            tone: 'blue',
            icon: <IconDatabase />,
            label: 'Veritabanı',
            value: formatSize(data.database_size_bytes + data.wal_size_bytes),
            delta: `WAL ${formatSize(data.wal_size_bytes)}`,
          },
          {
            tone: 'pink',
            icon: <IconDatabase />,
            label: 'Toplam kayıt',
            value: totals.records.toLocaleString('tr-TR'),
            delta: `${data.demo_jobs} demo ilan`,
          },
          {
            tone: 'fuchsia',
            icon: totals.warnings ? <IconAlert /> : <IconShield />,
            label: 'Güvenlik',
            value: totals.warnings ? `${totals.warnings} uyarı` : 'Sorun yok',
            delta: `${data.checks.length} denetim`,
          },
        ].map((card) => (
          <section key={card.label} className="card stat">
            <div className={`stat-icon ${card.tone}`}>{card.icon}</div>
            <div>
              <div className="stat-label">{card.label}</div>
              <div className="stat-value-row" style={{ marginTop: 6 }}>
                <span className="stat-value">{card.value}</span>
                <span className="delta">{card.delta}</span>
              </div>
            </div>
          </section>
        ))}
      </div>

      <Card
        title="Kullanıcılar"
        subtitle="Kayıt olan herkes normal kullanıcıdır. Geliştirici (admin) rolü buradan veya komut satırından verilir."
        bodyless
      >
        {users.length === 0 ? (
          <EmptyState message="Henüz kullanıcı yok." />
        ) : (
          <div className="gcv-table-wrap">
            <table className="table admin-users">
              <thead>
                <tr>
                  <th>Kullanıcı</th>
                  <th>Rol</th>
                  <th>Durum</th>
                  <th>Ana CV</th>
                  <th style={{ textAlign: 'right' }}>Başvuru</th>
                  <th style={{ textAlign: 'right' }}>Oturum</th>
                  <th>Son giriş</th>
                  <th style={{ textAlign: 'right' }}>İşlemler</th>
                </tr>
              </thead>
              <tbody>
                {users.map((item) => {
                  const self = item.id === currentUserId
                  return (
                    <tr key={item.id}>
                      <td>
                        <div>{item.display_name || '—'}{self && <span className="small muted"> (siz)</span>}</div>
                        <div className="small muted">{item.email}</div>
                      </td>
                      <td>
                        <Badge tone={item.role === 'admin' ? 'accent' : 'default'}>
                          {item.role === 'admin' ? 'Geliştirici' : 'Kullanıcı'}
                        </Badge>
                      </td>
                      <td>
                        <Badge tone={item.is_active ? 'success' : 'warning'}>{item.is_active ? 'etkin' : 'devre dışı'}</Badge>
                      </td>
                      <td className="small">{item.has_base_cv ? 'var' : 'yok'}</td>
                      <td style={{ textAlign: 'right' }}>{item.applications}</td>
                      <td style={{ textAlign: 'right' }}>{item.active_sessions}</td>
                      <td className="small muted">{item.last_login_at ? formatDate(item.last_login_at) : '—'}</td>
                      <td>
                        <div className="row-tight" style={{ justifyContent: 'flex-end' }}>
                          <button
                            className="btn btn-sm"
                            type="button"
                            disabled={self || busy !== null}
                            onClick={() => changeRole(item)}
                          >
                            {item.role === 'admin' ? 'Kullanıcı yap' : 'Geliştirici yap'}
                          </button>
                          <button
                            className="btn btn-sm"
                            type="button"
                            disabled={self || busy !== null}
                            onClick={() => toggleActive(item)}
                          >
                            {item.is_active ? 'Devre dışı bırak' : 'Etkinleştir'}
                          </button>
                          <button
                            className="btn btn-sm btn-danger"
                            type="button"
                            disabled={self || busy !== null}
                            onClick={() => removeUser(item)}
                            aria-label={`${item.email} hesabını sil`}
                          >
                            <IconTrash />
                          </button>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <div className="grid grid-2" style={{ alignItems: 'start' }}>
        <Card title="Güvenlik denetimleri" subtitle="Yapılandırmanın anlık değerlendirmesi">
          <ul className="admin-checks">
            {data.checks.map((check) => (
              <li key={check.key} className={`admin-check admin-check-${check.level}`}>
                <div className="row" style={{ justifyContent: 'space-between' }}>
                  <strong>{check.label}</strong>
                  <Badge tone={CHECK_TONE[check.level]}>{CHECK_LABEL[check.level]}</Badge>
                </div>
                {check.detail && <p className="small muted admin-check-detail">{check.detail}</p>}
              </li>
            ))}
          </ul>
          <div className="divider" />
          <div className="section-title">Erişim izinleri</div>
          <dl className="kv">
            <dt>Ana makineler</dt>
            <dd className="row-tight">
              {data.allowed_hosts.map((host) => (
                <code key={host} className="admin-pill mono">
                  {host}
                </code>
              ))}
            </dd>
            <dt>Arayüz adresleri</dt>
            <dd className="row-tight">
              {data.allowed_origins.map((origin) => (
                <code key={origin} className="admin-pill mono">
                  {origin}
                </code>
              ))}
            </dd>
          </dl>
        </Card>

        <Card title="Bakım" subtitle="Veritabanı yedeği, sıkıştırma ve demo temizliği">
          <div className="admin-actions">
            <div className="admin-action">
              <div>
                <strong>Yedek al</strong>
                <p className="small muted">Çalışırken tutarlı bir kopya alır: data/backups</p>
              </div>
              <button className="btn btn-sm btn-primary" type="button" disabled={busy !== null || offline} onClick={backup}>
                {busy === 'backup' ? <Spinner /> : <IconDatabase />} Yedek al
              </button>
            </div>
            <div className="admin-action">
              <div>
                <strong>Sıkıştır (VACUUM)</strong>
                <p className="small muted">Silinen kayıtlardan kalan boş alanı geri kazanır; veri değişmez.</p>
              </div>
              <button className="btn btn-sm" type="button" disabled={busy !== null || offline} onClick={vacuum}>
                {busy === 'vacuum' ? <Spinner /> : <IconRefresh />} Sıkıştır
              </button>
            </div>
            <div className="admin-action">
              <div>
                <strong>Demo ilanları sil</strong>
                <p className="small muted">
                  {data.demo_jobs ? `${data.demo_jobs} demo ilan var. Gerçek ilanlar korunur.` : 'Demo ilan yok.'}
                </p>
              </div>
              <button
                className="btn btn-sm btn-danger"
                type="button"
                disabled={busy !== null || offline || data.demo_jobs === 0}
                onClick={clearDemo}
              >
                {busy === 'demo' ? <Spinner /> : <IconTrash />} Sil
              </button>
            </div>
          </div>
          <div className="divider" />
          <div className="section-title">Son yedekler</div>
          {data.backups.length === 0 ? (
            <p className="small muted" style={{ margin: 0 }}>
              Henüz yedek alınmadı.
            </p>
          ) : (
            <table className="table">
              <tbody>
                {data.backups.slice(0, 5).map((item) => (
                  <tr key={item.name}>
                    <td className="mono">{item.name}</td>
                    <td className="muted">{formatSize(item.size_bytes)}</td>
                    <td className="muted">{formatDate(item.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      </div>

      <div className="grid grid-2" style={{ alignItems: 'start' }}>
        <Card title="Veri envanteri" subtitle={<span className="mono">{data.database_path}</span>} bodyless>
          <table className="table">
            <thead>
              <tr>
                <th>Tablo</th>
                <th style={{ textAlign: 'right' }}>Kayıt</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(data.table_counts).map(([table, count]) => (
                <tr key={table}>
                  <td>
                    {TABLE_LABELS[table] ?? table} <span className="small muted mono">{table}</span>
                  </td>
                  <td style={{ textAlign: 'right' }}>{count.toLocaleString('tr-TR')}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="card-body">
            <div className="section-title">Dosya klasörleri</div>
            <table className="table">
              <tbody>
                {data.folders.map((folder) => (
                  <tr key={folder.key} title={folder.path}>
                    <td>{folder.label}</td>
                    <td className="muted">{folder.files} dosya</td>
                    <td className="muted" style={{ textAlign: 'right' }}>
                      {formatSize(folder.size_bytes)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card title="Yapılandırma" subtitle="Salt okunur. Değiştirmek için .env dosyasını düzenleyip uygulamayı yeniden başlatın.">
          <div className="stack" style={{ gap: 12 }}>
            {settingGroups.map(([group, items]) => (
              <div key={group}>
                <div className="section-title">{group}</div>
                <dl className="kv admin-kv">
                  {items.map((item) => (
                    <div key={item.key} style={{ display: 'contents' }}>
                      <dt className="mono">{item.key}</dt>
                      <dd>
                        {item.secret ? (
                          <Badge tone={item.value === 'ayarlı' ? 'success' : 'default'}>{item.value}</Badge>
                        ) : (
                          <span className="truncate" title={item.value}>
                            {item.value}
                          </span>
                        )}
                      </dd>
                    </div>
                  ))}
                </dl>
              </div>
            ))}
            <p className="small muted" style={{ margin: 0 }}>
              Python {data.python_version} · {data.platform} · başlangıç {formatDate(data.started_at)}
            </p>
          </div>
        </Card>
      </div>

      <div className="grid grid-2" style={{ alignItems: 'start' }}>
        <Card title="Son scraper etkinlikleri" bodyless>
          {scraperLogs.length === 0 ? (
            <EmptyState message="Bu oturumda henüz ilan çekimi yapılmadı." />
          ) : (
            <table className="table">
              <tbody>
                {scraperLogs.map((log, index) => (
                  <tr key={`${log.timestamp}-${index}`}>
                    <td className="muted small">{formatDate(log.timestamp)}</td>
                    <td>{log.source}</td>
                    <td>
                      <Badge tone={LOG_TONE[log.level]}>{log.level}</Badge>
                    </td>
                    <td className="small">{log.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>

        <Card title="Son aktarımlar" bodyless>
          {dispatchLogs.length === 0 ? (
            <EmptyState message="Henüz onaylanmış bir başvuru aktarımı yok." />
          ) : (
            <table className="table">
              <tbody>
                {dispatchLogs.map((log) => (
                  <tr key={log.id}>
                    <td className="muted small">{formatDate(log.dispatched_at)}</td>
                    <td>
                      {log.job_title || '—'} <span className="small muted">{log.job_company}</span>
                    </td>
                    <td className="small">{CHANNEL_LABELS[log.channel] ?? log.channel}</td>
                    <td>
                      <Badge tone={log.delivery_status === 'failed' ? 'danger' : log.delivery_status === 'sent' ? 'success' : 'default'}>
                        {DELIVERY_LABELS[log.delivery_status] ?? log.delivery_status}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      </div>
    </div>
  )
}
