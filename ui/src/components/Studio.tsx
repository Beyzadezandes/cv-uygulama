import { useEffect, useState } from 'react'
import { api } from '../services/api'
import {
  ACTION_LABELS,
  Alert,
  Badge,
  Card,
  EmptyState,
  ScorePill,
  methodLabel,
  sectionLabel,
} from './ui'
import type { BaseCV, JobPostingView, TailoredApplication } from '../types'

interface Props {
  baseCv: BaseCV
  job: JobPostingView | null
  application: TailoredApplication | null
  onApplicationChange: (app: TailoredApplication | null) => void
  onGoToApproval: () => void
}

export default function Studio({
  baseCv,
  job,
  application,
  onApplicationChange,
  onGoToApproval,
}: Props) {
  const [cvText, setCvText] = useState('')
  const [cover, setCover] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [dirty, setDirty] = useState(false)

  useEffect(() => {
    setCvText(application?.tailored_cv_text ?? '')
    setCover(application?.cover_letter ?? '')
    setDirty(false)
  }, [application?.id, application?.updated_at])

  const generate = async (regenerate: boolean) => {
    if (!job) return
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      const created = await api.tailor({ job_id: job.id, regenerate })
      onApplicationChange(created)
      setMessage(
        `İçerik üretildi (${created.provider}). Doğrulama: ${
          created.integrity.verified ? 'Ana CV ile uyumlu' : 'uyumsuz yetkinlik tespit edildi'
        }.`,
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : 'İçerik üretilemedi.')
    } finally {
      setBusy(false)
    }
  }

  const save = async () => {
    if (!application) return
    setBusy(true)
    setError(null)
    try {
      const saved = await api.updateApplication(application.id, {
        tailored_cv_text: cvText,
        cover_letter: cover,
      })
      onApplicationChange(saved)
      setDirty(false)
      setMessage('Düzenlemeler kaydedildi. Onay durumu sıfırlandı; onayı yeniden vermeniz gerekir.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Kaydedilemedi.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1 className="page-title">Dinamik CV &amp; Kapak Yazısı Stüdyosu</h1>
          <p className="page-desc">
            Sol tarafta değişmez Referans Ana CV ve hedef ilanın CrowdAI analizi, sağ tarafta Ana CV
            temelinde üretilmiş ATS uyumlu CV metni, kapak yazısı ve her vurgunun dayanağını
            gösteren doğrulama notları bulunur.
          </p>
        </div>
        <div className="row-tight">
          {job?.analysis && (
            <>
              <ScorePill score={job.analysis.match_score} />
              <Badge tone="accent">{ACTION_LABELS[job.analysis.recommended_action]}</Badge>
            </>
          )}
          {application && (
            <Badge tone={application.approval_status === 'approved' ? 'success' : 'default'}>
              Onay: {application.approval_status}
            </Badge>
          )}
        </div>
      </div>

      {message && <Alert kind="success">{message}</Alert>}
      {error && <Alert kind="error">{error}</Alert>}

      {!job ? (
        <Card title="İlan seçilmedi">
          <EmptyState message="“İlan Akışı ve Analiz” sekmesinden bir ilan seçin." />
        </Card>
      ) : (
        <div className="split">
          <div className="stack">
            <Card
              title="Referans Ana CV (değişmez)"
              subtitle="Üretilen içerik yalnızca bu kaydı temel alır."
            >
              <dl className="kv">
                <dt>Ad Soyad</dt>
                <dd>{baseCv.full_name}</dd>
                <dt>İletişim</dt>
                <dd className="small">{baseCv.contact_info.email || '—'}</dd>
                <dt>Özet</dt>
                <dd className="small">{baseCv.summary || '—'}</dd>
                <dt>Deneyim</dt>
                <dd className="small">
                  {baseCv.experience.map((e) => `${e.title} @ ${e.company}`).join(' · ') || '—'}
                </dd>
                <dt>Projeler</dt>
                <dd className="small">{baseCv.projects.map((p) => p.name).join(' · ') || '—'}</dd>
                <dt>Yetkinlikler</dt>
                <dd className="small">{baseCv.skills.join(', ') || '—'}</dd>
              </dl>
            </Card>

            <Card title="İlan detayı" subtitle={`${job.source} · ${job.title}`}>
              <div className="stack" style={{ gap: 10 }}>
                <dl className="kv">
                  <dt>Şirket</dt>
                  <dd>{job.company || '—'}</dd>
                  <dt>Konum</dt>
                  <dd>{job.location || '—'}</dd>
                  <dt>Çalışma biçimi</dt>
                  <dd>{job.employment_type || '—'}</dd>
                  <dt>Başvuru</dt>
                  <dd className="small mono truncate" title={job.apply_url}>
                    {job.apply_url}
                  </dd>
                </dl>
                <p className="small muted" style={{ margin: 0 }}>
                  {job.description}
                </p>
              </div>
            </Card>

            <Card title="CrowdAI analizi">
              {job.analysis ? (
                <div className="stack" style={{ gap: 10 }}>
                  <p className="small" style={{ margin: 0 }}>
                    {job.analysis.fit_summary}
                  </p>
                  <div>
                    <p className="section-title">Eşleşen yetkinlikler</p>
                    <div className="row-tight">
                      {job.analysis.matched_skills.length ? (
                        job.analysis.matched_skills.map((s) => (
                          <Badge key={s} tone="success">
                            {s}
                          </Badge>
                        ))
                      ) : (
                        <span className="muted small">Eşleşen kayıt bulunamadı.</span>
                      )}
                    </div>
                  </div>
                  <div>
                    <p className="section-title">Eşleşmeyen gereksinim (gap_skills)</p>
                    <div className="row-tight">
                      {job.analysis.gap_skills.length ? (
                        job.analysis.gap_skills.map((s) => (
                          <Badge key={s} tone="warning">
                            {s}
                          </Badge>
                        ))
                      ) : (
                        <span className="muted small">Tespit edilen ek gereksinim yok.</span>
                      )}
                    </div>
                  </div>
                </div>
              ) : (
                <EmptyState message="Bu ilan henüz analiz edilmedi." />
              )}
            </Card>
          </div>

          <div className="stack">
            <Card
              title="İlana Özel ATS Uyumlu CV"
              subtitle="Düz metin, ATS ayrıştırıcılarına uygun."
              actions={
                <>
                  <button
                    className="btn btn-sm btn-primary"
                    type="button"
                    disabled={busy}
                    onClick={() => generate(false)}
                  >
                    {busy ? <span className="spinner" /> : null}
                    İçerik Üret
                  </button>
                  <button
                    className="btn btn-sm"
                    type="button"
                    disabled={busy}
                    onClick={() => generate(true)}
                  >
                    Yeniden Üret
                  </button>
                </>
              }
            >
              <div className="stack">
                <textarea
                  className="textarea mono"
                  style={{ minHeight: 320 }}
                  value={cvText}
                  disabled={!application}
                  placeholder="“İçerik Üret” ile ilana özel CV metnini oluşturun."
                  onChange={(e) => {
                    setCvText(e.target.value)
                    setDirty(true)
                  }}
                />
                <div className="row">
                  <button className="btn btn-sm" type="button" disabled={!dirty || busy} onClick={save}>
                    Kaydet
                  </button>
                  <button
                    className="btn btn-sm btn-ghost"
                    type="button"
                    onClick={() => {
                      if (!application) return
                      void navigator.clipboard?.writeText(cvText)
                    }}
                  >
                    Kopyala
                  </button>
                  <span className="muted small">{cvText.length} karakter</span>
                </div>
              </div>
            </Card>

            <Card
              title="Kapak Yazısı (Ön Yazı)"
              subtitle="Gerçek projeler ve yetkinliklerle somutlaştırılmış, abartısız metin."
            >
              <div className="stack">
                <textarea
                  className="textarea"
                  style={{ minHeight: 200 }}
                  value={cover}
                  disabled={!application}
                  placeholder="Kapak yazısı burada görünür."
                  onChange={(e) => {
                    setCover(e.target.value)
                    setDirty(true)
                  }}
                />
                <div className="row">
                  <button className="btn btn-sm" type="button" disabled={!dirty || busy} onClick={save}>
                    Kaydet
                  </button>
                  <button
                    className="btn btn-sm btn-ghost"
                    type="button"
                    onClick={() => {
                      if (!application) return
                      void navigator.clipboard?.writeText(cover)
                    }}
                  >
                    Kopyala
                  </button>
                </div>
              </div>
            </Card>

            <Card
              title="Doğrulama notları (grounding_audit)"
              subtitle="Her vurgunun Ana CV’deki dayanağı."
              actions={
                application && (
                  <Badge tone={application.integrity.verified ? 'success' : 'danger'}>
                    {application.integrity.verified ? 'Doğrulandı' : 'Uyarı'}
                  </Badge>
                )
              }
            >
              {application && application.grounding_audit.length ? (
                <div className="stack" style={{ gap: 10 }}>
                  {application.integrity.notes.map((note, index) => (
                    <div key={`note-${index}`} className="note">
                      {note}
                    </div>
                  ))}
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Vurgu</th>
                        <th>Ana CV bölümü</th>
                        <th>Yöntem</th>
                        <th>Kaynak alıntısı</th>
                      </tr>
                    </thead>
                    <tbody>
                      {application.grounding_audit.map((note, index) => (
                        <tr key={`g-${index}`}>
                          <td>{note.claim}</td>
                          <td>
                            <Badge>{sectionLabel(note.source_section)}</Badge>{' '}
                            <span className="mono small muted">{note.source_ref}</span>
                          </td>
                          <td>
                            <span className="tag-method">{methodLabel(note.method)}</span>
                          </td>
                          <td className="small muted">{note.source_excerpt || '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <EmptyState message="İçerik üretildiğinde doğrulama notları burada listelenir." />
              )}
            </Card>

            <div className="row">
              <button
                className="btn btn-primary"
                type="button"
                disabled={!application}
                onClick={onGoToApproval}
              >
                Onay ve Aktarım Ekranına Geç
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
