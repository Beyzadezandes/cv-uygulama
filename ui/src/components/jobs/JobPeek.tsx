import { DecisionBuddy, Mascot } from '../Mascot'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useBackClose } from '../../hooks/useBackClose'
import type { JobPostingView, PickDecision } from '../../types'
import { IconCheck, IconChevronRight, IconSparkles, IconX } from '../icons'
import { Spinner } from '../ui'
import { LOW_CHANCE_SCORE } from './ReviewJobs'
import { JobReader } from './shared'

/**
 * İlan penceresi: sayfanın üstünde sağdan açılan panel. Arkadaki sayfa soluklaşır ve
 * bulanıklaşır; Escape, arka plana tıklama ya da Geri tuşu pencereyi kapatır.
 * Geç / Seç düğmeleri (G / S) kararı kaydeder ve pencere sıradaki incelenmemiş ilana geçer.
 */
export default function JobPeek({
  job,
  onClose,
  onReview,
  onGenerate,
  onPick,
  onNext,
  offline,
}: {
  job: JobPostingView | null
  onClose: () => void
  onReview: (jobId: string) => void
  onGenerate: (jobId: string) => void
  onPick: (jobId: string, decision: PickDecision) => Promise<void>
  /** Karardan sonra pencerede açılacak ilan; yoksa pencere kapanır. */
  onNext: (jobId: string) => void
  offline: boolean
}) {
  const panelRef = useRef<HTMLDivElement>(null)
  const [busy, setBusy] = useState<PickDecision | null>(null)
  const [error, setError] = useState<string | null>(null)
  useBackClose(job !== null, onClose)

  useEffect(() => setError(null), [job?.id])

  const decide = useCallback(
    async (decision: PickDecision) => {
      if (!job || busy || offline) return
      const next = job.pick === decision ? '' : decision // aynı düğmeye tekrar basmak geri alır
      setBusy(decision)
      setError(null)
      try {
        await onPick(job.id, next)
        if (next) onNext(job.id)
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Karar kaydedilemedi.')
      } finally {
        setBusy(null)
      }
    },
    [job, busy, offline, onPick, onNext],
  )

  useEffect(() => {
    if (!job) return
    const onKey = (event: KeyboardEvent) => {
      const el = event.target as HTMLElement | null
      if (el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.isContentEditable)) return
      if (event.metaKey || event.ctrlKey || event.altKey) return
      if (event.key === 's' || event.key === 'S') void decide('picked')
      else if (event.key === 'g' || event.key === 'G') void decide('passed')
      else return
      event.preventDefault()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [job, decide])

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
  const score = job.analysis?.match_score
  const low = typeof score === 'number' && score < LOW_CHANCE_SCORE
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
          <span className="peek-kicker">
            İlan{typeof score === 'number' ? ` · uyum %${score}` : ''}
            {job.pick === 'picked' ? ' · Seçildi' : job.pick === 'passed' ? ' · Geçildi' : ''}
          </span>
          <button className="icon-btn" type="button" aria-label="Kapat" onClick={onClose}>
            <IconX />
          </button>
        </div>
        <div className={`peek-body ${low ? 'is-low' : ''}`} key={job.id}>
          {low && (
            <div className="low-chance" role="alert">
              <Mascot
                name="dongu"
                size={30}
                className="low-chance-mascot"
                fallback={<span className="low-chance-icon" aria-hidden="true">!</span>}
              />
              <div>
                <strong>İlan şansınız yüzde 50’nin altına düştü.</strong>
                <span>Bu ilanla uyumunuz %{score}; yine de seçebilirsiniz.</span>
              </div>
            </div>
          )}
          <JobReader job={job} />
        </div>
        {error && <div className="alert alert-error peek-error">{error}</div>}
        <div className="peek-decide" role="toolbar" aria-label="İlan kararı">
          <DecisionBuddy pick={job.pick} low={low} compact />
          <button
            className={`btn btn-lg decision pass ${job.pick === 'passed' ? 'on' : ''}`}
            type="button"
            disabled={offline || busy !== null}
            aria-pressed={job.pick === 'passed'}
            onClick={() => void decide('passed')}
            title={job.pick === 'passed' ? 'Geçme kararını geri al (G)' : 'İlgilenmiyorum, sıradakine geç (G)'}
          >
            {busy === 'passed' ? <Spinner /> : <IconX className="btn-icon" />}
            {job.pick === 'passed' ? 'Geçildi' : 'Geç'}
          </button>
          <button
            className={`btn btn-lg decision pick ${job.pick === 'picked' ? 'on' : ''}`}
            type="button"
            disabled={offline || busy !== null}
            aria-pressed={job.pick === 'picked'}
            onClick={() => void decide('picked')}
            title={job.pick === 'picked' ? 'Seçimi geri al (S)' : 'Seçtiklerime ekle (S)'}
          >
            {busy === 'picked' ? <Spinner /> : <IconCheck className="btn-icon" />}
            {job.pick === 'picked' ? 'Seçildi' : 'Seç'}
          </button>
        </div>
        <div className="peek-actions">
          <button className="btn btn-ghost" type="button" onClick={() => onGenerate(job.id)}>
            <IconSparkles className="btn-icon" /> İlana özel CV üret
          </button>
          <span className="spacer" />
          <button className="btn btn-ghost" type="button" onClick={() => onReview(job.id)}>
            İncele &amp; seç’te aç <IconChevronRight className="btn-icon" />
          </button>
        </div>
      </div>
    </div>
  )
}
