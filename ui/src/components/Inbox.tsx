import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { api } from '../services/api'
import type { InboxCategory, InboxMessage, InboxSettings, InboxStatus } from '../types'
import { Alert, Badge, Card, EmptyState, Field, Spinner } from './ui'

const DEFAULTS: InboxSettings = {
  enabled: false,
  host: '',
  port: 993,
  use_ssl: true,
  username: '',
  folder: 'INBOX',
  interval_minutes: 15,
  track_replies: true,
  import_job_alerts: true,
}

/** Yaygın sağlayıcılar: sunucu adresi tek tıkla doldurulur. */
const PRESETS: { label: string; host: string }[] = [
  { label: 'Gmail', host: 'imap.gmail.com' },
  { label: 'Outlook / Hotmail', host: 'outlook.office365.com' },
  { label: 'Yandex', host: 'imap.yandex.com' },
  { label: 'iCloud', host: 'imap.mail.me.com' },
]

const CATEGORY: Record<InboxCategory, { label: string; tone: 'success' | 'danger' | 'accent' | 'default' | 'warning' }> = {
  interview: { label: 'Mülakat daveti', tone: 'success' },
  rejection: { label: 'Olumsuz yanıt', tone: 'danger' },
  received: { label: 'Başvuru alındı', tone: 'accent' },
  other: { label: 'Yanıt', tone: 'default' },
  alert: { label: 'İlan e-postası', tone: 'warning' },
}

function formatDate(iso: string): string {
  if (!iso) return '—'
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString('tr-TR', { dateStyle: 'medium', timeStyle: 'short' })
}

export default function Inbox({ onJobsChanged }: { onJobsChanged?: () => void }) {
  const [status, setStatus] = useState<InboxStatus | null>(null)
  const [draft, setDraft] = useState<InboxSettings>(DEFAULTS)
  const [password, setPassword] = useState('')
  const [messages, setMessages] = useState<InboxMessage[]>([])
  const [busy, setBusy] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    try {
      const [next, list] = await Promise.all([api.inbox(), api.inboxMessages(50)])
      setStatus(next)
      setDraft(next.settings)
      setMessages(list)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Gelen kutusu ayarları yüklenemedi.')
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const run = async (key: string, action: () => Promise<string>) => {
    setBusy(key)
    setNotice(null)
    setError(null)
    try {
      setNotice(await action())
    } catch (err) {
      setError(err instanceof Error ? err.message : 'İşlem tamamlanamadı.')
    } finally {
      setBusy(null)
    }
  }

  const save = (event: FormEvent) => {
    event.preventDefault()
    void run('save', async () => {
      const next = await api.saveInbox({ ...draft, password })
      setPassword('')
      setStatus(next)
      setDraft(next.settings)
      return next.settings.enabled ? 'Kaydedildi. Gelen kutusu düzenli aralıklarla kontrol edilecek.' : 'Kaydedildi.'
    })
  }

  const check = () =>
    void run('check', async () => {
      const result = await api.checkInbox()
      await load()
      if (result.jobs_added > 0) onJobsChanged?.()
      if (!result.ok) throw new Error(result.message)
      return result.message
    })

  const test = () =>
    void run('test', async () => {
      const result = await api.testInbox()
      if (!result.ok) throw new Error(result.message)
      return result.message
    })

  const forget = () => {
    if (!window.confirm('IMAP hesabı ve kayıtlı parola silinsin mi? Daha önce eşleşen iletiler listede kalır.')) return
    void run('forget', async () => {
      const next = await api.forgetInbox()
      setStatus(next)
      setDraft(next.settings)
      return 'IMAP hesabı ve parola silindi.'
    })
  }

  const set = <K extends keyof InboxSettings>(key: K, value: InboxSettings[K]) => setDraft((d) => ({ ...d, [key]: value }))
  const configured = Boolean(status?.settings.host && status?.has_password)

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <div className="page-kicker">Otomasyon · E-posta</div>
          <h1 className="page-title">Gelen kutusu (IMAP)</h1>
          <p className="page-desc">
            E-posta hesabınızı salt okunur bağlayın: işverenlerden gelen yanıtlar başvurularınızla eşleşir, kariyer
            sitelerinin ilan e-postaları listenize eklenir. Hiçbir e-posta silinmez, işaretlenmez ya da gönderilmez;
            parolanız şifreli saklanır.
          </p>
        </div>
      </div>
      <Card
        title="E-posta gelen kutusu (IMAP)"
        subtitle="İşverenlerden gelen yanıtları başvurularınızla eşleştirir; kariyer sitelerinin ilan e-postalarındaki ilanları listeye ekler."
      >
        <div className="stack">
          <Alert kind="info">
            Kutunuz yalnızca okunur: e-posta gönderilmez, silinmez, okunmuş işaretlenmez. Bu iki türe girmeyen kişisel
            e-postalarınız kaydedilmez. Parolanız şifreli saklanır ve bir daha gösterilmez. Gmail ve Outlook için hesap
            parolası yerine <strong>uygulama parolası</strong> oluşturun.
          </Alert>
          {notice && <Alert kind="success">{notice}</Alert>}
          {error && <Alert kind="error">{error}</Alert>}
          {status?.last_error && !error && <Alert kind="warning">Son kontrol hatası: {status.last_error}</Alert>}

          <form className="stack" onSubmit={save}>
            <div className="row-tight">
              <span className="small muted">Hızlı seçim:</span>
              {PRESETS.map((preset) => (
                <button
                  key={preset.host}
                  type="button"
                  className={`chip-toggle ${draft.host === preset.host ? 'on' : ''}`}
                  onClick={() => setDraft((d) => ({ ...d, host: preset.host, port: 993, use_ssl: true }))}
                >
                  {preset.label}
                </button>
              ))}
            </div>
            <div className="grid grid-3">
              <Field label="IMAP sunucusu">
                <input
                  className="input"
                  value={draft.host}
                  placeholder="imap.ornek.com"
                  onChange={(e) => set('host', e.target.value)}
                />
              </Field>
              <Field label="Bağlantı">
                <select
                  className="select"
                  value={draft.use_ssl ? '993' : '143'}
                  onChange={(e) => {
                    const ssl = e.target.value === '993'
                    setDraft((d) => ({ ...d, use_ssl: ssl, port: ssl ? 993 : 143 }))
                  }}
                >
                  <option value="993">993 · SSL/TLS</option>
                  <option value="143">143 · STARTTLS</option>
                </select>
              </Field>
              <Field label="Klasör">
                <input className="input" value={draft.folder} onChange={(e) => set('folder', e.target.value)} />
              </Field>
              <Field label="Kullanıcı adı (e-posta)">
                <input
                  className="input"
                  value={draft.username}
                  autoComplete="off"
                  onChange={(e) => set('username', e.target.value)}
                />
              </Field>
              <Field label="Parola" hint={status?.has_password ? 'Kayıtlı. Değiştirmek için yenisini yazın.' : 'Uygulama parolası önerilir.'}>
                <input
                  className="input"
                  type="password"
                  value={password}
                  autoComplete="new-password"
                  placeholder={status?.has_password ? '••••••••' : ''}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </Field>
              <Field label="Kontrol aralığı (dakika)">
                <input
                  className="input"
                  type="number"
                  min={5}
                  max={1440}
                  value={draft.interval_minutes}
                  onChange={(e) => set('interval_minutes', Math.max(5, Number(e.target.value) || 15))}
                />
              </Field>
            </div>
            <div className="row">
              <label className="row-tight">
                <input type="checkbox" checked={draft.track_replies} onChange={(e) => set('track_replies', e.target.checked)} />
                <span>Başvuru yanıtlarını izle</span>
              </label>
              <label className="row-tight">
                <input
                  type="checkbox"
                  checked={draft.import_job_alerts}
                  onChange={(e) => set('import_job_alerts', e.target.checked)}
                />
                <span>İlan e-postalarını içe al</span>
              </label>
              <label className="row-tight">
                <input type="checkbox" checked={draft.enabled} onChange={(e) => set('enabled', e.target.checked)} />
                <span>Otomatik kontrol açık</span>
              </label>
            </div>
            <div className="row">
              <button className="btn btn-primary btn-sm" type="submit" disabled={busy !== null}>
                {busy === 'save' && <Spinner />} Kaydet
              </button>
              <button className="btn btn-sm" type="button" disabled={busy !== null || !configured} onClick={test}>
                {busy === 'test' && <Spinner />} Bağlantıyı dene
              </button>
              <button className="btn btn-sm" type="button" disabled={busy !== null || !configured} onClick={check}>
                {busy === 'check' && <Spinner />} Şimdi kontrol et
              </button>
              {configured && (
                <button className="btn btn-sm btn-danger" type="button" disabled={busy !== null} onClick={forget}>
                  Hesabı kaldır
                </button>
              )}
              <span className="spacer" />
              {status?.last_check_at && (
                <span className="small muted">
                  Son kontrol: {formatDate(status.last_check_at)}
                  {status.last_result ? ` · ${status.last_result}` : ''}
                </span>
              )}
            </div>
          </form>
        </div>
      </Card>

      <Card
        title={`Gelen yanıtlar ve ilan e-postaları (${messages.length})`}
        subtitle={`${status?.replies ?? 0} başvuru yanıtı · ${status?.job_alerts ?? 0} ilan e-postası`}
        bodyless
      >
        {messages.length === 0 ? (
          <EmptyState message={configured ? 'Henüz eşleşen ileti yok.' : 'IMAP hesabınızı ekleyince eşleşen iletiler burada görünür.'} />
        ) : (
          <div className="gcv-table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Tür</th>
                  <th>Konu</th>
                  <th>Gönderen</th>
                  <th>İlgili başvuru</th>
                  <th>Tarih</th>
                </tr>
              </thead>
              <tbody>
                {messages.map((m) => (
                  <tr key={m.id}>
                    <td>
                      <Badge tone={CATEGORY[m.category].tone}>{CATEGORY[m.category].label}</Badge>
                    </td>
                    <td>
                      <div>{m.subject || '(konu yok)'}</div>
                      {m.snippet && <div className="small muted truncate" style={{ maxWidth: 420 }}>{m.snippet}</div>}
                    </td>
                    <td className="small">
                      <div>{m.from_name || m.from_addr}</div>
                      {m.from_name && <div className="muted">{m.from_addr}</div>}
                    </td>
                    <td className="small">
                      {m.kind === 'job_alert'
                        ? `${m.jobs_added} ilan eklendi`
                        : m.job_title
                          ? `${m.job_title}${m.job_company ? ` · ${m.job_company}` : ''}`
                          : '—'}
                    </td>
                    <td className="small muted">{formatDate(m.received_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}
