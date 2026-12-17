import { useState } from 'react'
import type { EducationLevel, KpssCheck, KpssCheckStatus, KpssEvaluation, KpssVerdict } from '../../types'
import { Badge } from '../ui'

export const VERDICT_LABELS: Record<KpssVerdict, string> = {
  uygun: 'Uygunsunuz',
  kontrol: 'Kontrol edin',
  uygun_degil: 'Uygun değilsiniz',
}

export const VERDICT_TONES: Record<KpssVerdict, 'success' | 'warning' | 'danger'> = {
  uygun: 'success',
  kontrol: 'warning',
  uygun_degil: 'danger',
}

export const CHECK_LABELS: Record<KpssCheckStatus, string> = {
  uygun: 'Karşılıyorsunuz',
  uygun_degil: 'Karşılamıyorsunuz',
  bilgi_eksik: 'Bilgi eksik',
  kontrol: 'Kontrol edin',
}

const CHECK_TONES: Record<KpssCheckStatus, 'success' | 'warning' | 'danger' | 'default'> = {
  uygun: 'success',
  uygun_degil: 'danger',
  bilgi_eksik: 'default',
  kontrol: 'warning',
}

const CHECK_MARKS: Record<KpssCheckStatus, string> = {
  uygun: '✓',
  uygun_degil: '✕',
  bilgi_eksik: '?',
  kontrol: '!',
}

export const EDUCATION_LABELS: Record<Exclude<EducationLevel, ''>, string> = {
  ortaogretim: 'Ortaöğretim (lise)',
  onlisans: 'Önlisans',
  lisans: 'Lisans',
  yuksek_lisans: 'Yüksek lisans',
  doktora: 'Doktora',
}

/** KPSS uygunluk puanı ya da "Uygun değil" rozeti. */
export function KpssScore({ evaluation }: { evaluation: KpssEvaluation }) {
  if (evaluation.verdict === 'uygun_degil') {
    return (
      <span className="kpss-score no" title="En az bir şartı karşılamıyorsunuz">
        ✕<small>uygun değil</small>
      </span>
    )
  }
  const tone = evaluation.score >= 75 ? 'high' : evaluation.score >= 50 ? 'mid' : 'low'
  return (
    <span className={`kpss-score ${tone}`} title={`KPSS uygunluk puanı ${evaluation.score}/100`}>
      {evaluation.score}
      <small>/100</small>
    </span>
  )
}

function CheckRow({ check }: { check: KpssCheck }) {
  return (
    <li className={`kpss-check is-${check.status}`}>
      <span className="kpss-check-mark" aria-hidden="true">
        {CHECK_MARKS[check.status]}
      </span>
      <div className="kpss-check-body">
        <div className="kpss-check-head">
          <strong>{check.label}</strong>
          {check.requirement && <span className="small muted">{check.requirement}</span>}
          <Badge tone={CHECK_TONES[check.status]}>{CHECK_LABELS[check.status]}</Badge>
        </div>
        <p className="kpss-check-msg">{check.message}</p>
        {check.evidence && <blockquote className="kpss-evidence">İlanda: “{check.evidence}”</blockquote>}
      </div>
    </li>
  )
}

/** Şartların tek tek listesi: önce karşılanmayanlar, sonra eksik bilgiler. */
export function CheckList({ checks }: { checks: KpssCheck[] }) {
  const order: Record<KpssCheckStatus, number> = { uygun_degil: 0, bilgi_eksik: 1, kontrol: 2, uygun: 3 }
  const sorted = [...checks].sort((a, b) => order[a.status] - order[b.status])
  if (!sorted.length) return <p className="small muted">İlan metninde değerlendirilebilecek bir şart bulunamadı.</p>
  return (
    <ul className="kpss-checks">
      {sorted.map((check) => (
        <CheckRow key={`${check.key}-${check.requirement}`} check={check} />
      ))}
    </ul>
  )
}

/** Değerlendirme özeti: karar, puan, "şu şartı karşılamıyorsunuz" gerekçeleri ve şart listesi. */
export function EvaluationPanel({ evaluation, defaultOpen = false }: { evaluation: KpssEvaluation; defaultOpen?: boolean }) {
  const [open, setOpen] = useState(defaultOpen)
  const req = evaluation.requirements
  return (
    <div className="kpss-eval">
      <div className="row-tight">
        <Badge tone={VERDICT_TONES[evaluation.verdict]}>{VERDICT_LABELS[evaluation.verdict]}</Badge>
        {req.exam === 'ekpss' && <Badge tone="accent">EKPSS</Badge>}
        {req.merkezi_atama && <Badge tone="accent">Merkezi atama</Badge>}
        {evaluation.used_puan_turu && evaluation.used_puan !== null && (
          <Badge>
            KPSS{evaluation.used_puan_turu} · {String(evaluation.used_puan).replace('.', ',')}
          </Badge>
        )}
      </div>
      <p className="kpss-summary">{evaluation.summary}</p>
      {evaluation.unmet.length > 0 && (
        <ul className="kpss-unmet">
          {evaluation.unmet.map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
      )}
      <button className="btn btn-sm btn-ghost" type="button" aria-expanded={open} onClick={() => setOpen(!open)}>
        {open ? 'Şartları gizle' : `Tüm şartlar (${evaluation.checks.length})`}
      </button>
      {open && <CheckList checks={evaluation.checks} />}
    </div>
  )
}
