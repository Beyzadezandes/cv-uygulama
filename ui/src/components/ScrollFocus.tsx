import { useEffect, useRef, type ReactNode } from 'react'

/**
 * Aşağı kaydırdıkça içeriği yakınlaştırıp sayfanın ortasına getirir (CV inceleme alanı).
 *
 * İçerik ekranın dikey ortasına yaklaştıkça büyür ve yatayda ekranın ortasına kayar; ortadan
 * uzaklaştıkça yerine döner. Odaktayken arka plan hafifçe kararır. Ölçüm, dönüştürülmeyen dış
 * kutudan yapılır; böylece büyüme ölçümü bozmaz. "Hareketi azalt" açıksa ya da dar ekranlarda
 * yalnızca hafif bir vurgu kalır.
 */
export function ScrollFocus({
  children,
  maxScale = 1.18,
  className = '',
  label,
  enabled = true,
}: {
  children: ReactNode
  /** false: kart büyümez; büyümüşse yumuşakça yerine döner. */
  enabled?: boolean
  maxScale?: number
  className?: string
  label?: string
}) {
  const outer = useRef<HTMLDivElement>(null)
  const inner = useRef<HTMLDivElement>(null)
  const dim = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const box = outer.current
    const el = inner.current
    if (!box || !el) return
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)')
    let frame = 0
    let current = 0

    const measure = () => {
      frame = 0
      const r = box.getBoundingClientRect()
      const vh = window.innerHeight
      const vw = document.documentElement.clientWidth
      // Üstteki yapışkan menü ve adım çubuğunun altında kalan görünür alanın ortası hedeflenir.
      const bars = [...document.querySelectorAll<HTMLElement>('.app-nav, .topnav, .steps')]
        .map((b) => b.getBoundingClientRect().bottom)
        .filter((b) => b > 0 && b < vh / 2)
      const top = bars.length ? Math.max(...bars) + 12 : 0
      const visH = vh - top - 12
      const mid = top + visH / 2
      // Uzun içerikte, kutu ekranı doldurduğu sürece tam odakta kalır.
      const slack = Math.max(0, (r.height - visH) / 2)
      const dist = Math.max(0, Math.abs(r.top + r.height / 2 - mid) - slack)
      const raw = 1 - Math.min(1, dist / (vh * 0.55))
      const target = enabled ? raw * raw * (3 - 2 * raw) : 0 // yumuşak geçiş (smoothstep)
      // Kaydırmayı yumuşatarak izle: ani sıçrama olmaz, kare kare akar.
      current += (target - current) * (reduce.matches ? 1 : 0.22)
      if (Math.abs(target - current) < 0.002) current = target
      const p = current

      // Büyüyen kart ne yana ne de üst çubukların altına taşar.
      const room = Math.min((vw * 0.94) / Math.max(1, r.width), visH / Math.max(1, r.height))
      const scale = reduce.matches || vw < 900 ? 1 : 1 + (Math.min(maxScale, Math.max(1, room)) - 1) * p
      const dx = reduce.matches || vw < 900 ? 0 : (vw / 2 - (r.left + r.width / 2)) * p
      // Dikeyde de görünür alanın ortasına çekilir (kart ekrandan uzunsa çekilmez).
      const dy = reduce.matches || vw < 900 || r.height * scale > visH ? 0 : (mid - (r.top + r.height / 2)) * p
      el.style.transform =
        p > 0.001 ? `translate3d(${dx.toFixed(1)}px,${dy.toFixed(1)}px,0) scale(${scale.toFixed(4)})` : ''
      el.style.setProperty('--focus', p.toFixed(3))
      el.classList.toggle('is-focused', p > 0.85)
      if (dim.current) dim.current.style.opacity = String(Math.max(0, (p - 0.35) / 0.65).toFixed(3))
      if (current !== target) frame = requestAnimationFrame(measure)
    }
    const schedule = () => {
      if (!frame) frame = requestAnimationFrame(measure)
    }

    schedule()
    window.addEventListener('scroll', schedule, { passive: true })
    window.addEventListener('resize', schedule)
    const ro = new ResizeObserver(schedule)
    ro.observe(box)
    return () => {
      cancelAnimationFrame(frame)
      window.removeEventListener('scroll', schedule)
      window.removeEventListener('resize', schedule)
      ro.disconnect()
    }
  }, [maxScale, enabled])

  return (
    <div ref={outer} className={`scroll-focus ${className}`.trim()}>
      <div ref={dim} className="scroll-focus-dim" aria-hidden="true" />
      <div ref={inner} className="scroll-focus-inner" aria-label={label}>
        {children}
      </div>
    </div>
  )
}
