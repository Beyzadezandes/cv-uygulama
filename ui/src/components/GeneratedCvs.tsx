import { useCallback, useEffect, useMemo, useState } from 'react'
import { useBackClose } from '../hooks/useBackClose'
import { api } from '../services/api'
import type { ApplicationView, GeneratedCV, JobPostingView } from '../types'
import { Alert, Badge, Card, EmptyState, Field, Spinner } from './ui'
import { IconDownload, IconEye, IconFile, IconRefresh, IconTrash } from './icons'
import { applyUrlOf } from './jobs/shared'

/** Yalnızca http(s) bağlantıları açılır (javascript: vb. engellenir). */
function safeJobUrl(url: string): string {
  return /^https?:\/\//i.test(url) ? url : ''
}

const STATUS: Record<GeneratedCV['status'], { label: string; tone: 'success' | 'accent' | 'danger' }> = {
  generated: { label: 'Oluşturuldu', tone: 'success' },
  updated: { label: 'Güncellendi', tone: 'accent' },
  failed: { label: 'Başarısız', tone: 'danger' },
}

const LANGUAGE: Record<GeneratedCV['language'], string> = { tr: 'Türkçe', en: 'İngilizce' }

function formatDate(iso: string): string {
  const date = new Date(iso)
  return Number.isNaN(date.getTime())
    ? iso
    : date.toLocaleString('tr-TR', { dateStyle: 'medium', timeStyle: 'short' })
}

function formatSize(bytes: number): string {
  return bytes >= 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`
}

export default function GeneratedCvs({
  jobs,
  applications,
  offline,
  refreshKey,
  onApplicationsChanged,
}: {
  jobs: JobPostingView[]
  applications: ApplicationView[]
  offline: boolean
  refreshKey: number
  onApplicationsChanged: () => void
}) {
  const [items, setItems] = useState<GeneratedCV[]>([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  // Son PDF'i üretilen ilan: başarı mesajının yanında "İlan sayfasına git" düğmesi çıkar.
  const [justMadeFor, setJustMadeFor] = useState<string | null>(null)
  const jobUrl = useCallback(
    (id: string) => {
      const job = jobs.find((j) => j.id === id)
      return job ? safeJobUrl(applyUrlOf(job)) : ''
    },
    [jobs],
  )
  const [jobId, setJobId] = useState('')
  const [language, setLanguage] = useState<'auto' | 'tr' | 'en'>('auto')
  const [preview, setPreview] = useState<GeneratedCV | null>(null)
  useBackClose(preview !== null, () => setPreview(null))

  const load = useCallback(async () => {
    try {
      setItems(await api.listGeneratedCvs())
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Liste yüklenemedi.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load, refreshKey])

  useEffect(() => {
    if (!preview) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setPreview(null)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [preview])

  // İlana özel içeriği hazır olan ilanlar önce; ardından diğer ilanlar.
  const jobOptions = useMemo(() => {
    const tailored = new Map(applications.map((app) => [app.job_id, app]))
    const seen = new Set<string>()
    const withApp = applications
      .filter((app) => app.job_title)
      .map((app) => ({ id: app.job_id, label: `${app.job_title} — ${app.job_company || 'Şirket belirtilmemiş'}`, ready: true }))
      .filter((option) => (seen.has(option.id) ? false : (seen.add(option.id), true)))
    const others = jobs
      .filter((job) => !tailored.has(job.id) && !seen.has(job.id))
      .map((job) => ({ id: job.id, label: `${job.title} — ${job.company || 'Şirket belirtilmemiş'}`, ready: false }))
    return { withApp, others }
  }, [applications, jobs])

  useEffect(() => {
    if (!jobId) setJobId(jobOptions.withApp[0]?.id ?? jobOptions.others[0]?.id ?? '')
  }, [jobId, jobOptions])

  const run = async (key: string, action: () => Promise<GeneratedCV | void>, success: string) => {
    setBusy(key)
    setError(null)
    setNotice(null)
    try {
      const result = await action()
      if (result && result.status === 'failed') {
        setError(`PDF oluşturulamadı: ${result.error}`)
      } else {
        setNotice(success)
      }
      await load()
      onApplicationsChanged()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'İşlem başarısız.')
    } finally {
      setBusy(null)
    }
  }

  const generate = () => {
    const target = jobId
    setJustMadeFor(null)
    void run(
      'generate',
      async () => {
        const result = await api.generateCv({ job_id: target, language })
        if (result.status !== 'failed') setJustMadeFor(target)
        return result
      },
      'CV PDF olarak oluşturuldu ve kaydedildi.',
    )
  }

  const regenerate = (cv: GeneratedCV) => {
    const ok = window.confirm(
      'CV, güncel Referans Ana CV’nizden bu ilana göre yeniden uyarlanacak. ' +
        'CV & Kapak Yazısı sayfasında bu ilan için yaptığınız elle düzenlemeler bu ilanın içeriğinden silinir. Devam edilsin mi?',
    )
    if (!ok) return
    void run(`regen-${cv.id}`, () => api.regenerateCv(cv.id, true), 'CV güncel profilinizle yeniden üretildi.')
  }

  const refreshPdf = (cv: GeneratedCV) =>
    void run(`refresh-${cv.id}`, () => api.regenerateCv(cv.id, false), 'PDF, düzenlenmiş CV metninizle güncellendi.')

  const remove = (cv: GeneratedCV) => {
    const ok = window.confirm(
      `“${cv.job_title}” için üretilen PDF silinecek. Referans Ana CV ve başvuru içeriği silinmez. Devam edilsin mi?`,
    )
    if (!ok) return
    if (preview?.id === cv.id) setPreview(null)
    void run(`del-${cv.id}`, () => api.deleteGeneratedCv(cv.id).then(() => undefined), 'Üretilen CV silindi.')
  }

  const noJobs = jobOptions.withApp.length + jobOptions.others.length === 0

  return (
    <div className="stack gcv">
      <div className="page-head">
        <h1 className="page-title">Üretilen CV’lerim</h1>
        <p className="page-desc">
          Her ilan için Referans Ana CV’nizden uyarlanan özgeçmişler. İçerik yalnızca Ana CV’nizdeki gerçek bilgileri
          ilana göre sıralar ve öne çıkarır; deneyim, beceri veya sertifika eklenmez.
        </p>
      </div>

      {error && <Alert kind="error">{error}</Alert>}
      {notice && (
        <Alert kind="success">
          {notice}
          {justMadeFor && jobUrl(justMadeFor) && (
            <>
              {' '}
              <a
                className="btn btn-sm btn-primary gcv-apply"
                href={jobUrl(justMadeFor)}
                target="_blank"
                rel="noopener noreferrer"
              >
                İlan sayfasına git ve başvur ↗
              </a>
            </>
          )}
        </Alert>
      )}

      <Card
        title="Yeni CV oluştur"
        subtitle="İlanı ve dili seçin. Bu ilan için uyarlanmış içerik yoksa Ana CV’nizden otomatik hazırlanır."
      >
        {noJobs ? (
          <EmptyState message="Henüz ilan yok. İlanlar sayfasından ilan toplayın." />
        ) : (
          <div className="gcv-form">
            <Field label="İlan">
              <select className="select" value={jobId} onChange={(e) => setJobId(e.target.value)}>
                {jobOptions.withApp.length > 0 && (
                  <optgroup label="Uyarlanmış içeriği hazır">
                    {jobOptions.withApp.map((option) => (
                      <option key={option.id} value={option.id}>
                        {option.label}
                      </option>
                    ))}
                  </optgroup>
                )}
                {jobOptions.others.length > 0 && (
                  <optgroup label="Diğer ilanlar">
                    {jobOptions.others.map((option) => (
                      <option key={option.id} value={option.id}>
                        {option.label}
                      </option>
                    ))}
                  </optgroup>
                )}
              </select>
            </Field>
            <Field label="CV dili">
              <select
                className="select"
                value={language}
                onChange={(e) => setLanguage(e.target.value as 'auto' | 'tr' | 'en')}
              >
                <option value="auto">Otomatik (ilan diline göre)</option>
                <option value="tr">Türkçe</option>
                <option value="en">İngilizce</option>
              </select>
            </Field>
            <button
              className="btn btn-primary gcv-generate"
              type="button"
              disabled={!jobId || offline || busy !== null}
              onClick={generate}
            >
              {busy === 'generate' ? <Spinner /> : <IconFile />}
              PDF oluştur
            </button>
          </div>
        )}
        {language === 'en' && (
          <p className="small muted" style={{ marginTop: 10 }}>
            İngilizce seçildiğinde bölüm başlıkları ve kalıplar İngilizce olur; içerik metni Ana CV’nizde yazdığınız
            dilde kalır (çeviri yapılmaz, böylece bilgi değişmez).
          </p>
        )}
      </Card>

      <Card
        title="CV listesi"
        subtitle={items.length ? `${items.length} kayıt · PDF’ler bilgisayarınızda data/generated_cvs klasöründe saklanır` : undefined}
        actions={
          <button className="btn btn-sm btn-ghost" type="button" onClick={() => void load()} disabled={loading}>
            <IconRefresh /> Yenile
          </button>
        }
        bodyless
      >
        {loading ? (
          <div className="card-body row">
            <Spinner /> <span className="muted small">Yükleniyor…</span>
          </div>
        ) : items.length === 0 ? (
          <div className="card-body">
            <EmptyState message="Henüz üretilmiş CV yok. Yukarıdan bir ilan seçip PDF oluşturun." />
          </div>
        ) : (
          <div className="gcv-table-wrap">
            <table className="table gcv-table">
              <thead>
                <tr>
                  <th>İlan</th>
                  <th>Şirket</th>
                  <th>Oluşturma</th>
                  <th>Dil</th>
                  <th>Durum</th>
                  <th className="gcv-actions-col">İşlemler</th>
                </tr>
              </thead>
              <tbody>
                {items.map((cv) => {
                  const status = STATUS[cv.status]
                  const rowBusy = busy !== null && busy.endsWith(cv.id)
                  return (
                    <tr key={cv.id}>
                      <td data-label="İlan">
                        <strong>{cv.job_title || 'Başlıksız ilan'}</strong>
                        {cv.file_available && <div className="small muted">{cv.file_name} · {formatSize(cv.file_size)}</div>}
                        {cv.profile_changed && (
                          <div className="small gcv-warn">Ana CV’niz bu PDF’ten sonra güncellendi — yeniden üretebilirsiniz.</div>
                        )}
                        {cv.content_changed && (
                          <div className="small gcv-warn">
                            CV metni düzenlendi.{' '}
                            <button className="link-btn" type="button" onClick={() => refreshPdf(cv)} disabled={busy !== null}>
                              PDF’i güncelle
                            </button>
                          </div>
                        )}
                        {!cv.job_exists && <div className="small muted">İlan artık listede değil; PDF korunuyor.</div>}
                        {cv.status === 'failed' && cv.error && <div className="small gcv-error">{cv.error}</div>}
                      </td>
                      <td data-label="Şirket">{cv.company || '—'}</td>
                      <td data-label="Oluşturma">
                        {formatDate(cv.updated_at)}
                        {cv.updated_at !== cv.created_at && (
                          <div className="small muted">İlk: {formatDate(cv.created_at)}</div>
                        )}
                      </td>
                      <td data-label="Dil">{LANGUAGE[cv.language]}</td>
                      <td data-label="Durum">
                        <Badge tone={status.tone}>{status.label}</Badge>
                      </td>
                      <td data-label="İşlemler">
                        <div className="gcv-actions">
                          <button
                            className="btn btn-sm"
                            type="button"
                            disabled={!cv.file_available}
                            onClick={() => setPreview(cv)}
                            title="PDF önizleme"
                          >
                            <IconEye /> Önizle
                          </button>
                          {cv.file_available ? (
                            <a className="btn btn-sm btn-primary" href={api.generatedCvPdfUrl(cv, true)} download={cv.file_name}>
                              <IconDownload /> PDF indir
                            </a>
                          ) : (
                            <button className="btn btn-sm btn-primary" type="button" disabled>
                              <IconDownload /> PDF indir
                            </button>
                          )}
                          {jobUrl(cv.job_id) && (
                            <a
                              className="btn btn-sm"
                              href={jobUrl(cv.job_id)}
                              target="_blank"
                              rel="noopener noreferrer"
                              title="İlanı kaynağında açın; başvuruyu orada siz gönderirsiniz"
                            >
                              İlan sayfası ↗
                            </a>
                          )}
                          <button
                            className="btn btn-sm btn-ghost"
                            type="button"
                            disabled={busy !== null || !cv.job_exists}
                            onClick={() => regenerate(cv)}
                            title="Güncel Ana CV’den yeniden üret"
                          >
                            {rowBusy && busy?.startsWith('regen') ? <Spinner /> : <IconRefresh />} Yeniden üret
                          </button>
                          <button
                            className="btn btn-sm btn-ghost gcv-delete"
                            type="button"
                            disabled={busy !== null}
                            onClick={() => remove(cv)}
                            title="Üretilen PDF’i sil"
                            aria-label="Sil"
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

      {preview && (
        <div className="gcv-modal" role="dialog" aria-modal="true" aria-label="CV önizleme" onClick={() => setPreview(null)}>
          <div className="gcv-modal-box" onClick={(e) => e.stopPropagation()}>
            <header className="gcv-modal-head">
              <div>
                <strong>{preview.job_title}</strong>
                <div className="small muted">
                  {preview.company} · {LANGUAGE[preview.language]} · {formatDate(preview.updated_at)}
                </div>
              </div>
              <div className="row-tight">
                <a className="btn btn-sm btn-primary" href={api.generatedCvPdfUrl(preview, true)} download={preview.file_name}>
                  <IconDownload /> PDF indir
                </a>
                {jobUrl(preview.job_id) && (
                  <a className="btn btn-sm" href={jobUrl(preview.job_id)} target="_blank" rel="noopener noreferrer">
                    İlan sayfası ↗
                  </a>
                )}
                <button className="btn btn-sm" type="button" onClick={() => setPreview(null)}>
                  Kapat
                </button>
              </div>
            </header>
            <iframe className="gcv-frame" title="CV PDF önizleme" src={api.generatedCvPdfUrl(preview, false)} />
          </div>
        </div>
      )}
    </div>
  )
}
