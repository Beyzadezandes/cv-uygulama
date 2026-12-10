import { useEffect } from 'react'

/**
 * Sayfanın arkasındaki yumuşak ışık fareyi yavaşça izler.
 *
 * Performans: ışık ayrı bir sabit katmandır ve yalnızca `transform` ile kaydırılır
 * (GPU'da birleştirilir; sayfa yeniden boyanmaz, stil yeniden hesaplanmaz). Yıldız
 * katmanı konumu `window.__ambientLight` üzerinden okur. Hareket azaltma tercihinde
 * ve dokunmatik cihazlarda çalışmaz.
 */
declare global {
  interface Window {
    __ambientLight?: { x: number; y: number }
  }
}

export function useAmbientLight() {
  useEffect(() => {
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return
    if (window.matchMedia?.('(pointer: coarse)').matches) return
    const glow = document.querySelector<HTMLElement>('.ambient-glow')
    let targetX = 0.5
    let targetY = 0.2
    let x = targetX
    let y = targetY
    let frame = 0
    const shared = { x: x * window.innerWidth, y: y * window.innerHeight }
    window.__ambientLight = shared
    const apply = () => {
      shared.x = x * window.innerWidth
      shared.y = y * window.innerHeight
      if (glow) glow.style.transform = `translate3d(${shared.x.toFixed(1)}px, ${shared.y.toFixed(1)}px, 0)`
    }
    const tick = () => {
      x += (targetX - x) * 0.08
      y += (targetY - y) * 0.08
      apply()
      frame = Math.abs(targetX - x) + Math.abs(targetY - y) > 0.001 ? requestAnimationFrame(tick) : 0
    }
    const onMove = (event: PointerEvent) => {
      targetX = event.clientX / window.innerWidth
      targetY = event.clientY / window.innerHeight
      if (!frame) frame = requestAnimationFrame(tick)
    }
    apply()
    window.addEventListener('pointermove', onMove, { passive: true })
    return () => {
      window.removeEventListener('pointermove', onMove)
      cancelAnimationFrame(frame)
      delete window.__ambientLight
    }
  }, [])
}
