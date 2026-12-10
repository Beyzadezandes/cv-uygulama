import { IconSettings } from './icons'

export type SettingsKey = 'automation' | 'inbox'

const TABS: { key: SettingsKey; label: string }[] = [
  { key: 'automation', label: 'Otomasyon ve e-posta bildirimi' },
  { key: 'inbox', label: 'E-posta gelen kutusu (IMAP)' },
]

/** Ayarlar: profil menüsündeki "Ayarlar" ile açılır; otomasyon sayfaları burada toplanır. */
export default function SettingsTabs({ current, onGo }: { current: SettingsKey; onGo: (key: SettingsKey) => void }) {
  return (
    <div className="settings-head">
      <div className="settings-title">
        <IconSettings className="settings-icon" /> Ayarlar
      </div>
      <div className="auth-tabs settings-tabs" role="tablist" aria-label="Ayarlar">
        {TABS.map((tab) => (
          <button
            key={tab.key}
            type="button"
            role="tab"
            aria-selected={current === tab.key}
            className={`auth-tab ${current === tab.key ? 'active' : ''}`}
            onClick={() => onGo(tab.key)}
          >
            {tab.label}
          </button>
        ))}
      </div>
    </div>
  )
}
