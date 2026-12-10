import { useCallback, useEffect, useState } from 'react'
import { api } from '../services/api'
import { Alert, Badge, Card, Field } from './ui'
import type { EmailDigestConfig, EmailDigestPreview, EmailDigestStatus } from '../types'

const DEFAULT_CONFIG: EmailDigestConfig = {
  enabled: false,
  recipient: '',
  send_times: ['09:00'],
  timezone: 'Europe/Istanbul',
  include_review: false,
  max_jobs: 30,
  only_new: true,
  send_when_empty: false,
}

/** "2026-12-04T09:00:00+03:00" → "04.12.2026 09:00" (saat dilimini korur). */
function formatLocal(iso: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso || '')
  return match ? `${match[3]}.${match[2]}.${match[1]} ${match[4]}:${match[5]}` : '—'
}

export default function EmailDigest({ offline, defaultRecipient = '' }: { offline?: boolean; defaultRecipient?: string }) {
  const [status, setStatus] = useState<EmailDigestStatus | null>(null)
  const [draft, setDraft] = useState<EmailDigestConfig>(DEFAULT_CONFIG)
  const [timesText, setTimesText] = useState('09:00')
  const [preview, setPreview] = useState<EmailDigestPreview | null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const apply = (next: EmailDigestStatus) => {
    setStatus(next)
    // Alıcı boşsa hesabın kendi e-postası önerilir; kaydedilene kadar hiçbir şey gönderilmez.
    setDraft(next.config.recipient ? next.config : { ...next.config, recipient: defaultRecipient })
    setTimesText(next.config.send_times.join(', '))
  }

  const load = useCallback(async () => {
    try {
      apply(await api.emailDigest())
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Özet ayarları alınamadı.')
    }
  }, [])

  useEffect(() => {
    if (!offline) void load()
  }, [load, offline])

  const run = async (fn: () => Promise<void>) => {
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      await fn()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'İşlem başarısız.')
    } finally {
      setBusy(false)
    }
  }

  const save = (patch: Partial<EmailDigestConfig> = {}) =>
    run(async () => {
      const send_times = timesText
        .split(/[,\s]+/)
        .map((t) => t.trim())
        .filter(Boolean)
      const next = await api.updateEmailDigest({ ...draft, send_times, ...patch })
      apply(next)
      setMessage(
        next.config.enabled
          ? `Kaydedildi. Sıradaki özet: ${formatLocal(next.next_send_at)} (İstanbul saati).`
          : 'Kaydedildi. Otomatik özet kapalı.',
      )
    })

  const showPreview = () =>
    run(async () => {
      setPreview(await api.previewEmailDigest())
    })

  const sendNow = () =>
    run(async () => {
      const result = await api.sendEmailDigestNow()
      if (result.status === 'failed') setError(result.message)
      else setMessage(result.message)
      await load()
    })

  const smtpWarning = status && !status.smtp_configured

  return (
    <Card
      title="Günlük ilan özeti e-postası"
      subtitle="CV'nize uygun ilanlar, seçtiğiniz saatlerde İstanbul saatiyle kendi adresinize gönderilir. İşverenlere e-posta gönderilmez."
      actions={
        status ? (
          <Badge tone={status.config.enabled ? 'success' : 'default'}>
            {status.config.enabled ? 'Açık' : 'Kapalı'}
          </Badge>
        ) : null
      }
    >
      <div className="stack">
        {message && <Alert kind="success">{message}</Alert>}
        {error && <Alert kind="error">{error}</Alert>}
        {smtpWarning && (
          <Alert kind="warning">
            E-posta sunucusu ayarlı değil (EMAIL_MODE={status?.email_mode}). Özetler gönderilmez,
            yalnızca <span className="mono">data/outbox</span> klasörüne kaydedilir. Gerçek gönderim
            için <span className="mono">.env</span> içinde SMTP ayarlarını yapıp uygulamayı yeniden
            başlatın.
          </Alert>
        )}

        <label className="row-tight small">
          <input
            type="checkbox"
            checked={draft.enabled}
            disabled={busy || offline}
            onChange={(e) => void save({ enabled: e.target.checked })}
          />
          Otomatik özet e-postasını etkinleştir
        </label>

        <div className="grid grid-2">
          <Field label="Alıcı (kendi e-posta adresiniz)">
            <input
              className="input"
              type="email"
              value={draft.recipient}
              placeholder="ornek@gmail.com"
              onChange={(e) => setDraft({ ...draft, recipient: e.target.value })}
            />
          </Field>
          <Field label="Gönderim saatleri (İstanbul)" hint="Virgülle ayırın, ör. 09:00, 18:30">
            <input
              className="input"
              value={timesText}
              onChange={(e) => setTimesText(e.target.value)}
            />
          </Field>
          <Field label="Bir e-postada en fazla ilan">
            <input
              className="input"
              type="number"
              min={1}
              max={200}
              value={draft.max_jobs}
              onChange={(e) => setDraft({ ...draft, max_jobs: Number(e.target.value) || 1 })}
            />
          </Field>
          <div className="stack" style={{ gap: 6 }}>
            <label className="row-tight small">
              <input
                type="checkbox"
                checked={draft.include_review}
                onChange={(e) => setDraft({ ...draft, include_review: e.target.checked })}
              />
              "İnceleme" (sınırda) ilanları da ekle
            </label>
            <label className="row-tight small">
              <input
                type="checkbox"
                checked={draft.only_new}
                onChange={(e) => setDraft({ ...draft, only_new: e.target.checked })}
              />
              Yalnızca daha önce gönderilmemiş ilanlar
            </label>
            <label className="row-tight small">
              <input
                type="checkbox"
                checked={draft.send_when_empty}
                onChange={(e) => setDraft({ ...draft, send_when_empty: e.target.checked })}
              />
              Yeni ilan yoksa da e-posta gönder
            </label>
          </div>
        </div>

        {status && (
          <dl className="kv">
            <dt>Şu an</dt>
            <dd>
              {formatLocal(status.now_local)} · <span className="muted small">{status.timezone_label}</span>
            </dd>
            <dt>Sıradaki özet</dt>
            <dd>{status.config.enabled ? formatLocal(status.next_send_at) : '—'}</dd>
            <dt>Gönderilmeyi bekleyen</dt>
            <dd>{status.pending_count} uygun ilan</dd>
            <dt>Son gönderim</dt>
            <dd>{status.last_sent_at ? formatLocal(status.last_sent_at) : '—'}</dd>
            <dt>Son sonuç</dt>
            <dd className="small">{status.last_result || '—'}</dd>
          </dl>
        )}

        <div className="row">
          <button className="btn btn-primary" type="button" disabled={busy || offline} onClick={() => void save()}>
            {busy ? <span className="spinner" /> : null}
            Ayarları Kaydet
          </button>
          <button className="btn" type="button" disabled={busy || offline} onClick={() => void showPreview()}>
            Önizle
          </button>
          <button
            className="btn"
            type="button"
            disabled={busy || offline || !status?.config.recipient}
            onClick={() => void sendNow()}
          >
            Şimdi Gönder
          </button>
        </div>

        {preview && (
          <div className="stack" style={{ gap: 8 }}>
            <p className="section-title" style={{ margin: 0 }}>
              Önizleme: {preview.subject}
            </p>
            <iframe
              title="Özet e-postası önizlemesi"
              srcDoc={preview.html}
              sandbox=""
              style={{ width: '100%', height: 420, border: '1px solid var(--border)', borderRadius: 8, background: '#fff' }}
            />
          </div>
        )}
      </div>
    </Card>
  )
}
