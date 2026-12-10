import { useState } from 'react'

/** Kariyerizin işareti: ui/public/favicon.png (logodaki kristal K, olduğu gibi) kullanılır (yeniden çizilmez, renkleri değiştirilmez).
 *  Dosya henüz yoksa geçici olarak "K" harfli marka rozeti gösterilir. */
export function BrandMark({ size = 36 }: { size?: number }) {
  const [missing, setMissing] = useState(false)
  if (missing) {
    return (
      <div className="brand-mark" style={{ width: size, height: size }} aria-hidden="true">
        K
      </div>
    )
  }
  return (
    <img
      className="brand-logo"
      src="/favicon.png"
      alt=""
      width={size}
      height={size}
      onError={() => setMissing(true)}
    />
  )
}

export function Brand({ className = '' }: { className?: string }) {
  return (
    <div className={`brand ${className}`.trim()}>
      <BrandMark />
      <div>
        <div className="brand-title">Kariyerizin</div>
        <div className="brand-sub">Kariyer Otomasyonu</div>
      </div>
    </div>
  )
}
