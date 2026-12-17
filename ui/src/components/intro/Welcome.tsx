import { useCallback, useEffect, useState } from 'react'
import type { BaseCV } from '../../types'
import { Wordmark } from '../brand/CrystalK'
import IntroCanvas from './IntroCanvas'
import OnboardingWizard from './OnboardingWizard'

/** Kullanıcı başına "açılış izlendi" işareti (bu tarayıcıda). */
export const introSeenKey = (userId: string) => `kariyerizi:intro-seen:${userId}`
/** Giriş yapılınca (e-posta, Google, LinkedIn) açılış animasyonu bir kez oynatılır. */
export const PLAY_INTRO_KEY = 'kariyerizi:play-intro'
export function markIntroOnSignIn() {
  try {
    sessionStorage.setItem(PLAY_INTRO_KEY, '1')
  } catch {
    /* depolama kapalı: animasyon oynatılmaz */
  }
}
/** Yalnızca okur (React StrictMode başlatıcıyı iki kez çağırabilir); karşılama bitince silinir. */
export function takeIntroOnSignIn(): boolean {
  try {
    return sessionStorage.getItem(PLAY_INTRO_KEY) === '1'
  } catch {
    return false
  }
}
/** Yönetici adresinden giriş: bir sonraki yüklemede açılış atlanır (yalnızca bir kez). */
const SKIP_INTRO_KEY = 'kariyerizi:skip-intro'
export function skipIntroOnce() {
  try {
    sessionStorage.setItem(SKIP_INTRO_KEY, '1')
  } catch {
    /* yok say */
  }
}
export function takeSkipIntro(): boolean {
  try {
    const skip = sessionStorage.getItem(SKIP_INTRO_KEY) === '1'
    // StrictMode başlatıcıyı iki kez çağırabilir; silme bir sonraki turda yapılır.
    if (skip) window.setTimeout(() => sessionStorage.removeItem(SKIP_INTRO_KEY), 0)
    return skip
  } catch {
    return false
  }
}
export function clearIntroOnSignIn() {
  try {
    sessionStorage.removeItem(PLAY_INTRO_KEY)
  } catch {
    /* yok say */
  }
}

/**
 * Üç aşamalı karşılama: (1) kristal K açılış animasyonu → (2) 4 adımlı rehber →
 * (3) Genel Bakış. Rehber bitince ya da atlanınca `onDone` çağrılır.
 */
export default function Welcome({
  baseCv,
  onBaseCvChange,
  onDone,
  introOnly = false,
}: {
  baseCv: BaseCV
  onBaseCvChange: (cv: BaseCV) => void
  onDone: () => void
  /** Rehber daha önce görüldüyse: yalnızca açılış animasyonu, ardından Genel Bakış. */
  introOnly?: boolean
}) {
  const [run, setRun] = useState(0)
  const [phase, setPhase] = useState<'intro' | 'guide'>('intro')
  const [leaving, setLeaving] = useState(false)
  const [reducedMotion] = useState(
    () => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches,
  )

  useEffect(() => {
    const previous = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = previous
    }
  }, [])

  const finish = useCallback(() => {
    setLeaving(true)
    window.setTimeout(onDone, reducedMotion ? 0 : 420)
  }, [onDone, reducedMotion])
  const showGuide = useCallback(() => {
    if (introOnly) window.setTimeout(finish, reducedMotion ? 0 : 1400)
    else setPhase('guide')
  }, [introOnly, finish, reducedMotion])
  const replay = () => {
    setPhase('intro')
    setRun((n) => n + 1)
  }

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && phase === 'intro') {
        if (introOnly) finish()
        else setPhase('guide')
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [phase, introOnly, finish])

  return (
    <div className={`welcome ${leaving ? 'is-leaving' : ''} phase-${phase}`.trim()}>
      <IntroCanvas key={run} onExploded={showGuide} reducedMotion={reducedMotion} skip={phase === 'guide'} centered={introOnly} />

      <div className="welcome-bar">
        {phase === 'intro' ? (
          <button className="welcome-pill" type="button" onClick={introOnly ? finish : () => setPhase('guide')}>
            Geç
          </button>
        ) : (
          <span />
        )}
        <button className="welcome-replay" type="button" onClick={replay}>
          ↺ İzi Tekrar İzle
        </button>
      </div>

      {phase === 'intro' && (
        <div className="welcome-caption" key={run} aria-live="polite">
          <Wordmark className="welcome-wordmark" />
          <span>Kariyer Otomasyonu · Yapay Zeka CV Analizi</span>
        </div>
      )}

      {phase === 'guide' && (
        <div className="welcome-stage">
          <OnboardingWizard baseCv={baseCv} onBaseCvChange={onBaseCvChange} onFinish={finish} />
        </div>
      )}
    </div>
  )
}
