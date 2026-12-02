import { useState } from 'react'
import { api } from '../services/api'
import { Alert, Badge, Card, Field } from './ui'
import type { BaseCV } from '../types'

interface Props {
  baseCv: BaseCV
  /** Backend'e ulaşılamadığında gerçek veri yüklenemez; kaydetme/ayrıştırma anlamsızlaşır. */
  offline?: boolean
  onChange: (cv: BaseCV) => void
  onSaved: () => Promise<void> | void
}

export default function ReferenceCv({ baseCv, offline = false, onChange, onSaved }: Props) {
  const [draft, setDraft] = useState<BaseCV>(baseCv)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [rawMode, setRawMode] = useState(false)

  const update = <K extends keyof BaseCV>(key: K, value: BaseCV[K]) => {
    setDraft((prev) => ({ ...prev, [key]: value }))
  }

  const save = async () => {
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      const saved = await api.updateBaseCV({
        full_name: draft.full_name,
        contact_info: draft.contact_info,
        summary: draft.summary,
        education: draft.education,
        experience: draft.experience,
        projects: draft.projects,
        skills: draft.skills,
        certifications: draft.certifications,
        languages: draft.languages,
        raw_text: draft.raw_text,
      })
      onChange(saved)
      setDraft(saved)
      setMessage('Referans Ana CV kaydedildi. Yeni içerikler bu kayda göre üretilecek.')
      await onSaved()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Kaydedilemedi.')
    } finally {
      setBusy(false)
    }
  }

  const parseRaw = async () => {
    setBusy(true)
    setError(null)
    try {
      const parsed = await api.parseBaseCV(draft.raw_text || '')
      setDraft((prev) => ({ ...parsed, raw_text: prev.raw_text, is_reference: true }))
      setMessage('Metin ayrıştırıldı; kaydetmeye hazır.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Ayrıştırılamadı.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1 className="page-title">Referans Ana CV</h1>
          <p className="page-desc">
            Bu kayıt <strong>değişmez referans verisidir</strong>. AI çıktıları yalnızca bu
            kayıttaki gerçekleri yeniden ifade eder; eğitim, tarih, unvan, proje, deneyim,
            sertifika veya yetkinlik uydurulamaz.
          </p>
        </div>
        <div className="row-tight">
          <Badge tone="accent">Referans Ana CV</Badge>
          {draft.is_demo && <Badge tone="warning">Demo verisi</Badge>}
          <Badge>Güncelleme: {draft.updated_at}</Badge>
        </div>
      </div>

      {message && <Alert kind="success">{message}</Alert>}
      {error && <Alert kind="error">{error}</Alert>}
      {offline && (
        <Alert kind="warning">
          Backend’e ulaşılamadığı için bu form <strong>örnek (mock) veriyle</strong> çalışıyor.
          Kaydet ve ayrıştır işlemleri gerçek kayda yazılmaz. Önce bağlantıyı düzeltin
          (panelin üstündeki kırmızı uyarıya bakın).
        </Alert>
      )}

      <div className="split">
        <div className="stack">
          <Card title="Kimlik ve özet">
            <div className="stack">
              <Field label="Ad Soyad">
                <input
                  className="input"
                  value={draft.full_name}
                  onChange={(e) => update('full_name', e.target.value)}
                />
              </Field>
              <div className="grid grid-2">
                <Field label="E-posta">
                  <input
                    className="input"
                    value={draft.contact_info.email}
                    onChange={(e) =>
                      update('contact_info', { ...draft.contact_info, email: e.target.value })
                    }
                  />
                </Field>
                <Field label="Telefon">
                  <input
                    className="input"
                    value={draft.contact_info.phone}
                    onChange={(e) =>
                      update('contact_info', { ...draft.contact_info, phone: e.target.value })
                    }
                  />
                </Field>
                <Field label="Konum">
                  <input
                    className="input"
                    value={draft.contact_info.location}
                    onChange={(e) =>
                      update('contact_info', { ...draft.contact_info, location: e.target.value })
                    }
                  />
                </Field>
                <Field label="LinkedIn">
                  <input
                    className="input"
                    value={draft.contact_info.linkedin}
                    onChange={(e) =>
                      update('contact_info', { ...draft.contact_info, linkedin: e.target.value })
                    }
                  />
                </Field>
              </div>
              <Field label="Özet">
                <textarea
                  className="textarea"
                  value={draft.summary}
                  onChange={(e) => update('summary', e.target.value)}
                />
              </Field>
            </div>
          </Card>

          <Card
            title="Yetkinlikler"
            subtitle="Virgülle ayrılmış liste olarak düzenlenir."
          >
            <textarea
              className="textarea"
              value={draft.skills.join(', ')}
              onChange={(e) =>
                update(
                  'skills',
                  e.target.value
                    .split(',')
                    .map((s) => s.trim())
                    .filter(Boolean),
                )
              }
            />
          </Card>

          <Card title="Deneyim" subtitle="Tarih ve unvanlar değiştirilemez; yalnızca gerçek kayıtlar tutulur.">
            <div className="stack">
              {draft.experience.map((item, index) => (
                <div key={item.id || index} className="stack" style={{ gap: 8 }}>
                  <div className="grid grid-2">
                    <Field label="Şirket">
                      <input
                        className="input"
                        value={item.company}
                        onChange={(e) => {
                          const next = [...draft.experience]
                          next[index] = { ...item, company: e.target.value }
                          update('experience', next)
                        }}
                      />
                    </Field>
                    <Field label="Unvan">
                      <input
                        className="input"
                        value={item.title}
                        onChange={(e) => {
                          const next = [...draft.experience]
                          next[index] = { ...item, title: e.target.value }
                          update('experience', next)
                        }}
                      />
                    </Field>
                    <Field label="Başlangıç">
                      <input
                        className="input"
                        value={item.start_date}
                        onChange={(e) => {
                          const next = [...draft.experience]
                          next[index] = { ...item, start_date: e.target.value }
                          update('experience', next)
                        }}
                      />
                    </Field>
                    <Field label="Bitiş">
                      <input
                        className="input"
                        value={item.end_date}
                        onChange={(e) => {
                          const next = [...draft.experience]
                          next[index] = { ...item, end_date: e.target.value }
                          update('experience', next)
                        }}
                      />
                    </Field>
                  </div>
                  <Field label="Maddeler (her satır bir madde)">
                    <textarea
                      className="textarea"
                      value={item.bullets.join('\n')}
                      onChange={(e) => {
                        const next = [...draft.experience]
                        next[index] = {
                          ...item,
                          bullets: e.target.value.split('\n').filter(Boolean),
                        }
                        update('experience', next)
                      }}
                    />
                  </Field>
                </div>
              ))}
              {draft.experience.length === 0 && <p className="muted small">Kayıtlı deneyim yok.</p>}
            </div>
          </Card>

          <Card title="Projeler">
            <div className="stack">
              {draft.projects.map((item, index) => (
                <div key={item.id || index} className="stack" style={{ gap: 8 }}>
                  <div className="grid grid-2">
                    <Field label="Proje adı">
                      <input
                        className="input"
                        value={item.name}
                        onChange={(e) => {
                          const next = [...draft.projects]
                          next[index] = { ...item, name: e.target.value }
                          update('projects', next)
                        }}
                      />
                    </Field>
                    <Field label="Rol">
                      <input
                        className="input"
                        value={item.role}
                        onChange={(e) => {
                          const next = [...draft.projects]
                          next[index] = { ...item, role: e.target.value }
                          update('projects', next)
                        }}
                      />
                    </Field>
                  </div>
                  <Field label="Maddeler (her satır bir madde)">
                    <textarea
                      className="textarea"
                      value={item.bullets.join('\n')}
                      onChange={(e) => {
                        const next = [...draft.projects]
                        next[index] = {
                          ...item,
                          bullets: e.target.value.split('\n').filter(Boolean),
                        }
                        update('projects', next)
                      }}
                    />
                  </Field>
                </div>
              ))}
              {draft.projects.length === 0 && <p className="muted small">Kayıtlı proje yok.</p>}
            </div>
          </Card>

          <div className="row">
            <button className="btn btn-primary" type="button" disabled={busy || offline} onClick={save}>
              {busy ? <span className="spinner" /> : null}
              Referans Ana CV’yi Kaydet
            </button>
            <button className="btn" type="button" onClick={() => setDraft(baseCv)}>
              Değişiklikleri Geri Al
            </button>
          </div>
        </div>

        <Card
          title="Ham metin ve ayrıştırma"
          subtitle="Paneldeki alanlar ham metinden yeniden üretilebilir."
          actions={
            <button className="btn btn-sm" type="button" onClick={() => setRawMode((v) => !v)}>
              {rawMode ? 'Kapat' : 'Aç'}
            </button>
          }
        >
          <div className="stack">
            {rawMode ? (
              <>
                <textarea
                  className="textarea mono"
                  style={{ minHeight: 320 }}
                  value={draft.raw_text}
                  placeholder="ÖZET&#10;...&#10;&#10;DENEYİM&#10;..."
                  onChange={(e) => update('raw_text', e.target.value)}
                />
                <button className="btn" type="button" disabled={busy || offline} onClick={parseRaw}>
                  Metni Ayrıştır
                </button>
              </>
            ) : (
              <>
                <p className="muted small" style={{ margin: 0 }}>
                  Ham metin modu kapalı. Alanları doğrudan yukarıdaki formlardan düzenleyebilirsiniz.
                </p>
                <dl className="kv">
                  <dt>Eğitim</dt>
                  <dd>
                    {draft.education.map((e) => `${e.institution} — ${e.degree}`).join(' · ') || '—'}
                  </dd>
                  <dt>Sertifikalar</dt>
                  <dd>
                    {draft.certifications.map((c) => `${c.name} (${c.issuer})`).join(' · ') || '—'}
                  </dd>
                  <dt>Diller</dt>
                  <dd>{draft.languages.map((l) => `${l.name} (${l.level})`).join(' · ') || '—'}</dd>
                </dl>
              </>
            )}
          </div>
        </Card>
      </div>
    </div>
  )
}
