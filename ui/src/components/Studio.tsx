import { useEffect, useRef, useState } from 'react'
import { api } from '../services/api'
import { ScrollFocus } from './ScrollFocus'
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
import type { BaseCV, HealthStatus, JobPostingView, TailoredApplication } from '../types'
import { htmlToText } from './jobs/shared'

/** Üretilen metni yazılıyormuş gibi kısa sürede ekrana döker (gerçek içerik zaten hazırdır). */
function useTypewriter(onTick: (cv: string, cover: string) => void) {
  const frame = useRef(0)
  useEffect(() => () => cancelAnimationFrame(frame.current), [])
  return (cv: string, cover: string) => {
    cancelAnimationFrame(frame.current)
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
      onTick(cv, cover)
      return
    }
    const start = performance.now()
    const duration = Math.min(2200, 600 + (cv.length + cover.length) / 6)
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / duration)
      const eased = 1 - Math.pow(1 - t, 2)
      onTick(cv.slice(0, Math.round(cv.length * eased)), cover.slice(0, Math.round(cover.length * eased)))
      if (t < 1) frame.current = requestAnimationFrame(step)
    }
    frame.current = requestAnimationFrame(step)
  }
}

interface Props {
  baseCv: BaseCV
  job: JobPostingView | null
  application: TailoredApplication | null
  onApplicationChange: (app: TailoredApplication | null) => void
  onGoToApproval: () => void
  /** Seçtiklerim: üstteki şeritten hangi ilan için çalışılacağı seçilir. */
  pickedJobs?: JobPostingView[]
  onSelectJob?: (jobId: string) => void
}

export default function Studio({
  baseCv,
  job,
  application,
  onApplicationChange,
  onGoToApproval,
  pickedJobs = [],
  onSelectJob,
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

  const [health, setHealth] = useState<HealthStatus | null>(null)
  const [writing, setWriting] = useState(false)
  useEffect(() => {
    api.health().then(setHealth).catch(() => setHealth(null))
  }, [])
  const llmReady = !!health?.crowdai.configured
  const typeOut = useTypewriter((cv, letter) => {
    setCvText(cv)
    setCover(letter)
  })

  /** `model`: dil modeliyle yaz (hata olursa gösterilir); `template`: kurallı yerel üretim. */
  const generate = async (regenerate: boolean, engine: 'model' | 'template' = llmReady ? 'model' : 'template') => {
    if (!job) return
    setBusy(true)
    setWriting(true)
    setError(null)
    setMessage(null)
    try {
      const created = await api.tailor({ job_id: job.id, regenerate, provider: engine === 'model' ? 'crowdai' : 'local' })
      onApplicationChange(created)
      typeOut(created.tailored_cv_text, created.cover_letter)
      setMessage(
        `${created.provider === 'crowdai' ? `Dil modeli (${created.model}) yazdı` : 'Şablonla üretildi'}. Doğrulama: ${
          created.integrity.verified ? 'Ana CV ile uyumlu' : 'uyumsuz yetkinlik tespit edildi'
        }.`,
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : 'İçerik üretilemedi.')
    } finally {
      setBusy(false)
      setWriting(false)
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
            İlana özel CV’yi ve kapak yazısını dil modeli yazar; yalnızca değişmez Referans Ana CV’nizdeki
            gerçek bilgileri kullanır. Her vurgunun dayanağı doğrulama notlarında görünür; Ana CV’de olmayan
            bir yetkinlik çıkarsa sonuç reddedilir.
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

      <div className={`llm-status ${llmReady ? 'ready' : 'off'}`}>
        <span className="llm-dot" aria-hidden="true" />
        {health === null ? (
          <span>Dil modeli durumu okunuyor…</span>
        ) : llmReady ? (
          <span>
            Yazıcı: <strong>{health.crowdai.model}</strong>
            <span className="muted small"> · {health.crowdai.base_url}</span>
          </span>
        ) : (
          <span>
            Dil modeli ayarlı değil. Ücretsiz yerel model için Ollama’yı kurun ve <span className="mono">.env</span>{' '}
            dosyasına <span className="mono">LLM_BASE_URL=http://localhost:11434/v1</span> ile{' '}
            <span className="mono">LLM_MODEL</span> yazın (docs/KILAVUZ.md › Dil modeli). O zamana kadar şablonla üretilir.
          </span>
        )}
      </div>

      {pickedJobs.length > 0 && onSelectJob && (
        <div className="studio-picker" role="tablist" aria-label="Seçtiğiniz ilanlar">
          <span className="small muted">Seçtiklerim:</span>
          {pickedJobs.map((item) => (
            <button
              key={item.id}
              type="button"
              role="tab"
              aria-selected={item.id === job?.id}
              className={`studio-chip${item.id === job?.id ? ' is-active' : ''}`}
              onClick={() => onSelectJob(item.id)}
              title={`${item.title} · ${item.company}`}
            >
              <span className="truncate">{item.title || 'Başlıksız ilan'}</span>
              {item.application_id && <i className="studio-chip-dot" aria-label="CV hazır" />}
            </button>
          ))}
        </div>
      )}

      {message && <Alert kind="success">{message}</Alert>}
      {error && <Alert kind="error">{error}</Alert>}

      {!job ? (
        <Card title="İlan seçilmedi">
          <EmptyState
            message={
              pickedJobs.length
                ? 'Yukarıdaki Seçtiklerim şeridinden bir ilan seçin; CV’yi istediğiniz zaman oluşturursunuz.'
                : 'Önce İlan seç sayfasında beğendiğiniz ilanları “Seç” ile ayırın.'
            }
          />
        </Card>
      ) : (
        <div className="split">
          <div className="stack">
            <Card title={job.title || 'Seçilen ilan'} subtitle={`Seçilen ilan · ${job.company || job.source}`}>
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
                <p className="small muted studio-job-desc" style={{ margin: 0 }}>
                  {htmlToText(job.description || '')}
                </p>
              </div>
            </Card>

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

            <Card title="Uyum analizi">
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
            {/* CV oluşturulunca kart büyümez, yerinde kalır. */}
            <ScrollFocus maxScale={1.12} enabled={!application && !busy} label="İlana özel CV inceleme alanı">
            <Card
              title="İlana Özel ATS Uyumlu CV"
              subtitle="Düz metin, ATS ayrıştırıcılarına uygun."
              actions={
                <>
                  <button
                    className="btn btn-sm btn-primary"
                    type="button"
                    disabled={busy}
                    onClick={() => generate(!!application)}
                    title={llmReady ? 'Dil modeli ilana özel metni yazar' : 'Dil modeli ayarlı değil: şablonla üretilir'}
                  >
                    {busy ? <span className="spinner" /> : null}
                    {llmReady ? (application ? 'Dil modeliyle yeniden yaz' : 'Dil modeliyle yaz') : application ? 'Yeniden üret' : 'İçerik üret'}
                  </button>
                  {llmReady && (
                    <button className="btn btn-sm" type="button" disabled={busy} onClick={() => generate(true, 'template')}>
                      Şablonla üret
                    </button>
                  )}
                </>
              }
            >
              <div className={`stack studio-output${writing ? ' is-writing' : ''}`}>
                {writing && (
                  <div className="studio-writing" role="status">
                    <span className="studio-writing-dots" aria-hidden="true">
                      <i />
                      <i />
                      <i />
                    </span>
                    {llmReady ? 'Dil modeli ilana özel CV’nizi yazıyor…' : 'CV hazırlanıyor…'}
                  </div>
                )}
                <textarea
                  className="textarea mono"
                  style={{ minHeight: 320 }}
                  value={cvText}
                  disabled={!application}
                  placeholder="“Dil modeliyle yaz” ile ilana özel CV metnini oluşturun."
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
            </ScrollFocus>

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
