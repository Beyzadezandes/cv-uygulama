import { useEffect, useRef } from 'react'
import { useBackClose } from '../../hooks/useBackClose'
import type { JobPostingView } from '../../types'
import { IconChevronRight, IconSparkles, IconX } from '../icons'
import { JobReader } from './shared'

/**
 * İlan detayları katmanı: sayfanın üstünde sağdan açılan panel. Arkadaki sayfa soluklaşır ve
 * bulanıklaşır; Escape, arka plana tıklama ya da Geri tuşu katmanı kapatır.
 */
export default function JobPeek({
  job,
  onClose,
  onReview,
  onGenerate,
}: {
  job: JobPostingView | null
  onClose: () => void
  onReview: (jobId: string) => void
  onGenerate: (jobId: string) => void
}) {
  const panelRef = useRef<HTMLDivElement>(null)
  useBackClose(job !== null, onClose)

  useEffect(() => {
    if (!job) return
    const previous = document.activeElement as HTMLElement | null
    panelRef.current?.focus()
    const onKey = (event: KeyboardEvent) => event.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    const overflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      window.removeEventListener('keydown', onKey)
      document.body.style.overflow = overflow
      previous?.focus?.()
    }
  }, [job, onClose])

  if (!job) return null
  return (
    <div className="peek" role="presentation" onClick={onClose}>
      <div
        className="peek-panel"
        role="dialog"
        aria-modal="true"
        aria-label="İlan detayları"
        tabIndex={-1}
        ref={panelRef}
        onClick={(event) => event.stopPropagation()}
      >
        <div className="peek-bar">
          <span className="peek-kicker">İlan detayları</span>
          <button className="icon-btn" type="button" aria-label="Kapat" onClick={onClose}>
            <IconX />
          </button>
        </div>
        <div className="peek-body" key={job.id}>
          <JobReader job={job} />
        </div>
        <div className="peek-actions">
          <button className="btn" type="button" onClick={() => onGenerate(job.id)}>
            <IconSparkles className="btn-icon" /> İlana özel CV üret
          </button>
          <span className="spacer" />
          <button className="btn btn-primary" type="button" onClick={() => onReview(job.id)}>
            İncele &amp; seç’te aç <IconChevronRight className="btn-icon" />
          </button>
        </div>
      </div>
    </div>
  )
}
