import { useEffect, useRef } from 'react'

/**
 * Fareyi izleyen su yeşili ışığın arkasındaki mikro yıldızlar.
 *
 * Üç derinlik katmanı vardır: sayfa kaydırıldıkça yıldızlar paralaksla (içerikten yavaş)
 * kayar, fare hareketinin yönüne hafifçe sürüklenir ve kendi kendine çok yavaş akar; uzak
 * yıldızlar daha yavaş, yakınlar daha hızlıdır. Her yıldız kendi ritminde parıldar.
 * Yıldızlar yalnızca ışığın altında görünür. Performans için yalnızca ışık dairesindeki
 * yıldızlar, ~30 kare/sn çizilir; maske tuvalin içinde uygulanır (CSS maskesi her karede
 * yeniden boyamaya yol açıyordu). Sekme gizliyken durur; "hareketi azalt" açıksa hiç çizilmez.
 */
type Star = { x: number; y: number; r: number; depth: number; phase: number; speed: number; hue: number }

const LAYERS = [
  { depth: 0.18, size: 0.8, share: 0.5 },
  { depth: 0.38, size: 1.1, share: 0.33 },
  { depth: 0.7, size: 1.6, share: 0.17 },
] as const

export default function StarField() {
  const ref = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const canvas = ref.current
    const ctx = canvas?.getContext('2d')
    if (!canvas || !ctx) return
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return

    let stars: Star[] = []
    let w = 0
    let h = 0
    let dpr = 1
    let frame = 0
    let last = performance.now()
    let drift = 0
    // Fare sürüklemesi: hedefe yumuşakça yaklaşır (yıldızlar ışığın gittiği yöne kayar gibi).
    let pointerX = 0
    let pointerY = 0
    let pullX = 0
    let pullY = 0
    let lastPX = -1
    let lastPY = -1
    let swipeX = 0
    let swipeY = 0

    const build = () => {
      dpr = Math.min(1.25, window.devicePixelRatio || 1)
      w = window.innerWidth
      h = window.innerHeight
      canvas.width = Math.round(w * dpr)
      canvas.height = Math.round(h * dpr)
      canvas.style.width = `${w}px`
      canvas.style.height = `${h}px`
      const count = Math.round(Math.min(300, (w * h) / 6500))
      stars = []
      for (const layer of LAYERS) {
        const n = Math.round(count * layer.share)
        for (let i = 0; i < n; i++) {
          stars.push({
            x: Math.random() * w,
            y: Math.random() * h,
            r: layer.size * (0.6 + Math.random() * 0.8),
            depth: layer.depth * (0.85 + Math.random() * 0.3),
            phase: Math.random() * Math.PI * 2,
            speed: 0.6 + Math.random() * 1.6,
            hue: Math.random(),
          })
        }
      }
    }

    const dark = () => document.documentElement.getAttribute('data-theme') === 'dark'

    const FRAME_MS = 1000 / 30
    let lastDraw = 0
    const draw = (now: number) => {
      frame = 0
      if (document.hidden) return
      // ~30 kare/sn yeterli: yavaş akan yıldızlarda fark edilmez, yükü yarıya indirir.
      if (now - lastDraw < FRAME_MS) {
        frame = requestAnimationFrame(draw)
        return
      }
      lastDraw = now
      const dt = Math.min(64, now - last) / 1000
      last = now
      drift += dt * 14 // kendiliğinden çok yavaş akış (px/sn, en yakın katmanda)
      pullX += (pointerX - pullX) * 0.06
      pullY += (pointerY - pullY) * 0.06
      swipeX *= 0.94
      swipeY *= 0.94
      const scroll = window.scrollY
      const night = dark()

      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      ctx.clearRect(0, 0, w, h)
      // Işık dairesi (yıldızlar yalnızca burada görünür).
      const light = window.__ambientLight ?? { x: w / 2, y: h * 0.2 }
      const radius = Math.max(w, h) * 0.3 * 0.78
      const r2 = radius * radius
      for (const s of stars) {
        // Kaydırma paralaksı + akış + fare sürüklemesi; ekran kenarında sarılır.
        let x = s.x - (pullX * 60 + swipeX) * s.depth - drift * s.depth * 0.35
        let y = s.y - scroll * s.depth * 0.45 - (pullY * 40 + swipeY) * s.depth + drift * s.depth
        x = ((x % w) + w) % w
        y = ((y % h) + h) % h
        const ddx = x - light.x
        const ddy = y - light.y
        const d2 = ddx * ddx + ddy * ddy
        if (d2 > r2) continue
        const fade = 1 - Math.sqrt(d2) / radius // ışığın kenarına doğru söner
        const tw = 0.55 + 0.45 * Math.sin(now / 1000 * s.speed + s.phase)
        const alpha = Math.min(1, (night ? 0.7 : 0.85) * tw * (0.55 + s.depth) * Math.min(1, fade * 1.6))
        const color = night
          ? s.hue < 0.7
            ? `rgba(234,248,248,${alpha.toFixed(3)})`
            : `rgba(133,145,200,${alpha.toFixed(3)})`
          : s.hue < 0.7
            ? `rgba(46,128,133,${alpha.toFixed(3)})`
            : `rgba(110,122,190,${alpha.toFixed(3)})`
        ctx.fillStyle = color
        if (s.r < 0.9) {
          ctx.fillRect(x - s.r / 2, y - s.r / 2, s.r, s.r)
        } else {
          ctx.beginPath()
          ctx.arc(x, y, s.r, 0, Math.PI * 2)
          ctx.fill()
          // Yakın, parlak yıldızlarda dört köşeli ince ışık (mikro "yıldız" parıltısı).
          if (s.depth > 0.6 && tw > 0.8) {
            const l = s.r * 3.2 * tw
            ctx.fillRect(x - l, y - 0.35, l * 2, 0.7)
            ctx.fillRect(x - 0.35, y - l, 0.7, l * 2)
          }
        }
      }
      frame = requestAnimationFrame(draw)
    }

    const start = () => {
      if (!frame && !document.hidden) {
        last = performance.now()
        frame = requestAnimationFrame(draw)
      }
    }
    const onMove = (e: PointerEvent) => {
      pointerX = e.clientX / w - 0.5
      pointerY = e.clientY / h - 0.5
      if (lastPX >= 0) {
        // Hızlı fare hareketi yıldızları o yöne doğru "kaydırır".
        swipeX = Math.max(-120, Math.min(120, swipeX + (e.clientX - lastPX) * 0.35))
        swipeY = Math.max(-120, Math.min(120, swipeY + (e.clientY - lastPY) * 0.35))
      }
      lastPX = e.clientX
      lastPY = e.clientY
    }
    const onResize = () => build()
    const onVisibility = () => (document.hidden ? cancelAnimationFrame(frame) : start())

    build()
    start()
    window.addEventListener('pointermove', onMove, { passive: true })
    window.addEventListener('resize', onResize)
    document.addEventListener('visibilitychange', onVisibility)
    return () => {
      cancelAnimationFrame(frame)
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('resize', onResize)
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [])

  return <canvas ref={ref} className="star-field" aria-hidden="true" />
}
