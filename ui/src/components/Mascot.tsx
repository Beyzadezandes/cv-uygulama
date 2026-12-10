/**
 * Kariyerİzin karakterleri. İlan seçiminden CV gönderimine kadar kullanıcıya eşlik ederler.
 *  - karar  : gözlüklü bilge baykuş — Geç/Seç ve onay (karar) alanları
 *  - dongu  : göbekli, bıkkın ördek — uyarılar, hatalar, uzun beklemeler
 *  - azim   : jet gibi neşeli sincap — başarılar (ilan seçildi, CV hazır, onaylandı)
 *  - acaba  : meraklı ama çekingen kedi — sorular, ipuçları, boş listeler
 */
export type MascotName = 'karar' | 'dongu' | 'azim' | 'acaba'

/** 3D karakter görselleri (ui/public/mascots/*.png) eklenene kadar karakterler gösterilmez. */
export const MASCOTS_ENABLED = false

const LABEL: Record<MascotName, string> = {
  karar: 'Karar, bilge baykuş',
  dongu: 'Döngü, bıkkın ördek',
  azim: 'Azim, neşeli sincap',
  acaba: 'Acaba, meraklı kedi',
}

export function Mascot({
  name,
  size = 40,
  className = '',
  decorative = true,
  fallback = null,
}: {
  /** Karakterler kapalıyken yerine gösterilecek öğe. */
  fallback?: React.ReactNode
  name: MascotName
  size?: number
  className?: string
  /** true ise ekran okuyucudan gizlenir (yanındaki metin zaten anlatıyor). */
  decorative?: boolean
}) {
  if (!MASCOTS_ENABLED) return <>{fallback}</>
  return (
    <img
      className={`mascot mascot-${name} ${className}`}
      src={`/mascots/${name}.png`}
      width={size}
      height={size}
      alt={decorative ? '' : LABEL[name]}
      aria-hidden={decorative || undefined}
      title={LABEL[name].split(',')[0]}
      draggable={false}
    />
  )
}

/** Karakter + küçük konuşma balonu. */
export function MascotSays({
  name,
  children,
  size = 44,
  className = '',
}: {
  name: MascotName
  children: React.ReactNode
  size?: number
  className?: string
}) {
  if (!MASCOTS_ENABLED) return <>{children}</>
  return (
    <div className={`mascot-says ${className}`}>
      <Mascot name={name} size={size} />
      <div className="mascot-bubble">{children}</div>
    </div>
  )
}

export const MASCOT_FOR_ALERT: Record<'info' | 'error' | 'success' | 'warning', MascotName> = {
  info: 'acaba',
  error: 'dongu',
  warning: 'dongu',
  success: 'azim',
}

/** Geç/Seç alanının yanındaki eşlikçi: karara göre karakter ve söz değişir. */
export function DecisionBuddy({
  pick,
  low = false,
  compact = false,
}: {
  pick?: string | null
  low?: boolean
  compact?: boolean
}) {
  if (!MASCOTS_ENABLED) return null
  let name: MascotName = 'karar'
  let text = low ? 'Uyum düşük. Yine de bir göz at, karar senin.' : 'Geç mi, seç mi? İlanı oku, karar senin.'
  if (pick === 'picked') {
    name = 'azim'
    text = 'Harika seçim! Şimdi ilana özel CV üretebilirsin.'
  } else if (pick === 'passed') {
    name = 'dongu'
    text = 'Peki… bu olmadı. Sıradakine bakalım.'
  }
  return (
    <div className={`decision-buddy ${compact ? 'compact' : ''}`} aria-live="polite" key={name}>
      <Mascot name={name} size={compact ? 38 : 46} />
      <span className="mascot-bubble">{text}</span>
    </div>
  )
}
