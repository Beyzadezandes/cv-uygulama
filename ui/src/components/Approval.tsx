import { useEffect, useMemo, useState } from 'react'
import { api } from '../services/api'
import {
  Alert,
  Badge,
  Card,
  CHANNEL_LABELS,
  DELIVERY_LABELS,
  EmptyState,
  Field,
} from './ui'
import type { ApplicationView, DispatchLogView, TailoredApplication } from '../types'

interface Props {
  application: TailoredApplication | null
  applications: ApplicationView[]
  logs: DispatchLogView[]
  offline: boolean
  onApplicationChange: (app: TailoredApplication | null) => void
  onLogsChanged: () => Promise<void> | void
}

type Channel = 'email' | 'ats_api' | 'manual_portal'

export default function Approval({
  application,
  applications,
  logs,
  offline,
  onApplicationChange,
  onLogsChanged,
}: Props) {
  const [confirmed, setConfirmed] = useState(false)
  const [channel, setChannel] = useState<Channel>('email')
  const [recipient, setRecipient] = useState('')
  const [subject, setSubject] = useState('')
  const [body, setBody] = useState('')
  const [attachCv, setAttachCv] = useState(true)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setConfirmed(false)
    setMessage(null)
    setError(null)
    setBody(application?.cover_letter ?? '')
    setSubject(
      application ? `Başvuru — ${application.tailored_cv_structured.headline || 'İlan Başvurusu'}` : '',
    )
  }, [application?.id, application?.content_fingerprint, application?.updated_at])

  const selected = useMemo<ApplicationView | null>(() => {
    if (!application) return applications[0] ?? null
    const found = applications.find((app) => app.id === application.id)
    return found ? { ...found, ...application } : null
  }, [application, applications])

  const canSend = Boolean(confirmed && application && application.content_fingerprint && !offline)

  const approve = async (decision: 'approve' | 'reject') => {
    if (!application) return
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      const response = await api.approveDispatch({
        application_id: application.id,
        decision,
        approval_confirmed: decision === 'approve' ? confirmed : false,
        content_fingerprint: application.content_fingerprint ?? '',
        dispatch: decision === 'approve',
        channel,
        recipient_or_endpoint: recipient,
        subject,
        body,
        attach_cv: attachCv,
      })
      onApplicationChange(response.application)
      setMessage(response.message || 'İşlem tamamlandı.')
      await onLogsChanged()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'İşlem başarısız.')
    } finally {
      setBusy(false)
    }
  }

  const approveOnly = async () => {
    if (!application) return
    setBusy(true)
    setError(null)
    try {
      const response = await api.approveDispatch({
        application_id: application.id,
        decision: 'approve',
        approval_confirmed: confirmed,
        content_fingerprint: application.content_fingerprint ?? '',
        dispatch: false,
      })
      onApplicationChange(response.application)
      setMessage('İçerik onaylandı; gönderim yapılmadı.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Onay başarısız.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1 className="page-title">Onay ve Aktarım (E-Posta / ATS)</h1>
          <p className="page-desc">
            Dış dünyaya gönderilecek her içerik panelde incelenip onaylanmalıdır. Onay kutusu
            işaretlenmeden hiçbir gönderim yapılmaz; içerik onaydan sonra değişirse onay geçersiz
            sayılır.
          </p>
        </div>
        {application && (
          <Badge tone={application.approval_status === 'approved' ? 'success' : 'default'}>
            Onay durumu: {application.approval_status}
          </Badge>
        )}
      </div>

      {message && <Alert kind="success">{message}</Alert>}
      {error && <Alert kind="error">{error}</Alert>}

      <div className="split">
        <div className="stack">
          <Card title="Onaylanacak başvuru">
            {selected ? (
              <div className="stack" style={{ gap: 10 }}>
                <dl className="kv">
                  <dt>İlan</dt>
                  <dd>{selected.job_title || '—'}</dd>
                  <dt>Şirket</dt>
                  <dd>{selected.job_company || '—'}</dd>
                  <dt>Kaynak</dt>
                  <dd>{selected.job_source || '—'}</dd>
                  <dt>Başvuru bağlantısı</dt>
                  <dd className="small mono truncate">{selected.apply_url || '—'}</dd>
                  <dt>Üretici</dt>
                  <dd>
                    {selected.provider} · {selected.model}
                  </dd>
                  <dt>Parmak izi</dt>
                  <dd className="small mono truncate">{selected.content_fingerprint ?? '—'}</dd>
                </dl>

                <label className={`checkbox ${confirmed ? 'checked' : ''}`}>
                  <input
                    type="checkbox"
                    checked={confirmed}
                    onChange={(e) => setConfirmed(e.target.checked)}
                  />
                  <span>
                    <strong>İçeriği Doğruladım ve Onaylıyorum</strong>
                    <br />
                    <span className="small muted">
                      Özgeçmiş ve kapak yazısının Referans Ana CV ile uyumlu olduğunu, uydurma
                      yetkinlik bulunmadığını ve gönderimin bu onayla yapılacağını onaylıyorum.
                    </span>
                  </span>
                </label>

                <div className="row">
                  <button
                    className="btn btn-success"
                    type="button"
                    disabled={!canSend || busy}
                    onClick={() => approve('approve')}
                  >
                    {busy ? <span className="spinner" /> : null}
                    Onayla ve Aktar
                  </button>
                  <button
                    className="btn"
                    type="button"
                    disabled={!confirmed || busy}
                    onClick={approveOnly}
                  >
                    Yalnızca Onayla (Gönderim Yapma)
                  </button>
                  <button
                    className="btn btn-danger"
                    type="button"
                    disabled={busy}
                    onClick={() => approve('reject')}
                  >
                    Reddet
                  </button>
                </div>
              </div>
            ) : (
              <EmptyState message="Onaylanacak bir başvuru yok. İlan Akışı ekranından içerik üretin." />
            )}
          </Card>

          <Card title="Aktarım kanalı ve içerik önizleme">
            <div className="stack">
              <Field label="Kanal">
                <select
                  className="select"
                  value={channel}
                  onChange={(e) => setChannel(e.target.value as Channel)}
                >
                  <option value="email">E-Posta Gönder</option>
                  <option value="ats_api">ATS / Başvuru Sistemine Aktar</option>
                  <option value="manual_portal">Manuel Portal Başvurusu</option>
                </select>
              </Field>

              <Field
                label={
                  channel === 'email'
                    ? 'Alıcı e-posta'
                    : channel === 'ats_api'
                      ? 'ATS hedefi / webhook adresi'
                      : 'Başvuru bağlantısı'
                }
                hint={
                  channel === 'ats_api'
                    ? 'Özel ağ adresleri varsayılan olarak engellenir (ATS_ALLOW_PRIVATE_ENDPOINTS).'
                    : channel === 'manual_portal'
                      ? 'Boş bırakılırsa ilanın başvuru bağlantısı kullanılır.'
                      : 'İlanda adres yoksa manuel giriniz.'
                }
              >
                <input
                  className="input"
                  value={recipient}
                  onChange={(e) => setRecipient(e.target.value)}
                  placeholder={
                    channel === 'email'
                      ? 'ik@firma.com'
                      : channel === 'ats_api'
                        ? 'https://ats.example.com/api/apply'
                        : 'https://.../basvuru'
                  }
                />
              </Field>

              {channel === 'email' && (
                <>
                  <Field label="Konu">
                    <input
                      className="input"
                      value={subject}
                      onChange={(e) => setSubject(e.target.value)}
                    />
                  </Field>
                  <Field label="Gövde">
                    <textarea
                      className="textarea"
                      style={{ minHeight: 180 }}
                      value={body}
                      onChange={(e) => setBody(e.target.value)}
                    />
                  </Field>
                  <label className="row-tight small">
                    <input
                      type="checkbox"
                      checked={attachCv}
                      onChange={(e) => setAttachCv(e.target.checked)}
                    />
                    Özgeçmişi ek olarak gönder
                  </label>
                </>
              )}

              {channel === 'manual_portal' && application && (
                <div className="note">
                  Manuel portalda dışarıya otomatik gönderim yapılmaz. Panel, kapak yazısını ve CV
                  metnini kopyalanabilir/indirilebilir olarak sunar; başvuru formunu siz
                  doldurursunuz.
                </div>
              )}
            </div>
          </Card>
        </div>

        <div className="stack">
          <Card
            title="Gönderim önizlemesi"
            subtitle={application ? `${application.tailored_cv_text.length} karakter CV` : 'Başvuru yok'}
          >
            {application ? (
              <div className="stack">
                <div>
                  <p className="section-title">Kapak yazısı</p>
                  <pre
                    className="textarea mono"
                    style={{ whiteSpace: 'pre-wrap', margin: 0, maxHeight: 240, overflowY: 'auto' }}
                  >
                    {application.cover_letter}
                  </pre>
                </div>
                <div>
                  <p className="section-title">İlana özel CV</p>
                  <pre
                    className="textarea mono"
                    style={{ whiteSpace: 'pre-wrap', margin: 0, maxHeight: 320, overflowY: 'auto' }}
                  >
                    {application.tailored_cv_text}
                  </pre>
                </div>
              </div>
            ) : (
              <EmptyState message="Önizleme için başvuru seçin." />
            )}
          </Card>

          <Card title="Aktarım logları" subtitle={`${logs.length} kayıt`} bodyless>
            {logs.length === 0 ? (
              <EmptyState message="Henüz aktarım kaydı yok." />
            ) : (
              <div className="card-body scroll-y">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Tarih</th>
                      <th>Kanal</th>
                      <th>Alıcı / Hedef</th>
                      <th>Durum</th>
                      <th>İlan</th>
                    </tr>
                  </thead>
                  <tbody>
                    {logs.map((log) => (
                      <tr key={log.id}>
                        <td className="small mono">{log.dispatched_at}</td>
                        <td>
                          <Badge>{CHANNEL_LABELS[log.channel] ?? log.channel}</Badge>
                        </td>
                        <td className="small truncate" style={{ maxWidth: 220 }}>
                          {log.recipient_or_endpoint || '—'}
                        </td>
                        <td>
                          <Badge
                            tone={
                              log.delivery_status === 'sent'
                                ? 'success'
                                : log.delivery_status === 'failed'
                                  ? 'danger'
                                  : 'warning'
                            }
                          >
                            {DELIVERY_LABELS[log.delivery_status] ?? log.delivery_status}
                          </Badge>
                        </td>
                        <td className="small">
                          {log.job_title || '—'}
                          {log.job_company ? <div className="muted">{log.job_company}</div> : null}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      </div>
    </div>
  )
}
