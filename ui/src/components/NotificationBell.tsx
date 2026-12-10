import { useCallback, useEffect, useRef, useState } from 'react'
import { useBackClose } from '../hooks/useBackClose'
import { api } from '../services/api'
import type { AppNotification, NotificationSummary } from '../types'
import { IconBell } from './icons'

const POLL_MS = 20_000
const TOAST_MS = 9_000
const LEVEL_LABEL: Record<AppNotification['level'], string> = { error: 'Hata', warning: 'Uyarı', info: 'Bilgi' }

function relative(iso: string): string {
  const diff = Date.now() - new Date(iso).getTime()
  if (Number.isNaN(diff)) return ''
  const minutes = Math.round(diff / 60000)
  if (minutes < 1) return 'az önce'
  if (minutes < 60) return `${minutes} dk önce`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `${hours} sa önce`
  return new Date(iso).toLocaleDateString('tr-TR')
}

/**
 * Geliştiricilere anlık bildirim: zil + okunmamış sayısı, yeni hata/uyarı için
 * ekranın köşesinde kısa bildirim ve (izin verildiyse) masaüstü bildirimi.
 */
export default function NotificationBell({ onOpenAdmin }: { onOpenAdmin: () => void }) {
  const [summary, setSummary] = useState<NotificationSummary | null>(null)
  const [open, setOpen] = useState(false)
  useBackClose(open, () => setOpen(false))
  const [toasts, setToasts] = useState<AppNotification[]>([])
  const [permission, setPermission] = useState<NotificationPermission | 'unsupported'>(
    typeof Notification === 'undefined' ? 'unsupported' : Notification.permission,
  )
  // Son görülen bildirim sürümleri (id + tekrar sayısı); ilk yüklemede eski bildirimler fırlatılmaz.
  const seen = useRef<Map<string, number> | null>(null)
  const wrapRef = useRef<HTMLDivElement>(null)

  const load = useCallback(async () => {
    try {
      const data = await api.notifications(30)
      setSummary(data)
      const previous = seen.current
      const fresh = previous
        ? data.items.filter(
            (item) => !item.read_at && item.level !== 'info' && (previous.get(item.id) ?? 0) < item.count,
          )
        : []
      seen.current = new Map(data.items.map((item) => [item.id, item.count]))
      if (fresh.length) {
        setToasts((current) => [...fresh, ...current].slice(0, 3))
        fresh.forEach((item) => window.setTimeout(() => setToasts((c) => c.filter((t) => t.id !== item.id)), TOAST_MS))
        if (typeof Notification !== 'undefined' && Notification.permission === 'granted') {
          for (const item of fresh.slice(0, 3)) {
            new Notification(`Kariyerizin · ${LEVEL_LABEL[item.level]}: ${item.title}`, { body: item.message, tag: item.id })
          }
        }
      }
    } catch {
      /* geçici hata: bir sonraki turda yeniden denenir */
    }
  }, [])

  useEffect(() => {
    void load()
    const timer = window.setInterval(() => {
      if (!document.hidden || (typeof Notification !== 'undefined' && Notification.permission === 'granted')) void load()
    }, POLL_MS)
    return () => window.clearInterval(timer)
  }, [load])

  useEffect(() => {
    if (!open) return
    const onClick = (event: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(event.target as Node)) setOpen(false)
    }
    const onKey = (event: KeyboardEvent) => event.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', onClick)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onClick)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  const markAll = async () => {
    await api.markNotificationsRead().catch(() => undefined)
    await load()
  }

  const markOne = async (id: string) => {
    await api.markNotificationsRead(id).catch(() => undefined)
    await load()
  }

  const enableDesktop = async () => {
    if (typeof Notification === 'undefined') return
    setPermission(await Notification.requestPermission())
  }

  const unread = summary?.unread ?? 0
  return (
    <div className="notif-wrap" ref={wrapRef}>
      <button
        className="icon-btn"
        type="button"
        aria-label={`Bildirimler (${unread} okunmamış)`}
        title="Geliştirici bildirimleri"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        <IconBell />
        {unread > 0 && (
          <span className={`notif-count ${summary?.errors ? 'has-error' : ''}`}>{unread > 99 ? '99+' : unread}</span>
        )}
      </button>

      {open && (
        <div className="card notif-panel" role="dialog" aria-label="Bildirimler">
          <div className="notif-head">
            <strong>Bildirimler</strong>
            <span className="small muted">
              {summary?.errors ? `${summary.errors} hata · ` : ''}
              {unread} okunmamış
            </span>
          </div>
          {summary && summary.items.length > 0 ? (
            <ul className="notif-list">
              {summary.items.map((item) => (
                <li key={item.id} className={`notif-item level-${item.level} ${item.read_at ? '' : 'unread'}`}>
                  <div className="row" style={{ justifyContent: 'space-between', gap: 6 }}>
                    <strong>
                      {item.title}
                      {item.count > 1 && <span className="small muted"> ×{item.count}</span>}
                    </strong>
                    <span className="small muted">{relative(item.last_at)}</span>
                  </div>
                  {item.message && <p>{item.message}</p>}
                  {!item.read_at && (
                    <button className="link-btn small" type="button" onClick={() => void markOne(item.id)}>
                      Okundu
                    </button>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <p className="small muted" style={{ padding: '14px', margin: 0 }}>
              Bildirim yok. Hatalar, güvenlik olayları ve yeni kayıtlar burada görünür.
            </p>
          )}
          <div className="notif-foot">
            <button className="btn btn-sm" type="button" disabled={!unread} onClick={() => void markAll()}>
              Tümünü okundu say
            </button>
            <button
              className="btn btn-sm btn-primary"
              type="button"
              onClick={() => {
                setOpen(false)
                onOpenAdmin()
              }}
            >
              Yönetim Paneli
            </button>
            {permission === 'default' && (
              <button className="btn btn-sm btn-ghost" type="button" onClick={() => void enableDesktop()}>
                Masaüstü bildirimlerini aç
              </button>
            )}
            {permission === 'denied' && (
              <span className="small muted">Masaüstü bildirimleri tarayıcıda engelli.</span>
            )}
          </div>
        </div>
      )}

      {toasts.length > 0 && (
        <div className="toast-stack" role="status" aria-live="polite">
          {toasts.map((toast) => (
            <div key={toast.id} className={`toast level-${toast.level}`}>
              <strong>
                {LEVEL_LABEL[toast.level]}: {toast.title}
              </strong>
              {toast.message && <p>{toast.message}</p>}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
