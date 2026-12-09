import type { JobPostingView, SelectionVerdict } from '../../types'
import { IconExternal } from '../icons'
import { ACTION_LABELS, Badge, ScoreBar, ScorePill } from '../ui'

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

/** İlan metni: paragraflar korunur, satır uzunluğu okunabilir genişlikte tutulur. */
function Description({ text }: { text: string }) {
  const paragraphs = text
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
export function JobReader({ job }: { job: JobPostingView }) {
  const analysis = job.analysis
  const applyUrl = applyUrlOf(job)
  return (
    <article className="reader" aria-labelledby="reader-title">
      <header className="reader-head">
        <div className="reader-kicker">
          <span>{job.source}</span>
          {formatDate(job.created_at) && <span>· {formatDate(job.created_at)}</span>}
        </div>
        <h2 id="reader-title" className="reader-title">
          {job.title || 'Başlıksız ilan'}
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
        <h3 className="reader-section">İlan metni</h3>
        <Description text={job.description || ''} />
      </section>
    </article>
  )
}
