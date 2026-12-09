import { useEffect, useMemo, useState } from 'react'
import { api } from '../services/api'
import { ScrollFocus } from './ScrollFocus'
import {
  Alert,
  Badge,
  Card,
  CHANNEL_LABELS,
  DELIVERY_LABELS,
  EmptyState,
  Field,
} from './ui'
import type { ApplicationView, DispatchLogView, DispatchPackage, TailoredApplication } from '../types'

interface Props {
  application: TailoredApplication | null
  applications: ApplicationView[]
  logs: DispatchLogView[]
  offline: boolean
  onApplicationChange: (app: TailoredApplication | null) => void
  onLogsChanged: () => Promise<void> | void
}

export default function Approval({
  application,
  applications,
  logs,
  offline,
  onApplicationChange,
  onLogsChanged,
}: Props) {
  const [confirmed, setConfirmed] = useState(false)
  const [pkg, setPkg] = useState<DispatchPackage | null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setConfirmed(false)
    setMessage(null)
    setError(null)
    setPkg(null)
    if (application && !offline) {
      api
        .dispatchPackage(application.id)
        .then(setPkg)
        .catch(() => setPkg(null))
    }
  }, [application?.id, application?.content_fingerprint, application?.updated_at, offline])

  const selected = useMemo<ApplicationView | null>(() => {
    if (!application) return applications[0] ?? null
    const found = applications.find((app) => app.id === application.id)
    return found ? { ...found, ...application } : null
  }, [application, applications])

  const applyUrl = pkg?.apply_url || selected?.apply_url || ''
  const canSend = Boolean(confirmed && application && application.content_fingerprint && !offline)

  const copy = async (label: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text)
      setMessage(`${label} panoya kopyalandı.`)
    } catch {
      setError('Panoya kopyalanamadı; metni önizlemeden elle seçip kopyalayın.')
    }
  }

  const download = (name: string, text: string) => {
    const url = URL.createObjectURL(new Blob([text], { type: 'text/plain;charset=utf-8' }))
    const link = document.createElement('a')
    link.href = url
    link.download = name
    link.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  const approve = async (decision: 'approve' | 'reject') => {
    if (!application) return
    // Açılır pencere engellenmesin diye ilan sayfası tıklamayla aynı anda açılır.
    if (decision === 'approve' && applyUrl) window.open(applyUrl, '_blank', 'noopener')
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
        channel: 'manual_portal',
        recipient_or_endpoint: applyUrl,
      })
      onApplicationChange(response.application)
      setMessage(
        decision === 'approve'
          ? 'Onaylandı. İlan sayfası yeni sekmede açıldı; CV ve kapak yazısını kopyalayıp formu doldurun.'
          : response.message || 'Başvuru reddedildi.',
      )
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
          <h1 className="page-title">Onay ve Başvuru (İlan Linki)</h1>
          <p className="page-desc">
            Başvurular ilanın kendi sayfasından yapılır; işverene otomatik e-posta gönderilmez.
            İlana özel CV'yi inceleyip onaylayın, ilan sayfasını açın ve metinleri forma
            yapıştırın. İçerik onaydan sonra değişirse onay geçersiz sayılır.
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
                      Özgeçmiş ve kapak yazısının Referans Ana CV ile uyumlu olduğunu ve uydurma
                      yetkinlik bulunmadığını onaylıyorum.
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
                    Onayla ve İlan Sayfasını Aç
                  </button>
                  <button
                    className="btn"
                    type="button"
                    disabled={!confirmed || busy}
                    onClick={approveOnly}
                  >
                    Yalnızca Onayla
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

          <Card title="İlan bağlantısından başvuru">
            {application ? (
              <div className="stack">
                <Field label="Başvuru bağlantısı" hint={pkg?.instructions}>
                  <div className="small mono truncate">{applyUrl || '—'}</div>
                </Field>
                <div className="row">
                  <a
                    className={`btn${applyUrl ? '' : ' disabled'}`}
                    href={applyUrl || undefined}
                    target="_blank"
                    rel="noopener noreferrer"
                    aria-disabled={!applyUrl}
                  >
                    İlan sayfasını aç ↗
                  </a>
                  <button
                    className="btn"
                    type="button"
                    onClick={() => copy('İlana özel CV', application.tailored_cv_text)}
                  >
                    CV'yi kopyala
                  </button>
                  <button
                    className="btn"
                    type="button"
                    onClick={() => copy('Kapak yazısı', application.cover_letter)}
                  >
                    Kapak yazısını kopyala
                  </button>
                  <button
                    className="btn"
                    type="button"
                    onClick={() => download('ozgecmis.txt', application.tailored_cv_text)}
                  >
                    CV'yi indir (.txt)
                  </button>
                </div>
                <div className="note">
                  İşverene otomatik gönderim yapılmaz. Formu ilan sayfasında siz doldurur ve
                  gönderirsiniz; panel yalnızca onay ve başvuru kaydını tutar.
                </div>
              </div>
            ) : (
              <EmptyState message="Başvuru seçilmedi." />
            )}
          </Card>
        </div>

        <div className="stack">
          <ScrollFocus maxScale={1.25} label="Gönderim önizlemesi inceleme alanı">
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
          </ScrollFocus>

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
