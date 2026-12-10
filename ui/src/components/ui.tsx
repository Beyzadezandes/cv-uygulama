import { MASCOT_FOR_ALERT, MASCOTS_ENABLED, Mascot } from './Mascot'
import type { ReactNode } from 'react'

export function Card({
  title,
  subtitle,
  actions,
  children,
  bodyless,
}: {
  title?: ReactNode
  subtitle?: ReactNode
  actions?: ReactNode
  children?: ReactNode
  bodyless?: boolean
}) {
  return (
    <section className="card">
      {(title || actions) && (
        <header className="card-head">
          <div>
            {title && <h2 className="card-title">{title}</h2>}
            {subtitle && <p className="card-sub">{subtitle}</p>}
          </div>
          {actions && <div className="row-tight">{actions}</div>}
        </header>
      )}
      {bodyless ? children : <div className="card-body">{children}</div>}
    </section>
  )
}

export function Badge({
  children,
  tone = 'default',
  title,
}: {
  children: ReactNode
  tone?: 'default' | 'accent' | 'success' | 'warning' | 'danger'
  title?: string
}) {
  const cls = tone === 'default' ? 'badge' : `badge badge-${tone}`
  return (
    <span className={cls} title={title}>
      {children}
    </span>
  )
}

export function scoreTone(score: number): 'high' | 'mid' | 'low' {
  if (score >= 75) return 'high'
  if (score >= 50) return 'mid'
  return 'low'
}

export function ScorePill({ score }: { score: number }) {
  const tone = scoreTone(score)
  return (
    <span className={`score-pill ${tone}`} title={`Uyum puanı ${score}/100`}>
      {score}
      <small>/100</small>
    </span>
  )
}

export function ScoreBar({ score }: { score: number }) {
  const tone = scoreTone(score)
  return (
    <div className="bar">
      <span className={tone} style={{ width: `${Math.max(3, Math.min(100, score))}%` }} />
    </div>
  )
}

export function Field({
  label,
  children,
  hint,
}: {
  label: ReactNode
  children: ReactNode
  hint?: ReactNode
}) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {hint && <span className="small muted">{hint}</span>}
    </label>
  )
}

export function Alert({
  kind = 'info',
  children,
  mascot = true,
}: {
  kind?: 'info' | 'error' | 'success' | 'warning'
  children: ReactNode
  /** Uyarının yanında karakter gösterilsin mi (hata/uyarı: Döngü, başarı: Azim, bilgi: Acaba). */
  mascot?: boolean
}) {
  if (!mascot || !MASCOTS_ENABLED) return <div className={`alert alert-${kind}`}>{children}</div>
  return (
    <div className={`alert alert-${kind} alert-with-mascot`}>
      <Mascot name={MASCOT_FOR_ALERT[kind]} size={34} className="alert-mascot" />
      <div className="alert-content">{children}</div>
    </div>
  )
}

export function EmptyState({ message, children }: { message: string; children?: ReactNode }) {
  return (
    <div className={`card-body ${children ? 'empty-state' : ''} ${MASCOTS_ENABLED ? 'with-mascot' : ''}`}>
      <Mascot name="acaba" size={56} className="empty-mascot" />
      <div className="empty-content">
        <p className="muted small" style={{ margin: 0 }}>
          {message}
        </p>
        {children && <div className="row-tight">{children}</div>}
      </div>
    </div>
  )
}

export function Spinner() {
  return <span className="spinner" aria-label="yükleniyor" />
}

export const ACTION_LABELS: Record<string, string> = {
  strong_apply: 'Güçlü Eşleşme',
  tailor_and_review: 'Özelleştir ve İncele',
  skip: 'Atla',
}

export const STATUS_LABELS: Record<string, string> = {
  new: 'Yeni',
  analyzed: 'Analiz Edildi',
  tailored: 'İçerik Üretildi',
  approved: 'Onaylandı',
  submitted: 'Gönderildi',
  skipped: 'Atlandı',
  error: 'Hata',
}

export const CHANNEL_LABELS: Record<string, string> = {
  email: 'E-Posta',
  ats_api: 'ATS / Webhook',
  manual_portal: 'Manuel Portal',
}

export const DELIVERY_LABELS: Record<string, string> = {
  queued: 'Kuyrukta',
  sent: 'Gönderildi',
  failed: 'Başarısız',
}

export function methodLabel(method: string): string {
  switch (method) {
    case 'verbatim':
      return 'birebir'
    case 'reordered':
      return 'yeniden sıralandı'
    case 'rephrased':
      return 'yeniden ifade edildi'
    default:
      return 'Ana CV’den türetildi'
  }
}

export function sectionLabel(section: string): string {
  switch (section) {
    case 'experience':
      return 'Deneyim'
    case 'projects':
      return 'Projeler'
    case 'skills':
      return 'Yetenekler'
    case 'summary':
      return 'Özet'
    case 'education':
      return 'Eğitim'
    case 'certifications':
      return 'Sertifikalar'
    case 'languages':
      return 'Diller'
    case 'activities':
      return 'Gönüllülük & Etkinlikler'
    case 'cover_letter':
      return 'Kapak Yazısı'
    default:
      return section
  }
}
