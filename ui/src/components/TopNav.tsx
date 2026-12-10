import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import type { JobPostingView, PickDecision, User } from '../types'
import { CrystalK, Wordmark } from './brand/CrystalK'
import {
  IconBook,
  IconBookmark,
  IconChevronDown,
  IconLogout,
  IconMenu,
  IconMoon,
  IconSettings,
  IconSparkles,
  IconSun,
  IconUser,
  IconX,
} from './icons'
import { applyUrlOf, ProgressBadge } from './jobs/shared'
import { ScorePill, Spinner } from './ui'

/**
 * Fareyle üstüne gelince (veya tıklayınca / klavyeyle odaklanınca) açılan menü.
 * Tıklamalı cihazlarda da çalışır; Esc veya dışarı tıklama kapatır.
 */
export function HoverMenu({
  label,
  className = '',
  panelClassName = '',
  align = 'left',
  active = false,
  title,
  onTriggerClick,
  children,
}: {
  /** Verilirse düğmeye tıklamak menüyü açmak yerine bunu çalıştırır (üzerine gelince önizleme yine açılır). */
  onTriggerClick?: () => void
  label: ReactNode
  className?: string
  panelClassName?: string
  align?: 'left' | 'right'
  active?: boolean
  title?: string
  children: (close: () => void) => ReactNode
}) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  const timer = useRef<number | undefined>(undefined)

  const close = useCallback(() => {
    window.clearTimeout(timer.current)
    setOpen(false)
  }, [])

  useEffect(() => {
    if (!open) return
    const onDown = (event: MouseEvent) => {
      if (ref.current && !ref.current.contains(event.target as Node)) setOpen(false)
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  useEffect(() => () => window.clearTimeout(timer.current), [])

  return (
    <div
      ref={ref}
      className={`hmenu ${open ? 'open' : ''} ${className}`}
      onMouseEnter={() => {
        window.clearTimeout(timer.current)
        setOpen(true)
      }}
      onMouseLeave={() => {
        window.clearTimeout(timer.current)
        timer.current = window.setTimeout(() => setOpen(false), 180)
      }}
      onBlur={(event) => {
        if (!ref.current?.contains(event.relatedTarget as Node)) setOpen(false)
      }}
    >
      <button
        type="button"
        className={`hmenu-trigger ${active ? 'active' : ''}`}
        aria-haspopup="true"
        aria-expanded={open}
        title={title}
        onClick={() => {
          if (onTriggerClick) {
            close()
            onTriggerClick()
          } else setOpen((v) => !v)
        }}
      >
        {label}
      </button>
      {open && <div className={`hmenu-panel ${align} ${panelClassName}`}>{children(close)}</div>}
    </div>
  )
}

export type NavLink<K extends string> = { key: K; label: string; hint: string }
export type NavGroup<K extends string> = { title: string; items: NavLink<K>[]; admin?: boolean }

interface Props<K extends string> {
  groups: NavGroup<K>[]
  current: K
  onGo: (key: K) => void
  user: User
  roleLabel: string
  theme: 'light' | 'dark'
  onToggleTheme: () => void
  onLogout: () => void
  onAccount: () => void
  onReplayIntro: () => void
  /** Ayarlar: otomasyon, e-posta bildirimi ve gelen kutusu */
  onSettings: () => void
  llmConfigured: boolean
  picked: JobPostingView[]
  onOpenPicked: () => void
  onGenerate: (jobId: string) => void
  onReviewJob: (jobId: string) => void
  onUnpick: (jobId: string, decision: PickDecision) => Promise<void>
  extra?: ReactNode
}

/** Üst menü: bölümler, Seçtiklerim kısayolu, bildirimler ve profil menüsü (Çıkış dahil). */
export default function TopNav<K extends string>({
  groups,
  current,
  onGo,
  user,
  roleLabel,
  theme,
  onToggleTheme,
  onLogout,
  onAccount,
  onReplayIntro,
  onSettings,
  llmConfigured,
  picked,
  onOpenPicked,
  onGenerate,
  onReviewJob,
  onUnpick,
  extra,
}: Props<K>) {
  const [mobileOpen, setMobileOpen] = useState(false)
  const [removing, setRemoving] = useState<string | null>(null)
  const initial = (user.display_name || user.email).trim().charAt(0).toLocaleUpperCase('tr-TR')
  const go = (key: K, close?: () => void) => {
    close?.()
    setMobileOpen(false)
    onGo(key)
  }
  const top = [...picked]
    .sort((a, b) => (b.analysis?.match_score ?? -1) - (a.analysis?.match_score ?? -1))
    .slice(0, 6)

  return (
    <header className="topnav">
      <div className="topnav-inner">
        <button
          className="icon-btn topnav-burger"
          type="button"
          aria-label={mobileOpen ? 'Menüyü kapat' : 'Menüyü aç'}
          aria-expanded={mobileOpen}
          onClick={() => setMobileOpen((v) => !v)}
        >
          {mobileOpen ? <IconX /> : <IconMenu />}
        </button>

        <button className="topnav-brand" type="button" onClick={() => go(groups[0].items[0].key)} title="Genel Bakış">
          <CrystalK size={32} />
          <Wordmark className="topnav-brand-name" />
        </button>

        <nav className={`topnav-links ${mobileOpen ? 'open' : ''}`} aria-label="Ana menü">
          {groups.map((group) =>
            group.items.length === 1 ? (
              <button
                key={group.title}
                type="button"
                className={`topnav-link ${current === group.items[0].key ? 'active' : ''}`}
                aria-current={current === group.items[0].key ? 'page' : undefined}
                title={group.items[0].hint}
                onClick={() => go(group.items[0].key)}
              >
                {group.items[0].label}
              </button>
            ) : (
              <HoverMenu
                key={group.title}
                className={group.admin ? 'admin' : ''}
                active={group.items.some((item) => item.key === current)}
                label={
                  <>
                    {group.title} <IconChevronDown className="chev" />
                  </>
                }
              >
                {(close) => (
                  <ul className="menu-list">
                    {group.items.map((item) => (
                      <li key={item.key}>
                        <button
                          type="button"
                          className={`menu-item ${current === item.key ? 'active' : ''}`}
                          aria-current={current === item.key ? 'page' : undefined}
                          onClick={() => go(item.key, close)}
                        >
                          <span className="menu-item-label">{item.label}</span>
                          <span className="menu-item-hint">{item.hint}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </HoverMenu>
            ),
          )}
        </nav>

        <div className="topnav-right">
          <HoverMenu
            align="right"
            className="shortcut"
            panelClassName="shortcut-panel"
            title="Seçtiğim ilanlar sayfasını aç"
            onTriggerClick={onOpenPicked}
            label={
              <>
                <IconBookmark className="chev-lg" />
                <span className="shortcut-label">Seçtiklerim</span>
                <span className={`shortcut-count ${picked.length ? '' : 'zero'}`}>{picked.length}</span>
              </>
            }
          >
            {(close) => (
              <div className="stack-sm">
                <div className="spread">
                  <strong>Seçtiğim ilanlar</strong>
                  <span className="small muted">{picked.length} ilan</span>
                </div>
                {top.length === 0 ? (
                  <p className="small muted" style={{ margin: 0 }}>
                    Henüz seçim yok. İncele &amp; seç sayfasında beğendiğiniz ilanlarda <strong>Seç</strong>’e basın.
                  </p>
                ) : (
                  <ul className="shortcut-list">
                    {top.map((job) => (
                      <li key={job.id} className="shortcut-item">
                        <button
                          type="button"
                          className="shortcut-job"
                          onClick={() => {
                            close()
                            onReviewJob(job.id)
                          }}
                          title="İlanı oku"
                        >
                          <span className="shortcut-job-title">{job.title || 'Başlıksız ilan'}</span>
                          <span className="shortcut-job-sub">
                            {job.company || 'Şirket yok'} <ProgressBadge job={job} />
                          </span>
                        </button>
                        {job.analysis && <ScorePill score={job.analysis.match_score} />}
                        <div className="shortcut-actions">
                          <button
                            className="btn btn-sm btn-primary"
                            type="button"
                            title={job.application_id ? 'CV’yi aç' : 'İlana özel CV üret'}
                            onClick={() => {
                              close()
                              onGenerate(job.id)
                            }}
                          >
                            <IconSparkles className="btn-icon" /> {job.application_id ? 'Aç' : 'CV'}
                          </button>
                          {applyUrlOf(job) && (
                            <a
                              className="btn btn-sm"
                              href={applyUrlOf(job)}
                              target="_blank"
                              rel="noopener noreferrer"
                              title="Kaynağında aç"
                            >
                              İlan
                            </a>
                          )}
                          <button
                            className="icon-btn sm"
                            type="button"
                            title="Listeden çıkar"
                            disabled={removing === job.id}
                            onClick={async () => {
                              setRemoving(job.id)
                              try {
                                await onUnpick(job.id, '')
                              } finally {
                                setRemoving(null)
                              }
                            }}
                          >
                            {removing === job.id ? <Spinner /> : <IconX />}
                          </button>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
                <button
                  className="btn btn-sm btn-block"
                  type="button"
                  onClick={() => {
                    close()
                    onOpenPicked()
                  }}
                >
                  Tümünü gör{picked.length > top.length ? ` (${picked.length})` : ''} →
                </button>
              </div>
            )}
          </HoverMenu>

          {extra}

          <HoverMenu
            align="right"
            className="profile"
            panelClassName="profile-panel"
            title="Profil"
            label={
              <>
                <span className="user-avatar">{initial}</span>
                <IconChevronDown className="chev" />
              </>
            }
          >
            {(close) => (
              <div className="stack-sm">
                <div className="profile-head">
                  <span className="user-avatar lg">{initial}</span>
                  <div style={{ minWidth: 0 }}>
                    <div className="truncate" style={{ fontWeight: 650 }}>
                      {user.display_name || user.email}
                    </div>
                    <div className="small muted truncate">{user.email}</div>
                    <div className="small muted">
                      {roleLabel}
                      {user.is_owner ? ' · Uygulama sahibi' : ''}
                    </div>
                  </div>
                </div>
                <div className="menu-sep" />
                <button
                  type="button"
                  className="menu-row"
                  onClick={() => {
                    close()
                    setMobileOpen(false)
                    onAccount()
                  }}
                >
                  <IconUser className="menu-icon" /> Hesabım
                </button>
                <button
                  type="button"
                  className="menu-row"
                  onClick={() => {
                    close()
                    setMobileOpen(false)
                    onSettings()
                  }}
                >
                  <IconSettings className="menu-icon" /> Ayarlar
                </button>
                <button
                  type="button"
                  className="menu-row"
                  onClick={() => {
                    close()
                    setMobileOpen(false)
                    onReplayIntro()
                  }}
                >
                  <IconSparkles className="menu-icon" /> İzi Tekrar İzle
                </button>
                <button type="button" className="menu-row" onClick={onToggleTheme}>
                  {theme === 'light' ? <IconMoon className="menu-icon" /> : <IconSun className="menu-icon" />}
                  {theme === 'light' ? 'Koyu tema' : 'Açık tema'}
                </button>
                {user.role === 'admin' && (
                  <a className="menu-row" href="/docs" target="_blank" rel="noreferrer" onClick={close}>
                    <IconBook className="menu-icon" /> API belgeleri
                  </a>
                )}
                <div className="menu-note small muted">
                  <span className={`status-dot ${llmConfigured ? 'on' : ''}`} /> Dil modeli{' '}
                  {llmConfigured ? 'bağlı' : 'kapalı (yerel üretim)'}
                </div>
                <div className="menu-sep" />
                <button
                  type="button"
                  className="menu-row danger"
                  onClick={() => {
                    close()
                    onLogout()
                  }}
                >
                  <IconLogout className="menu-icon" /> Çıkış yap
                </button>
              </div>
            )}
          </HoverMenu>
        </div>
      </div>
    </header>
  )
}
