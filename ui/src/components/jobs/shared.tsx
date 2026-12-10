import { useEffect, useState } from 'react'
import { api } from '../../services/api'
import type { JobPostingView, SelectionVerdict } from '../../types'
import { IconExternal } from '../icons'
import { ACTION_LABELS, Badge, ScoreBar, ScorePill, Spinner } from '../ui'

export const SELECTION_LABELS: Record<SelectionVerdict, string> = {
  selected: 'AI önerisi: uygun',
  review: 'AI önerisi: incele',
  rejected: 'AI önerisi: uygun değil',
}

export const SELECTION_TONES: Record<SelectionVerdict, 'success' | 'warning' | 'danger'> = {
  selected: 'success',
  review: 'warning',
  rejected: 'danger',
}

export function formatDate(iso: string): string {
  if (!iso) return ''
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleDateString('tr-TR', { day: 'numeric', month: 'long' })
}

export function applyUrlOf(job: JobPostingView): string {
  return job.apply?.apply_url || job.apply_url || ''
}

/** Başvuru sürecindeki yeri (CV üretildi, onay bekliyor…) için kısa etiket. */
export function ProgressBadge({ job }: { job: JobPostingView }) {
  if (job.approval_status === 'approved') return <Badge tone="success">Onaylandı</Badge>
  if (job.approval_status === 'rejected') return <Badge tone="danger">Reddedildi</Badge>
  if (job.approval_status === 'pending') return <Badge tone="warning">Onay bekliyor</Badge>
  if (job.application_id) return <Badge tone="accent">CV hazır</Badge>
  return null
}

/**
 * Bazı kaynaklar ilan metnini HTML olarak verir (<p>, <li>, &amp; …). Etiketler paragraf ve
 * madde işaretlerine çevrilir; metin yalnızca düz yazı olarak gösterilir (HTML çalıştırılmaz).
 */
export function htmlToText(raw: string): string {
  if (!/<\/?[a-z][^>]*>|&[a-z#0-9]+;/i.test(raw)) return raw
  const marked = raw
    .replace(/<\s*br\s*\/?>/gi, '\n')
    .replace(/<\s*li[^>]*>/gi, '\n• ')
    .replace(/<\/?\s*(p|div|ul|ol|h[1-6]|section|article|table|tr)(\s[^>]*)?>/gi, '\n\n')
  // DOMParser ile çözülen belge etkisizdir: betik çalışmaz, resim yüklenmez; yalnızca metni alınır.
  const doc = new DOMParser().parseFromString(`<body>${marked}</body>`, 'text/html')
  return (doc.body.textContent ?? '')
    .replace(/[ \t ]+/g, ' ')
    .replace(/ *\n */g, '\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim()
}

/** İlan metni: paragraflar korunur, satır uzunluğu okunabilir genişlikte tutulur. */
function Description({ text }: { text: string }) {
  const paragraphs = htmlToText(text)
    .split(/\n{2,}/)
    .map((part) => part.trim())
    .filter(Boolean)
  if (!paragraphs.length) return <p className="muted">İlan metni yok. Ayrıntılar için ilanı kaynağında açın.</p>
  return (
    <div className="reader-text">
      {paragraphs.map((part, i) => (
        <p key={i}>{part}</p>
      ))}
    </div>
  )
}

/** Bir ilanın tamamı: başlık, uyum özeti, yetkinlikler ve ilan metni. */
/** Metin Türkçe mi? (Türkçeye özgü harfler ve sık sözcüklerle kaba tahmin.) */
export function looksTurkish(text: string): boolean {
  const sample = text.slice(0, 1500).toLowerCase()
  if (!sample.trim()) return true
  const letters = sample.replace(/[^a-zçğıöşü]/g, '').length || 1
  const special = (sample.match(/[çğış]/g) || []).length
  const words = (sample.match(/(?:^|\s)(ve|bir|için|ile|olarak|deneyim|aranıyor|sahip|olan)(?=[\s,.;:]|$)/g) || []).length
  return special / letters > 0.012 || words >= 3
}

/** İlan metnini Türkçeye çevirme düğmesi ve durumu (çeviri sunucuda saklanır). */
function useTranslation(job: JobPostingView) {
  const [translated, setTranslated] = useState<{ title: string; description: string } | null>(
    job.description_tr ? { title: job.title_tr || job.title, description: job.description_tr } : null,
  )
  const [showTr, setShowTr] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    setTranslated(job.description_tr ? { title: job.title_tr || job.title, description: job.description_tr } : null)
    setShowTr(false)
    setError(null)
  }, [job.id, job.description_tr, job.title_tr, job.title])
  const toggle = async () => {
    if (showTr) return setShowTr(false)
    if (translated) return setShowTr(true)
    setBusy(true)
    setError(null)
    try {
      const result = await api.translateJob(job.id)
      setTranslated({ title: result.title, description: result.description })
      setShowTr(true)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Çeviri yapılamadı.')
    } finally {
      setBusy(false)
    }
  }
  return { translated, showTr, busy, error, toggle }
}

export function JobReader({ job }: { job: JobPostingView }) {
  const analysis = job.analysis
  const applyUrl = applyUrlOf(job)
  const foreign = !looksTurkish(`${job.title} ${job.description || ''}`)
  const tr = useTranslation(job)
  const title = tr.showTr && tr.translated ? tr.translated.title : job.title
  return (
    <article className="reader" aria-labelledby="reader-title">
      <header className="reader-head">
        <div className="reader-kicker">
          <span>{job.source}</span>
          {formatDate(job.created_at) && <span>· {formatDate(job.created_at)}</span>}
        </div>
        <h2 id="reader-title" className="reader-title">
          {title || 'Başlıksız ilan'}
        </h2>
        <div className="reader-meta">
          <strong>{job.company || 'Şirket belirtilmemiş'}</strong>
          <span>{job.location || 'Konum belirtilmemiş'}</span>
          {job.employment_type && <span>{job.employment_type}</span>}
        </div>
        <div className="row-tight">
          {job.pick === 'picked' && <Badge tone="success">Seçtiklerimde</Badge>}
          {job.pick === 'passed' && <Badge>Geçildi</Badge>}
          <ProgressBadge job={job} />
          {job.selection && (
            <Badge tone={SELECTION_TONES[job.selection.verdict]}>{SELECTION_LABELS[job.selection.verdict]}</Badge>
          )}
          {applyUrl && (
            <a className="reader-link" href={applyUrl} target="_blank" rel="noopener noreferrer">
              Kaynağında aç <IconExternal className="inline-icon" />
            </a>
          )}
        </div>
      </header>

      <section className="reader-fit">
        {analysis ? (
          <>
            <div className="spread">
              <div>
                <div className="reader-label">CV’nize uyum</div>
                <div className="small muted">{ACTION_LABELS[analysis.recommended_action]}</div>
              </div>
              <ScorePill score={analysis.match_score} />
            </div>
            <ScoreBar score={analysis.match_score} />
            {analysis.fit_summary && <p className="reader-summary">{analysis.fit_summary}</p>}
            <div className="reader-skills">
              <div>
                <div className="reader-label">Eşleşen yetkinlikler ({analysis.matched_skills.length})</div>
                <div className="row-tight">
                  {analysis.matched_skills.length ? (
                    analysis.matched_skills.map((skill) => (
                      <Badge key={`m-${skill}`} tone="success">
                        {skill}
                      </Badge>
                    ))
                  ) : (
                    <span className="small muted">—</span>
                  )}
                </div>
              </div>
              <div>
                <div className="reader-label">Eksik görünenler ({analysis.gap_skills.length})</div>
                <div className="row-tight">
                  {analysis.gap_skills.length ? (
                    analysis.gap_skills.map((skill) => (
                      <Badge key={`g-${skill}`} tone="warning">
                        {skill}
                      </Badge>
                    ))
                  ) : (
                    <span className="small muted">—</span>
                  )}
                </div>
              </div>
            </div>
          </>
        ) : (
          <p className="small muted" style={{ margin: 0 }}>
            Bu ilan henüz analiz edilmedi. <strong>İlan bul</strong> sayfasından analiz edebilir ya da CV üretirken
            analiz ettirebilirsiniz.
          </p>
        )}
      </section>

      <section>
        <div className="spread reader-section-head">
          <h3 className="reader-section">{tr.showTr ? 'İlan metni (Türkçe çeviri)' : 'İlan metni'}</h3>
          {(foreign || tr.translated) && (
            <button
              className="btn btn-sm translate-btn"
              type="button"
              disabled={tr.busy}
              onClick={() => void tr.toggle()}
              title={tr.translated ? undefined : 'Bilgisayarınızdaki dil modeliyle çevrilir; 20-60 sn sürebilir'}
            >
              {tr.busy ? (
                <>
                  <Spinner /> Çevriliyor…
                </>
              ) : tr.showTr ? (
                'Orijinali göster'
              ) : (
                'Türkçeye çevir'
              )}
            </button>
          )}
        </div>
        {tr.error && <div className="alert alert-error">{tr.error}</div>}
        {tr.showTr && tr.translated ? (
          <div className="reader-text translated">
            {tr.translated.description.split(/\n{2,}/).map((para, index) => (
              <p key={index}>{para}</p>
            ))}
          </div>
        ) : (
          <Description text={job.description || ''} />
        )}
      </section>
    </article>
  )
}
