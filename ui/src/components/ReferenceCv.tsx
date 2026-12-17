import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { api } from '../services/api'
import { IconCheck } from './icons'
import { Alert, Badge, Card, Field } from './ui'
import type { ActivityItem, BaseCV } from '../types'

interface Props {
  baseCv: BaseCV
  onChange: (cv: BaseCV) => void
  onSaved: () => Promise<void> | void
}

/** Kullanıcının kendi (demo olmayan) kayıtlı Ana CV'si var mı? */
function hasOwnCv(cv: BaseCV): boolean {
  return !cv.is_demo && Boolean(cv.updated_at) && Boolean(cv.full_name || cv.experience.length || cv.raw_text)
}

export default function ReferenceCv({ baseCv, onChange, onSaved }: Props) {
  const [draft, setDraft] = useState<BaseCV>(baseCv)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [rawMode, setRawMode] = useState(false)
  const [dragOver, setDragOver] = useState(false)
  const [uploadedName, setUploadedName] = useState<string | null>(null)
  /** Kayıt onay penceresi: kaydedilen Ana CV'nin kısa özeti. */
  const [savedCv, setSavedCv] = useState<BaseCV | null>(null)
  const fileInput = useRef<HTMLInputElement>(null)

  const activities = draft.activities ?? []

  const update = <K extends keyof BaseCV>(key: K, value: BaseCV[K]) => {
    setDraft((prev) => ({ ...prev, [key]: value }))
  }

  const save = async (source: BaseCV = draft) => {
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      const draft = source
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
        activities: draft.activities ?? [],
        raw_text: draft.raw_text,
      })
      onChange(saved)
      setDraft(saved)
      setMessage('Referans Ana CV kaydedildi. Yeni içerikler bu kayda göre üretilecek.')
      setSavedCv(saved)
      await onSaved()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Kaydedilemedi.')
    } finally {
      setBusy(false)
    }
  }

  const handleFile = async (file: File | undefined) => {
    if (!file || busy) return
    const name = file.name.toLowerCase()
    // .doc sunucuya gider: RTF içerikli .doc okunur, gerçek eski Word için açıklayıcı hata döner.
    if (!/\.(pdf|docx|doc|odt|rtf|txt|md)$/.test(name)) {
      setError('Desteklenmeyen dosya türü. PDF, Word (.docx), ODT, RTF veya metin (.txt) dosyası seçin.')
      return
    }
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      const parsed = await api.uploadBaseCV(file)
      setUploadedName(file.name)
      if (!hasOwnCv(baseCv)) {
        // İlk CV: okunur okunmaz hesaba kaydedilir; kullanıcı sayfadan ayrılsa da kaybolmaz.
        // Kayıtlı bir Ana CV varsa üzerine sessizce yazılmaz; kontrol edip kaydetmesi beklenir.
        setBusy(false)
        await save({ ...parsed, id: draft.id, is_reference: true })
        return
      }
      setDraft((prev) => ({ ...parsed, id: prev.id, updated_at: prev.updated_at, is_reference: true }))
      setRawMode(true)
      setMessage(
        `“${file.name}” okundu ve alanlara yerleştirildi. Henüz kaydedilmedi: bilgileri kontrol edip ` +
          '“Referans Ana CV’yi Kaydet” düğmesine basın.',
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Dosya okunamadı.')
    } finally {
      setBusy(false)
      if (fileInput.current) fileInput.current.value = ''
    }
  }

  const parseRaw = async () => {
    setBusy(true)
    setError(null)
    try {
      const parsed = await api.parseBaseCV(draft.raw_text || '')
      setDraft((prev) => ({
        ...parsed,
        id: prev.id,
        raw_text: prev.raw_text,
        updated_at: prev.updated_at,
        is_reference: true,
      }))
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
          <Badge>Güncelleme: {draft.updated_at || 'henüz kaydedilmedi'}</Badge>
        </div>
      </div>

      <Card
        title="CV dosyası yükle"
        subtitle="PDF, Word (.docx), ODT, RTF veya TXT dosyanızdan bilgiler otomatik okunur; kaydetmeden önce aşağıda kontrol edebilirsiniz."
      >
        <div
          className={`dropzone${dragOver ? ' is-over' : ''}${busy ? ' is-busy' : ''}`}
          role="button"
          tabIndex={0}
          aria-label="CV dosyası seç veya buraya sürükle"
          onClick={() => !busy && fileInput.current?.click()}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') {
              e.preventDefault()
              if (!busy) fileInput.current?.click()
            }
          }}
          onDragOver={(e) => {
            e.preventDefault()
            setDragOver(true)
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => {
            e.preventDefault()
            setDragOver(false)
            void handleFile(e.dataTransfer.files?.[0])
          }}
        >
          {busy ? <span className="spinner" /> : null}
          <span className="dropzone-title">
            {busy ? 'Dosya okunuyor…' : 'Dosyayı buraya sürükleyin veya tıklayıp seçin'}
          </span>
          <span className="muted small">PDF, Word (.docx), ODT, RTF, TXT · en fazla 10 MB</span>
          {uploadedName && !busy && <Badge tone="accent">Son yüklenen: {uploadedName}</Badge>}
        </div>
        <input
          ref={fileInput}
          type="file"
          hidden
          accept=".pdf,.docx,.doc,.odt,.rtf,.txt,.md,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/vnd.oasis.opendocument.text,application/rtf,text/rtf,text/plain"
          onChange={(e) => void handleFile(e.target.files?.[0])}
        />
      </Card>

      {message && <Alert kind="success">{message}</Alert>}
      {error && <Alert kind="error">{error}</Alert>}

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

          <Card
            title="Gönüllülük & Etkinlikler"
            subtitle="Gönüllü çalışmalar, yarışmalar, programlar, ödüller."
            actions={
              <button
                className="btn btn-sm"
                type="button"
                onClick={() =>
                  update('activities', [
                    ...activities,
                    { name: '', organization: '', date: '', description: '' },
                  ])
                }
              >
                + Ekle
              </button>
            }
          >
            <div className="stack">
              {activities.map((item, index) => {
                const change = (patch: Partial<ActivityItem>) => {
                  const next = [...activities]
                  next[index] = { ...item, ...patch }
                  update('activities', next)
                }
                return (
                  <div key={index} className="stack" style={{ gap: 8 }}>
                    <div className="grid grid-2">
                      <Field label="Etkinlik / rol">
                        <input
                          className="input"
                          value={item.name}
                          placeholder="ör. AFAD Gönüllüsü"
                          onChange={(e) => change({ name: e.target.value })}
                        />
                      </Field>
                      <Field label="Kurum">
                        <input
                          className="input"
                          value={item.organization}
                          onChange={(e) => change({ organization: e.target.value })}
                        />
                      </Field>
                      <Field label="Tarih">
                        <input
                          className="input"
                          value={item.date}
                          placeholder="ör. 2026"
                          onChange={(e) => change({ date: e.target.value })}
                        />
                      </Field>
                      <Field label="Açıklama">
                        <input
                          className="input"
                          value={item.description}
                          onChange={(e) => change({ description: e.target.value })}
                        />
                      </Field>
                    </div>
                    <div>
                      <button
                        className="btn btn-sm"
                        type="button"
                        onClick={() =>
                          update(
                            'activities',
                            activities.filter((_, i) => i !== index),
                          )
                        }
                      >
                        Sil
                      </button>
                    </div>
                  </div>
                )
              })}
              {activities.length === 0 && (
                <p className="muted small">Kayıtlı gönüllülük veya etkinlik yok.</p>
              )}
            </div>
          </Card>

          <div className="row">
            <button className="btn btn-primary" type="button" disabled={busy} onClick={() => void save()}>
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
                <button className="btn" type="button" disabled={busy} onClick={parseRaw}>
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
      {savedCv && <SavedModal cv={savedCv} onClose={() => setSavedCv(null)} />}
    </div>
  )
}

/** "Onaylandı" penceresi: Ana CV kaydı başarıyla tamamlandığında gösterilir. */
function SavedModal({ cv, onClose }: { cv: BaseCV; onClose: () => void }) {
  const okRef = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    okRef.current?.focus()
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape' || event.key === 'Enter') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  const facts = [
    ['Deneyim', cv.experience.length],
    ['Proje', cv.projects.length],
    ['Yetkinlik', cv.skills.length],
    ['Eğitim', cv.education.length],
  ] as const
  return createPortal(
    <div className="saved-modal-backdrop" onClick={onClose}>
      <div
        className="saved-modal"
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="saved-modal-title"
        aria-describedby="saved-modal-desc"
        onClick={(event) => event.stopPropagation()}
      >
        <span className="saved-modal-check" aria-hidden="true">
          <IconCheck />
        </span>
        <h2 id="saved-modal-title" className="saved-modal-title">
          Onaylandı
        </h2>
        <p id="saved-modal-desc" className="saved-modal-desc">
          {cv.full_name ? <strong>{cv.full_name}</strong> : 'Referans Ana CV'}
          {cv.full_name ? ' adına Referans Ana CV kaydedildi.' : ' kaydedildi.'} İlana özel CV’ler artık bu kayda göre
          üretilecek.
        </p>
        <dl className="saved-modal-facts">
          {facts.map(([label, count]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{count}</dd>
            </div>
          ))}
        </dl>
        <button ref={okRef} className="btn btn-primary saved-modal-ok" type="button" onClick={onClose}>
          Tamam
        </button>
      </div>
    </div>,
    document.body,
  )
}

