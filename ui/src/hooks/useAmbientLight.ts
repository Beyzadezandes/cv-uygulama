import { useEffect } from 'react'

/**
 * Sayfanın arkasındaki yumuşak ışık fareyi yavaşça izler (CSS değişkenleri --mx / --my).
 * Kare başına en çok bir güncelleme yapılır; hareket azaltma tercihinde hiç çalışmaz.
 */
export function useAmbientLight() {
  useEffect(() => {
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return
    if (window.matchMedia?.('(pointer: coarse)').matches) return
    const root = document.documentElement
    let targetX = 0.5
    let targetY = 0.2
    let x = targetX
    let y = targetY
    let frame = 0
    const tick = () => {
      x += (targetX - x) * 0.08
      y += (targetY - y) * 0.08
      root.style.setProperty('--mx', `${(x * 100).toFixed(2)}%`)
      root.style.setProperty('--my', `${(y * 100).toFixed(2)}%`)
      frame = Math.abs(targetX - x) + Math.abs(targetY - y) > 0.001 ? requestAnimationFrame(tick) : 0
    }
    const onMove = (event: PointerEvent) => {
      targetX = event.clientX / window.innerWidth
      targetY = event.clientY / window.innerHeight
      if (!frame) frame = requestAnimationFrame(tick)
    }
    window.addEventListener('pointermove', onMove, { passive: true })
    return () => {
      window.removeEventListener('pointermove', onMove)
      cancelAnimationFrame(frame)
    }
  }, [])
}
