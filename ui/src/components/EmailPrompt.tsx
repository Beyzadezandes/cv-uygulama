import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { api } from '../services/api'
import { IconMail } from './icons'

const seenKey = (userId: string) => `kariyerizi:email-prompt:${userId}`

/** E-posta bildirimi önerisi penceresinin kimliği: Ayarlar'da bu karta kaydırılır. */
export const EMAIL_DIGEST_ANCHOR = 'eposta-bildirim'

/**
 * İlan seç ekranında bir kez sorulur: "E-posta ile bildirim almak ister misiniz?".
 * Günlük özet e-postası zaten açıksa ya da kullanıcı daha önce yanıtladıysa çıkmaz.
 */
export default function EmailPrompt({ userId, onAccept }: { userId: string; onAccept: () => void }) {
  const [open, setOpen] = useState(false)
  const okRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    try {
      if (localStorage.getItem(seenKey(userId))) return
    } catch {
      return
    }
    let cancelled = false
    // İlan ekranı önce yerleşsin; pencere biraz sonra gelir.
    const timer = window.setTimeout(async () => {
      try {
        const status = await api.emailDigest()
        if (!cancelled && !status.config.enabled) setOpen(true)
      } catch {
        /* özet ayarı okunamadı: sormayız */
      }
    }, 1200)
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [userId])

  useEffect(() => {
    if (!open) return
    okRef.current?.focus()
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') answer(false)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open])

  const answer = (yes: boolean) => {
    try {
      localStorage.setItem(seenKey(userId), yes ? 'yes' : 'no')
    } catch {
      /* yok say */
    }
    setOpen(false)
    if (yes) onAccept()
  }

  if (!open) return null
  return createPortal(
    <div className="saved-modal-backdrop" onClick={() => answer(false)}>
      <div
        className="saved-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="email-prompt-title"
        aria-describedby="email-prompt-desc"
        onClick={(event) => event.stopPropagation()}
      >
        <span className="saved-modal-check email-prompt-icon" aria-hidden="true">
          <IconMail />
        </span>
        <h2 id="email-prompt-title" className="saved-modal-title">
          E-posta ile bildirim almak ister misiniz?
        </h2>
        <p id="email-prompt-desc" className="saved-modal-desc">
          Size uygun yeni ilanların günlük özetini e-postayla gönderebiliriz. Saatini ve alıcı adresini Ayarlar’da
          siz belirlersiniz; istediğiniz zaman kapatabilirsiniz.
        </p>
        <div className="email-prompt-actions">
          <button className="btn" type="button" onClick={() => answer(false)}>
            Şimdi değil
          </button>
          <button ref={okRef} className="btn btn-primary" type="button" onClick={() => answer(true)}>
            Evet, ayarlara git
          </button>
        </div>
      </div>
    </div>,
    document.body,
  )
}
