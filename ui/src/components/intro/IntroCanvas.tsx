import { useEffect, useRef } from 'react'
import {
  ALL_SHAPES,
  COLUMN,
  LEG,
  STAR,
  STONES,
  VIEW,
  SHAPE_BOUNDS,
  GLASS,
  centroid,
  facets,
  glassTint,
  insetPolygon,
  rgba,
  starFacets,
  starPoints,
  stepAnchor,
  type CrystalShape,
  type Pt,
} from '../brand/kGeometry'

/**
 * Açılış animasyonu (HTML5 Canvas, requestAnimationFrame, ~60 fps):
 *  1. Fasetli kristal K kurulur.
 *  2. Küçük, gölge gibi ayak izleri (sağ/sol dönüşümlü) yedi taşa basar; her basışta taş
 *     yay fiziğiyle (stiffness/damping) geri-aşağı esner ve halka yayar.
 *  3. Yıldız büyür; içinden tek kanatlı bir kapı silüeti, arkasındaki ışığa karşı açılır.
 *  4. Kapıdan başlayan çatlaklar camın içinde yayılır; K düzensiz kristal parçalara
 *     ayrılır. Parçalar derinlikte takla atar, ışığı yakaladıkça parlar, yerçekimiyle düşer.
 *  5. Parçalar dalga hâlinde yerine oturur; K kendi hareketiyle yaşar (basamaklar nefes
 *     alır, yıldız döner, fareye doğru eğilir, taşa tıklanınca taş esner).
 */

// ---- Zaman çizelgesi (saniye)
const STEP_START = 1.5
const STEP_GAP = 0.4
const STEP_TIMES = STONES.map((_, i) => STEP_START + i * STEP_GAP)
const STAR_GROW = STEP_TIMES[STEP_TIMES.length - 1] + 0.2
const DOOR_IN = STAR_GROW + 0.6
const DOOR_OPEN = DOOR_IN + 0.35
const DOOR_OPEN_END = DOOR_OPEN + 0.7
const CRACK = DOOR_OPEN_END
const CRACK_SPREAD = 0.7
const EXPLODE = CRACK + CRACK_SPREAD
const RETURN_START = EXPLODE + 1.6
const RETURN_STAGGER = 0.35
const RETURN_DUR = 0.85
const LAND = RETURN_START + RETURN_STAGGER + RETURN_DUR
const NOTIFY = LAND + 0.25
/** Atla/hareket azaltma: doğrudan son sahneye geçilen an. */
const FINAL = LAND + 0.8

// ---- Fizik
const STIFFNESS = 260
const DAMPING = 15
const IMPULSE = 520
const SHARD_DRAG = 2.4
const SHARD_GRAVITY = 260

/** Yıldızın açılıştaki büyüklüğü (logodakine göre) ve kapı silüeti ölçüleri. */
const STAR_BIG = 1.75
const DOOR = { w: 64, h: 104 } as const

const clamp01 = (v: number) => (v < 0 ? 0 : v > 1 ? 1 : v)
const easeOut = (v: number) => 1 - Math.pow(1 - clamp01(v), 3)
const easeIn = (v: number) => Math.pow(clamp01(v), 2)
const easeInOut = (v: number) => {
  const x = clamp01(v)
  return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2
}
const easeOutBack = (v: number) => {
  const x = clamp01(v)
  return 1 + 2.70158 * Math.pow(x - 1, 3) + 1.70158 * Math.pow(x - 1, 2)
}
const lerp = (a: number, b: number, t: number) => a + (b - a) * t

function tracePolygon(ctx: CanvasRenderingContext2D, points: readonly Pt[]) {
  ctx.beginPath()
  points.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)))
  ctx.closePath()
}

function area(points: readonly Pt[]): number {
  let a = 0
  for (let i = 0; i < points.length; i++) {
    const [x1, y1] = points[i]
    const [x2, y2] = points[(i + 1) % points.length]
    a += x1 * y2 - x2 * y1
  }
  return Math.abs(a) / 2
}

function inside(points: readonly Pt[], [x, y]: Pt): boolean {
  let hit = false
  for (let i = 0, j = points.length - 1; i < points.length; j = i++) {
    const [xi, yi] = points[i]
    const [xj, yj] = points[j]
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) hit = !hit
  }
  return hit
}

/** Dışbükey çokgeni bir doğruyla ikiye böler (doğru: p noktası, n normali). */
function splitConvex(poly: readonly Pt[], p: Pt, n: Pt): [Pt[], Pt[]] | null {
  const a: Pt[] = []
  const b: Pt[] = []
  const side = (v: Pt) => (v[0] - p[0]) * n[0] + (v[1] - p[1]) * n[1]
  for (let i = 0; i < poly.length; i++) {
    const cur = poly[i]
    const nxt = poly[(i + 1) % poly.length]
    const sc = side(cur)
    const sn = side(nxt)
    ;(sc >= 0 ? a : b).push(cur)
    if (sc >= 0 !== sn >= 0) {
      const t = sc / (sc - sn)
      const cut: Pt = [cur[0] + (nxt[0] - cur[0]) * t, cur[1] + (nxt[1] - cur[1]) * t]
      a.push(cut)
      b.push(cut)
    }
  }
  return a.length >= 3 && b.length >= 3 ? [a, b] : null
}

/**
 * Gerçek cam kırığına benzer düzensiz parçalar: çatlaklar çoğunlukla çarpma noktasından
 * dışa doğru (radyal), bir kısmı ona dik (halkasal) ilerler; parça boyutları değişkendir.
 */
function fracture(poly: Pt[], origin: Pt, minArea: number, depth = 0): Pt[][] {
  const a = area(poly)
  if (a < minArea * (0.6 + Math.random() * 0.8) || depth > 6) return [poly]
  const c = centroid(poly)
  const spread = Math.sqrt(a) * 0.4
  const jitter: Pt = [c[0] + (Math.random() - 0.5) * spread, c[1] + (Math.random() - 0.5) * spread]
  const rad = Math.atan2(c[1] - origin[1], c[0] - origin[0])
  const radial = Math.random() < 0.62
  const angle = (radial ? rad : rad + Math.PI / 2) + (Math.random() - 0.5) * 0.7
  const parts = splitConvex(poly, jitter, [-Math.sin(angle), Math.cos(angle)])
  if (!parts) return [poly]
  return [...fracture(parts[0], origin, minArea, depth + 1), ...fracture(parts[1], origin, minArea, depth + 1)]
}

// =====================================================================
// Hazır çizimler (sprite): pahalı gradyan/bulanıklık her karede yeniden yapılmaz.
// =====================================================================
type Sprite = { canvas: HTMLCanvasElement; x: number; y: number; w: number; h: number }
const PAD = 14

function newCanvas(w: number, h: number) {
  const canvas = document.createElement('canvas')
  canvas.width = Math.max(1, Math.ceil(w))
  canvas.height = Math.max(1, Math.ceil(h))
  return canvas
}

/**
 * Gerçekçi saydam cam: gövde arkasını gösterecek kadar saydam, kalın camın iç yansıması,
 * ışığa göre gölgelenmiş fasetler, cam tabla, Fresnel kenar parlaması ve kenarlarda hafif
 * renk kırılması (dispersiyon).
 */
function paintCrystal(g: CanvasRenderingContext2D, shape: CrystalShape) {
  const b = SHAPE_BOUNDS(shape.points)
  // Saydam gövde: üstte daha ince (açık), altta daha kalın (yoğun) cam.
  const base = g.createLinearGradient(b.minX, b.minY, b.maxX, b.maxY)
  base.addColorStop(0, rgba(shape.fill[0], GLASS.body))
  base.addColorStop(1, rgba(shape.fill[1], GLASS.bodyDeep))
  tracePolygon(g, shape.points)
  g.fillStyle = base
  g.fill()
  // Camın içinden geçen ışık: ortası hafif aydınlık.
  const [cx, cy] = [(b.minX + b.maxX) / 2, (b.minY + b.maxY) / 2]
  const inner = g.createRadialGradient(cx - (b.maxX - b.minX) * 0.15, cy - (b.maxY - b.minY) * 0.2, 0, cx, cy, Math.max(b.maxX - b.minX, b.maxY - b.minY) * 0.7)
  inner.addColorStop(0, 'rgba(255,255,255,0.28)')
  inner.addColorStop(1, 'rgba(255,255,255,0)')
  tracePolygon(g, shape.points)
  g.fillStyle = inner
  g.fill()
  const { ring, table } = facets(shape.points)
  for (const facet of ring) {
    for (const tint of glassTint(facet.shade)) {
      tracePolygon(g, facet.points)
      g.fillStyle = tint
      g.fill()
    }
  }
  // Kalın camın iç yüzeyi: kenara paralel ince renkli yansıma.
  tracePolygon(g, insetPolygon(shape.points))
  g.lineJoin = 'round'
  g.lineWidth = 5
  g.strokeStyle = rgba(shape.edge, 0.32)
  g.stroke()
  const tb = SHAPE_BOUNDS(table)
  const glass = g.createLinearGradient(tb.minX, tb.minY, tb.maxX, tb.maxY)
  glass.addColorStop(0, 'rgba(255,255,255,0.55)')
  glass.addColorStop(0.38, 'rgba(255,255,255,0.06)')
  glass.addColorStop(0.5, 'rgba(255,255,255,0.5)')
  glass.addColorStop(0.56, 'rgba(255,255,255,0.03)')
  glass.addColorStop(1, 'rgba(255,255,255,0.14)')
  tracePolygon(g, table)
  g.fillStyle = glass
  g.fill()
  g.lineWidth = 3
  g.strokeStyle = 'rgba(255,255,255,0.7)'
  g.stroke()
  g.beginPath()
  shape.points.forEach(([x, y], i) => {
    g.moveTo(x, y)
    g.lineTo(table[i][0], table[i][1])
  })
  g.lineWidth = 2
  g.strokeStyle = 'rgba(255,255,255,0.45)'
  g.stroke()
  // Işığa bakan kenarlarda parlak çizgi (speküler).
  for (const facet of ring) {
    if (facet.shade < 0.25) continue
    g.beginPath()
    g.moveTo(facet.points[0][0], facet.points[0][1])
    g.lineTo(facet.points[1][0], facet.points[1][1])
    g.lineWidth = 8
    g.strokeStyle = `rgba(255,255,255,${(0.7 * facet.shade).toFixed(3)})`
    g.stroke()
  }
  // Dispersiyon: kenar ışığı şeftali ve su yeşiline hafifçe ayrışır.
  g.save()
  g.translate(2.4, 1.6)
  tracePolygon(g, shape.points)
  g.lineWidth = 3
  g.strokeStyle = 'rgba(229,147,121,0.45)'
  g.stroke()
  g.translate(-4.8, -3.2)
  tracePolygon(g, shape.points)
  g.strokeStyle = 'rgba(98,181,184,0.5)'
  g.stroke()
  g.restore()
  // Fresnel: dış kenar koyu renkli, hemen içinde beyaz ışık çizgisi.
  tracePolygon(g, shape.points)
  g.lineWidth = 6
  g.strokeStyle = rgba(shape.edge, 0.85)
  g.stroke()
  tracePolygon(g, insetPolygon(shape.points, 0.975))
  g.lineWidth = 2.2
  g.strokeStyle = `rgba(255,255,255,${GLASS.rim})`
  g.stroke()
}

function paintStar(g: CanvasRenderingContext2D) {
  const pts = starPoints()
  const fill = g.createRadialGradient(STAR.cx, STAR.cy, 0, STAR.cx, STAR.cy, STAR.outer)
  fill.addColorStop(0, 'rgba(255,255,255,0.95)')
  fill.addColorStop(0.45, 'rgba(234,248,248,0.6)')
  fill.addColorStop(1, 'rgba(159,214,216,0.45)')
  tracePolygon(g, pts)
  g.fillStyle = fill
  g.fill()
  for (const facet of starFacets(pts)) {
    for (const tint of glassTint(facet.shade)) {
      tracePolygon(g, facet.points)
      g.fillStyle = tint
      g.fill()
    }
  }
  tracePolygon(g, pts)
  g.lineJoin = 'round'
  g.lineWidth = 6
  g.strokeStyle = 'rgba(95,174,178,0.85)'
  g.stroke()
  tracePolygon(g, insetPolygon(pts, 0.96))
  g.lineWidth = 2
  g.strokeStyle = 'rgba(255,255,255,0.9)'
  g.stroke()
}

function makeSprite(points: readonly Pt[], k: number, paint: (g: CanvasRenderingContext2D) => void): Sprite {
  const b = SHAPE_BOUNDS(points)
  const w = b.maxX - b.minX + PAD * 2
  const h = b.maxY - b.minY + PAD * 2
  const canvas = newCanvas(w * k, h * k)
  const g = canvas.getContext('2d')
  if (g) {
    g.scale(k, k)
    g.translate(PAD - b.minX, PAD - b.minY)
    paint(g)
  }
  return { canvas, x: b.minX - PAD, y: b.minY - PAD, w, h }
}

const FOOT_W = 120
const FOOT_H = 70

/** Gölge gibi, yumuşak kenarlı ayakkabı izi (taban + ayrı topuk); sağ ve sol ayna görüntüsü. */
function makeFootSprite(side: 1 | -1, k: number): HTMLCanvasElement {
  const canvas = newCanvas(FOOT_W * k, FOOT_H * k)
  const g = canvas.getContext('2d')
  if (!g) return canvas
  g.scale(k, k)
  g.translate(FOOT_W / 2 + 4, FOOT_H / 2)
  g.scale(1, side)
  const sole = () => {
    g.beginPath()
    g.moveTo(-6, -8)
    g.bezierCurveTo(6, -13, 22, -19, 38, -17)
    g.bezierCurveTo(56, -15, 60, 2, 52, 11)
    g.bezierCurveTo(44, 19, 26, 16, 14, 13)
    g.bezierCurveTo(4, 10, -2, 9, -6, 8)
    g.bezierCurveTo(-9, 3, -9, -3, -6, -8)
    g.closePath()
  }
  const heel = () => {
    g.beginPath()
    g.moveTo(-15, -9)
    g.lineTo(-33, -8)
    g.bezierCurveTo(-46, -8, -46, 9, -33, 9)
    g.lineTo(-15, 9)
    g.bezierCurveTo(-12, 3, -12, -3, -15, -9)
    g.closePath()
  }
  // yumuşak yarı gölge + daha koyu temas gölgesi
  g.filter = `blur(${Math.max(1.2, 4 * k).toFixed(2)}px)`
  g.fillStyle = 'rgba(26,33,48,0.42)'
  sole()
  g.fill()
  heel()
  g.fill()
  g.filter = `blur(${Math.max(0.5, 1.2 * k).toFixed(2)}px)`
  g.fillStyle = 'rgba(26,33,48,0.38)'
  g.save()
  g.translate(2, 0)
  g.scale(0.86, 0.78)
  sole()
  g.fill()
  heel()
  g.fill()
  g.restore()
  g.filter = 'none'
  return canvas
}

/** Beyaz, bulanık küçük yıldız (dört kollu ışıltı). */
function makeStarDust(px: number): HTMLCanvasElement {
  const canvas = newCanvas(px, px)
  const g = canvas.getContext('2d')
  if (!g) return canvas
  const c = px / 2
  const halo = g.createRadialGradient(c, c, 0, c, c, c)
  halo.addColorStop(0, 'rgba(255,255,255,1)')
  halo.addColorStop(0.16, 'rgba(255,255,255,0.85)')
  halo.addColorStop(0.42, 'rgba(214,244,244,0.22)')
  halo.addColorStop(1, 'rgba(214,244,244,0)')
  g.fillStyle = halo
  g.fillRect(0, 0, px, px)
  g.fillStyle = 'rgba(255,255,255,0.9)'
  for (const rot of [0, Math.PI / 2]) {
    g.save()
    g.translate(c, c)
    g.rotate(rot)
    g.beginPath()
    g.moveTo(-c, 0)
    g.quadraticCurveTo(0, -px * 0.03, c, 0)
    g.quadraticCurveTo(0, px * 0.03, -c, 0)
    g.fill()
    g.restore()
  }
  return canvas
}

function paintBackground(width: number, height: number, dpr: number, dark: boolean, focus: Pt): HTMLCanvasElement {
  const canvas = newCanvas(width * dpr, height * dpr)
  const g = canvas.getContext('2d')
  if (!g) return canvas
  g.scale(dpr, dpr)
  if (dark) {
    const bg = g.createRadialGradient(focus[0], focus[1], 0, focus[0], focus[1], Math.max(width, height) * 0.9)
    bg.addColorStop(0, '#263248')
    bg.addColorStop(0.5, '#1A2130')
    bg.addColorStop(1, '#10151E')
    g.fillStyle = bg
  } else {
    g.fillStyle = '#FAF8F4'
  }
  g.fillRect(0, 0, width, height)
  const minor = 32
  g.lineWidth = 1
  const line = (major: boolean) =>
    dark ? (major ? 'rgba(250,248,244,0.045)' : 'rgba(250,248,244,0.02)') : major ? 'rgba(26,33,48,0.075)' : 'rgba(26,33,48,0.035)'
  for (let x = 0.5; x < width; x += minor) {
    g.strokeStyle = line(Math.round((x - 0.5) / minor) % 5 === 0)
    g.beginPath()
    g.moveTo(x, 0)
    g.lineTo(x, height)
    g.stroke()
  }
  for (let y = 0.5; y < height; y += minor) {
    g.strokeStyle = line(Math.round((y - 0.5) / minor) % 5 === 0)
    g.beginPath()
    g.moveTo(0, y)
    g.lineTo(width, y)
    g.stroke()
  }
  const vignette = g.createRadialGradient(width / 2, height * 0.45, Math.min(width, height) * 0.2, width / 2, height / 2, Math.max(width, height) * 0.75)
  vignette.addColorStop(0, dark ? 'rgba(16,21,30,0)' : 'rgba(250,248,244,0)')
  vignette.addColorStop(1, dark ? 'rgba(16,21,30,0.65)' : 'rgba(250,248,244,0.85)')
  g.fillStyle = vignette
  g.fillRect(0, 0, width, height)
  return canvas
}

type Shard = {
  sprite: number
  poly: Pt[]
  c: Pt
  vx: number
  vy: number
  vz: number
  spin: number
  flip: number
  glint: number
  delay: number
  landed: boolean
}

type Layout = { s: number; ox: number; oy: number }

function layoutCenter(width: number, height: number): Layout {
  const s = Math.min((width * 0.62) / VIEW.w, (height * 0.6) / VIEW.h)
  return { s, ox: width / 2 - (VIEW.x + VIEW.w / 2) * s, oy: height * 0.47 - (VIEW.y + VIEW.h / 2) * s }
}

/** Rehber açıkken K'nin yeri: geniş ekranda solda, dar ekranda üstte (CSS ile aynı ölçüler). */
function layoutAside(width: number, height: number): Layout {
  if (width >= 980) {
    const s = Math.min((width * 0.34) / VIEW.w, (height * 0.6) / VIEW.h)
    return { s, ox: width * 0.27 - (VIEW.x + VIEW.w / 2) * s, oy: height * 0.48 - (VIEW.y + VIEW.h / 2) * s }
  }
  const kh = Math.min(190, height * 0.28)
  const s = kh / VIEW.h
  return { s, ox: width / 2 - (VIEW.x + VIEW.w / 2) * s, oy: 64 + kh / 2 - (VIEW.y + VIEW.h / 2) * s }
}

const toScreen = (l: Layout, [x, y]: Pt): Pt => [l.ox + x * l.s, l.oy + y * l.s]

type Spark = { x: number; y: number; vx: number; vy: number; size: number; born: number; life: number; phase: number; g: number }

export default function IntroCanvas({
  onExploded,
  reducedMotion,
  skip,
  centered = false,
}: {
  onExploded: () => void
  reducedMotion: boolean
  /** Kullanıcı "Geç" dedi: animasyon son sahneye atlar. */
  skip: boolean
  /** K yeniden kurulunca ortada kalır (rehber açılmayacaksa). */
  centered?: boolean
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const notifyRef = useRef(onExploded)
  const skipRef = useRef(skip)
  useEffect(() => {
    notifyRef.current = onExploded
  }, [onExploded])
  useEffect(() => {
    skipRef.current = skip
  }, [skip])

  useEffect(() => {
    const canvas = canvasRef.current
    const ctx = canvas?.getContext('2d')
    if (!canvas || !ctx) return

    const shapes: { points: readonly Pt[]; paint: (g: CanvasRenderingContext2D) => void; depth: number }[] = [
      ...ALL_SHAPES.map((shape) => {
        const stone = STONES.indexOf(shape)
        // derinlik: üstteki basamaklar geride, ayak (LEG) önde — eğilince katmanlar kayar
        const depth = shape === COLUMN ? 0.15 : shape === LEG ? -0.25 : 0.1 + stone * 0.14
        return { points: shape.points, paint: (g: CanvasRenderingContext2D) => paintCrystal(g, shape), depth }
      }),
      { points: starPoints(), paint: paintStar, depth: 1.2 },
    ]
    const STAR_INDEX = shapes.length - 1
    const stoneOf = (index: number) => STONES.findIndex((stone) => ALL_SHAPES.indexOf(stone) === index)
    const kCenter: Pt = [VIEW.x + VIEW.w / 2, VIEW.y + VIEW.h / 2]
    const origin: Pt = [STAR.cx, STAR.cy]
    const floorY = VIEW.y + VIEW.h - 6
    const burstCenter: Pt = [(kCenter[0] * 2 + origin[0]) / 3, (kCenter[1] * 2 + origin[1]) / 3]

    // ---- Kırılma: çatlak deseni çarpma noktasından (kapı) yayılır
    const shards: Shard[] = []
    shapes.forEach((shape, index) => {
      const minArea = index === STAR_INDEX ? 2600 : index === 0 || index === ALL_SHAPES.length - 1 ? 2300 : 1700
      for (const poly of fracture([...shape.points], origin, minArea)) {
        const c = centroid(poly)
        // Parçalar K'nin merkezinden her yöne saçılır (kapının olduğu üst sağ biraz daha güçlü);
        // hız, parçalar ekranda kalıp kırılma net görünecek şekilde sınırlıdır.
        const dx0 = c[0] - burstCenter[0]
        const dy0 = c[1] - burstCenter[1]
        const dist = Math.hypot(dx0, dy0) || 1
        const angle = Math.atan2(dy0, dx0) + (Math.random() - 0.5) * 0.9
        const nearDoor = Math.exp(-Math.hypot(c[0] - origin[0], c[1] - origin[1]) / 500)
        const speed = 200 + 480 * Math.min(1, dist / 420) + 320 * nearDoor + Math.random() * 220
        const mass = Math.sqrt(area(poly))
        shards.push({
          sprite: index,
          poly,
          c,
          vx: Math.cos(angle) * speed,
          vy: Math.sin(angle) * speed - 140 * Math.random(),
          vz: (Math.random() - 0.4) * 1.3,
          spin: ((Math.random() - 0.5) * 9 * 60) / Math.max(30, mass),
          flip: (Math.random() - 0.5) * 16,
          glint: Math.random() * Math.PI * 2,
          delay: 0,
          landed: false,
        })
      }
    })
    const farthest = Math.max(...shards.map((s) => Math.hypot(s.c[0] - kCenter[0], s.c[1] - kCenter[1])))
    for (const s of shards) {
      // önce merkeze yakın parçalar yerine oturur: dalga hâlinde kurulum
      s.delay = (Math.hypot(s.c[0] - kCenter[0], s.c[1] - kCenter[1]) / farthest) * RETURN_STAGGER + Math.random() * 0.06
    }
    const crackReach = Math.max(...shards.flatMap((s) => s.poly.map((p) => Math.hypot(p[0] - origin[0], p[1] - origin[1]))))

    let width = 0
    let height = 0
    let dpr = 1
    let L0: Layout = { s: 1, ox: 0, oy: 0 }
    let L1: Layout = { s: 1, ox: 0, oy: 0 }
    let sprites: Sprite[] = []
    let feet: Record<string, HTMLCanvasElement> = {}
    let dustSprite: HTMLCanvasElement | null = null
    let bgLight: HTMLCanvasElement | null = null
    let bgDark: HTMLCanvasElement | null = null

    const resize = () => {
      dpr = Math.min(window.devicePixelRatio || 1, 2)
      width = canvas.clientWidth
      height = canvas.clientHeight
      canvas.width = Math.round(width * dpr)
      canvas.height = Math.round(height * dpr)
      L0 = layoutCenter(width, height)
      L1 = centered ? L0 : layoutAside(width, height)
      const k = Math.max(L0.s, L1.s) * dpr
      sprites = shapes.map((shape, i) => makeSprite(shape.points, i === STAR_INDEX ? k * STAR_BIG : k * 1.15, shape.paint))
      feet = { right: makeFootSprite(1, L0.s * dpr), left: makeFootSprite(-1, L0.s * dpr) }
      dustSprite = makeStarDust(Math.round(32 * dpr))
      const focus = toScreen(L1, kCenter)
      bgLight = paintBackground(width, height, dpr, false, focus)
      bgDark = paintBackground(width, height, dpr, true, focus)
    }
    resize()
    window.addEventListener('resize', resize)

    const springs = STONES.map(() => ({ disp: 0, vel: 0 }))
    const wobble = { disp: 0, vel: 0 } // tüm K'nin dokunuşla titreşimi
    const hit = STONES.map(() => false)
    const ripples: { x: number; y: number; t0: number }[] = []
    const anchors = STONES.map(stepAnchor)
    const GROUND = 0.5
    const angles = anchors.map((a, i) => {
      const next = anchors[Math.min(i + 1, anchors.length - 1)]
      const prev = anchors[Math.max(i - 1, 0)]
      const [dx, dy] = i < anchors.length - 1 ? [next[0] - a[0], next[1] - a[1]] : [a[0] - prev[0], a[1] - prev[1]]
      return Math.atan2(dy / GROUND, dx)
    })
    const sparks: Spark[] = []
    let burst = false
    let simTime = 0

    // ---- Fare: K fareye doğru eğilir, taşa tıklanınca taş esner
    const pointer = { x: 0, y: 0, active: false }
    const tilt = { x: 0, y: 0 }
    const onMove = (event: PointerEvent) => {
      pointer.x = event.clientX
      pointer.y = event.clientY
      pointer.active = true
    }
    const onLeave = () => {
      pointer.active = false
    }

    const spawnSparks = (t: number, count: number, at: Pt | null, power: number, ambient = 0) => {
      for (let i = 0; i < count; i++) {
        const a = Math.random() * Math.PI * 2
        const speed = at ? (60 + Math.pow(Math.random(), 0.7) * 900) * power : 4 + Math.random() * 10
        const isAmbient = !at || Math.random() < ambient
        sparks.push({
          x: at ? at[0] : Math.random() * width,
          y: at ? at[1] : Math.random() * height,
          vx: Math.cos(a) * speed,
          vy: Math.sin(a) * speed,
          size: isAmbient ? 3 + Math.random() * 6 : 2.5 + Math.random() * 7,
          born: at ? t : t - 3,
          life: isAmbient ? Infinity : 0.5 + Math.random() * 1.1,
          phase: Math.random() * Math.PI * 2,
          g: isAmbient ? -2 : 420,
        })
      }
    }

    const finalLayout = (since: number): Layout => {
      const pulse = 1 + 0.03 * Math.exp(-Math.max(0, since) * 4) * Math.cos(since * 16) + 0.012 * wobble.disp
      const focus = toScreen(L1, kCenter)
      return { s: L1.s * pulse, ox: focus[0] - kCenter[0] * L1.s * pulse, oy: focus[1] - kCenter[1] * L1.s * pulse }
    }

    const onDown = (event: PointerEvent) => {
      if (simTime < LAND) return
      const target = event.target as Element | null
      if (target?.closest?.('.wiz-card, button, a, input, label')) return
      const L = finalLayout(simTime - LAND)
      const p: Pt = [(event.clientX - L.ox) / L.s, (event.clientY - L.oy) / L.s]
      const stone = STONES.findIndex((s) => inside(s.points, p))
      if (stone >= 0) {
        springs[stone].vel += IMPULSE * 0.85
        ripples.push({ x: anchors[stone][0], y: anchors[stone][1] + 8, t0: simTime })
        spawnSparks(simTime, 10, [event.clientX, event.clientY], 0.35)
      } else if (shapes.some((s) => inside(s.points, p))) {
        wobble.vel += 9
        spawnSparks(simTime, 8, [event.clientX, event.clientY], 0.3)
      }
    }
    window.addEventListener('pointermove', onMove)
    window.addEventListener('pointerdown', onDown)
    document.addEventListener('pointerleave', onLeave)

    // ---- Çizim yardımcıları
    const setLayout = (l: Layout, shx: number, shy: number) =>
      ctx.setTransform(dpr * l.s, 0, 0, dpr * l.s, dpr * (l.ox + shx), dpr * (l.oy + shy))
    const drawSprite = (sp: Sprite) => ctx.drawImage(sp.canvas, sp.x, sp.y, sp.w, sp.h)

    /** Kristal yüzeyinde ışık parıltısı (konumu K'nin dönüşüne bağlı). */
    const glint = (position: number, strength: number) => {
      if (strength <= 0.01) return
      const x = VIEW.x - 200 + (VIEW.w + 400) * position
      ctx.save()
      ctx.beginPath()
      for (const shape of shapes) {
        shape.points.forEach(([px, py], i) => (i ? ctx.lineTo(px, py) : ctx.moveTo(px, py)))
        ctx.closePath()
      }
      ctx.clip()
      ctx.globalCompositeOperation = 'lighter'
      const band = ctx.createLinearGradient(x - 150, VIEW.y, x + 150, VIEW.y + 240)
      band.addColorStop(0, 'rgba(255,255,255,0)')
      band.addColorStop(0.5, `rgba(255,255,255,${(0.5 * strength).toFixed(3)})`)
      band.addColorStop(1, 'rgba(255,255,255,0)')
      ctx.fillStyle = band
      ctx.fillRect(VIEW.x - 100, VIEW.y - 100, VIEW.w + 200, VIEW.h + 200)
      ctx.restore()
    }

    /** Yıldızın içinden açılan tek kanatlı kapı silüeti; arkasından ışık sızar. */
    const drawDoor = (appear: number, open: number, light: number) => {
      if (appear <= 0.01) return
      const w = DOOR.w * appear
      const h = DOOR.h * appear
      const left = STAR.cx - w / 2
      const top = STAR.cy - h / 2
      const r = Math.min(w / 2, 14 * appear)
      const doorway = () => {
        ctx.beginPath()
        ctx.moveTo(left, top + h)
        ctx.lineTo(left, top + r)
        ctx.quadraticCurveTo(left, top, left + r, top)
        ctx.lineTo(left + w - r, top)
        ctx.quadraticCurveTo(left + w, top, left + w, top + r)
        ctx.lineTo(left + w, top + h)
        ctx.closePath()
      }
      ctx.save()
      // kapı aralığından sızan ışık
      const glow = ctx.createRadialGradient(STAR.cx, STAR.cy, 0, STAR.cx, STAR.cy, 60 + 260 * light)
      glow.addColorStop(0, `rgba(255,255,255,${(0.9 * light).toFixed(3)})`)
      glow.addColorStop(0.4, `rgba(220,246,246,${(0.45 * light).toFixed(3)})`)
      glow.addColorStop(1, 'rgba(220,246,246,0)')
      ctx.fillStyle = glow
      ctx.fillRect(STAR.cx - 340, STAR.cy - 340, 680, 680)
      doorway()
      ctx.fillStyle = `rgba(255,255,255,${(0.55 + 0.45 * light).toFixed(3)})`
      ctx.fill()
      // kasa silüeti
      ctx.lineWidth = 7 * appear
      ctx.strokeStyle = 'rgba(26,33,48,0.92)'
      ctx.stroke()
      // kanat: soldan menteşeli, açıldıkça izleyiciye yaklaşır; ışığa karşı koyu silüet
      const theta = open * 1.45
      const free = left + w * Math.cos(theta)
      const grow = 1 + 0.24 * Math.sin(theta)
      const midY = top + h / 2
      const leaf: Pt[] = [
        [left, top],
        [free, midY - (h / 2) * grow],
        [free, midY + (h / 2) * grow],
        [left, top + h],
      ]
      tracePolygon(ctx, leaf)
      ctx.fillStyle = 'rgba(26,33,48,0.95)'
      ctx.fill()
      ctx.beginPath()
      ctx.moveTo(free, midY - (h / 2) * grow)
      ctx.lineTo(free, midY + (h / 2) * grow)
      ctx.lineWidth = 2.2
      ctx.strokeStyle = `rgba(255,255,255,${(0.35 + 0.6 * light).toFixed(3)})`
      ctx.stroke()
      ctx.restore()
    }

    const drawFoot = (sprite: HTMLCanvasElement | undefined, x: number, y: number, angle: number, alpha: number, scale: number) => {
      if (!sprite || alpha <= 0.01) return
      ctx.save()
      ctx.translate(x, y)
      ctx.scale(1, GROUND) // önce zemine yatırılır, sonra yürüyüş yönüne döndürülür
      ctx.rotate(angle)
      ctx.scale(scale * 0.8, scale * 0.8)
      ctx.globalAlpha = alpha
      ctx.drawImage(sprite, -FOOT_W / 2, -FOOT_H / 2, FOOT_W, FOOT_H)
      ctx.restore()
    }

    const drawRipples = (t: number) => {
      for (const ripple of ripples) {
        const p = (t - ripple.t0) / 0.95
        if (p < 0 || p > 1) continue
        const r = 30 + 170 * easeOut(p)
        ctx.beginPath()
        ctx.ellipse(ripple.x, ripple.y, r, r * 0.34, -0.18, 0, Math.PI * 2)
        ctx.lineWidth = 4 * (1 - p) + 0.8
        ctx.strokeStyle = `rgba(98,181,184,${(0.5 * (1 - p)).toFixed(3)})`
        ctx.stroke()
      }
    }

    /** Çatlak çizgileri: çarpma noktasından `front` uzaklığına kadar ilerlemiş kısımlar. */
    const drawCracks = (front: number, alpha: number) => {
      if (alpha <= 0.01) return
      ctx.save()
      ctx.lineCap = 'round'
      for (const shard of shards) {
        const poly = shard.poly
        for (let i = 0; i < poly.length; i++) {
          const a = poly[i]
          const b = poly[(i + 1) % poly.length]
          const da = Math.hypot(a[0] - origin[0], a[1] - origin[1])
          const db = Math.hypot(b[0] - origin[0], b[1] - origin[1])
          const [near, far, dn, df] = da <= db ? [a, b, da, db] : [b, a, db, da]
          if (front <= dn) continue
          const s = df - dn < 1 ? 1 : clamp01((front - dn) / (df - dn))
          ctx.beginPath()
          ctx.moveTo(near[0], near[1])
          ctx.lineTo(near[0] + (far[0] - near[0]) * s, near[1] + (far[1] - near[1]) * s)
          ctx.lineWidth = 4
          ctx.strokeStyle = `rgba(26,33,48,${(0.2 * alpha).toFixed(3)})`
          ctx.stroke()
          ctx.lineWidth = 1.8
          ctx.strokeStyle = `rgba(255,255,255,${(0.95 * alpha).toFixed(3)})`
          ctx.stroke()
        }
      }
      ctx.restore()
    }

    /** Ortamın gece moduna geçişi (0: Pearl Sand, 1: Slate gece). */
    // Gece hızla gelir: beyaz cam parçaları koyu zeminde kırılma anından itibaren seçilir.
    const environment = (t: number) => (t < EXPLODE ? 0 : easeOut((t - EXPLODE) / 0.45))

    const drawWholeK = (t: number, idle: number, tiltX: number, tiltY: number, sway: number) => {
      // idle: 0 → durağan, 1 → K kendi hareketiyle yaşar
      const rotY = sway + tiltX * 0.22
      const rotX = tiltY * 0.14
      ctx.translate(kCenter[0], kCenter[1])
      ctx.transform(Math.cos(rotY), Math.sin(rotY) * 0.1, -Math.sin(rotX) * 0.08, Math.cos(rotX), 0, 0)
      ctx.translate(-kCenter[0], -kCenter[1])
      shapes.forEach((shape, index) => {
        const stone = stoneOf(index)
        ctx.save()
        // katmanlı derinlik: eğilince öndeki/arkadaki parçalar farklı kayar
        ctx.translate(-rotY * 90 * shape.depth, rotX * 60 * shape.depth)
        if (stone >= 0) {
          const bob = Math.sin(t * 1.5 - stone * 0.55) * 6 * idle
          const { disp } = springs[stone]
          ctx.translate(-0.34 * disp, disp + bob)
          const [cx, cy] = centroid(STONES[stone].points)
          const squash = 1 - Math.max(-0.04, Math.min(0.06, disp / 900))
          ctx.translate(cx, cy)
          ctx.scale(1 + (1 - squash) * 0.5, squash)
          ctx.translate(-cx, -cy)
        } else if (index === STAR_INDEX) {
          const scale = 1.18 + 0.05 * Math.sin(t * 2.1) * idle
          ctx.translate(STAR.cx, STAR.cy)
          ctx.rotate(Math.sin(t * 0.6) * 0.16 * idle)
          ctx.scale(scale, scale)
          ctx.translate(-STAR.cx, -STAR.cy)
        } else {
          ctx.translate(0, Math.sin(t * 0.9 + index) * 3 * idle)
        }
        drawSprite(sprites[index])
        ctx.restore()
      })
      glint(0.5 + rotY * 2.2, 0.55 * idle)
    }

    const render = (t: number) => {
      const E = environment(t)
      // sarsıntı: çatlarken titreşim, patlamada sönümlenen güçlü sarsıntı
      let shx = 0
      let shy = 0
      if (t > CRACK && t < EXPLODE) {
        const a = 1.5 * easeIn((t - CRACK) / CRACK_SPREAD)
        shx = Math.sin(t * 90) * a
        shy = Math.cos(t * 77) * a
      } else if (t >= EXPLODE && t < EXPLODE + 0.9) {
        const te = t - EXPLODE
        const a = 14 * Math.exp(-te * 7)
        shx = Math.sin(te * 62) * a
        shy = Math.cos(te * 51) * a * 0.8
      }

      // ---- zemin
      ctx.setTransform(1, 0, 0, 1, 0, 0)
      ctx.globalAlpha = 1
      ctx.globalCompositeOperation = 'source-over'
      if (bgLight) ctx.drawImage(bgLight, 0, 0)
      if (bgDark && E > 0) {
        ctx.globalAlpha = E
        ctx.drawImage(bgDark, 0, 0)
        ctx.globalAlpha = 1
      }

      if (t < EXPLODE) {
        // ---- K merkezde: kurulum, ayak izleri, yay fiziği, yıldız ve kapı
        setLayout(L0, shx, shy)
        const shadow = ctx.createRadialGradient(kCenter[0] + 40, floorY + 16, 10, kCenter[0] + 40, floorY + 16, 520)
        shadow.addColorStop(0, `rgba(26,33,48,${(0.14 * easeOut(t / 1.2)).toFixed(3)})`)
        shadow.addColorStop(1, 'rgba(26,33,48,0)')
        ctx.fillStyle = shadow
        ctx.fillRect(kCenter[0] - 560, floorY - 110, 1200, 260)

        const appear = (delay: number) => easeOut((t - delay) / 0.6)
        shapes.forEach((_, index) => {
          if (index === STAR_INDEX) return
          const stone = stoneOf(index)
          const delay = index === 0 ? 0 : stone >= 0 ? 0.15 + stone * 0.09 : 0.55
          const a = appear(delay)
          if (a <= 0) return
          ctx.save()
          ctx.globalAlpha = a
          ctx.translate(0, 46 * (1 - a))
          if (stone >= 0) {
            const { disp } = springs[stone]
            const [cx, cy] = centroid(STONES[stone].points)
            ctx.translate(-0.34 * disp, disp)
            const squash = 1 - Math.max(-0.04, Math.min(0.06, disp / 900))
            ctx.translate(cx, cy)
            ctx.scale(1 + (1 - squash) * 0.5, squash)
            ctx.translate(-cx, -cy)
          }
          drawSprite(sprites[index])
          ctx.restore()
        })
        glint(clamp01((t - 1.1) / 1.2), t < 2.4 ? 1 : 0)
        drawRipples(t)

        // ayak izleri: küçük gölgeler, bir sağ bir sol; ayak inerken gölge keskinleşir
        STONES.forEach((_, i) => {
          const since = t - STEP_TIMES[i]
          if (since < -0.28) return
          const side = i % 2 === 0 ? 1 : -1
          const [ax, ay] = anchors[i]
          const perp = angles[i] + Math.PI / 2
          const x = ax + Math.cos(perp) * side * 16 - 0.34 * springs[i].disp
          const y = ay + Math.sin(perp) * side * 16 * GROUND + springs[i].disp
          let alpha: number
          let scale = 1
          if (since < 0) {
            const k = (since + 0.28) / 0.28
            alpha = 0.25 + 0.75 * easeIn(k)
            scale = 1.5 - 0.5 * easeIn(k)
          } else {
            alpha = since < 0.9 ? 1 : 0.4 + 0.6 * Math.exp(-(since - 0.9) * 1.6)
          }
          if (t > CRACK) alpha *= 1 - clamp01((t - CRACK) / CRACK_SPREAD)
          drawFoot(feet[side === 1 ? 'right' : 'left'], x, y, angles[i], alpha, scale)
        })

        // yıldız büyür, döner; içinden kapı silüeti açılır
        const starIn = appear(0.95)
        if (starIn > 0) {
          const grow = easeInOut((t - STAR_GROW) / 0.9)
          const scale = lerp(1.1, STAR_BIG, grow) * (1 + 0.04 * Math.sin(t * 5) * grow)
          if (grow > 0) {
            const halo = ctx.createRadialGradient(STAR.cx, STAR.cy, 0, STAR.cx, STAR.cy, 150 * scale)
            halo.addColorStop(0, `rgba(255,255,255,${(0.75 * grow).toFixed(3)})`)
            halo.addColorStop(0.5, `rgba(98,181,184,${(0.18 * grow).toFixed(3)})`)
            halo.addColorStop(1, 'rgba(98,181,184,0)')
            ctx.fillStyle = halo
            ctx.fillRect(STAR.cx - 160 * scale, STAR.cy - 160 * scale, 320 * scale, 320 * scale)
          }
          ctx.save()
          ctx.globalAlpha = starIn
          ctx.translate(STAR.cx, STAR.cy)
          ctx.rotate(grow * 0.12 * Math.sin(t * 1.3))
          ctx.scale(scale, scale)
          ctx.translate(-STAR.cx, -STAR.cy)
          drawSprite(sprites[STAR_INDEX])
          ctx.restore()
        }
        drawDoor(
          easeOutBack((t - DOOR_IN) / 0.4),
          easeInOut((t - DOOR_OPEN) / (DOOR_OPEN_END - DOOR_OPEN)),
          easeOut((t - DOOR_OPEN - 0.1) / 0.6),
        )
        // çatlaklar kapıdan başlayıp camın içinde yayılır
        if (t > CRACK) drawCracks(easeIn((t - CRACK) / CRACK_SPREAD) * crackReach, 1)
      } else if (t < LAND) {
        // ---- parçalar: derinlikte takla atar, ışıkta parlar, düşer; dalga hâlinde yerine oturur
        const te = t - EXPLODE
        const decay = (1 - Math.exp(-SHARD_DRAG * te)) / SHARD_DRAG
        const fall = (SHARD_GRAVITY / SHARD_DRAG) * (te - decay)
        const order = shards.map((shard) => ({ shard, z: 1 + shard.vz * decay })).sort((a, b) => a.z - b.z)
        for (const { shard, z } of order) {
          const sprite = sprites[shard.sprite]
          if (!sprite) continue
          const b = easeInOut((t - RETURN_START - shard.delay) / RETURN_DUR)
          const lx = shard.c[0] + shard.vx * decay
          const ly = shard.c[1] + shard.vy * decay + fall
          const p0 = toScreen(L0, [lx, ly])
          const p1 = toScreen(L1, shard.c)
          const depth = lerp(Math.max(0.45, Math.min(1.9, z)), 1, b)
          const scale = lerp(L0.s, L1.s, b) * depth
          const turn = shard.spin * decay * (1 - b)
          const flipAngle = shard.flip * decay * (1 - b)
          const facing = Math.cos(flipAngle)
          const sx = Math.abs(facing) < 0.08 ? 0.08 * Math.sign(facing || 1) : facing
          ctx.setTransform(dpr, 0, 0, dpr, dpr * shx, dpr * shy)
          ctx.translate(lerp(p0[0], p1[0], b), lerp(p0[1], p1[1], b))
          ctx.rotate(turn)
          ctx.scale(scale * sx, scale)
          ctx.translate(-shard.c[0], -shard.c[1])
          ctx.save()
          tracePolygon(ctx, shard.poly)
          ctx.clip()
          drawSprite(sprite)
          // arka yüz daha koyu; ışığı yakalayınca parlar
          if (facing < 0) {
            ctx.fillStyle = `rgba(26,33,48,${(0.25 * -facing).toFixed(3)})`
            ctx.fill()
          }
          const sheen = Math.pow(Math.max(0, Math.cos(flipAngle + shard.glint + turn)), 10)
          const heat = Math.exp(-te * 9)
          const shine = Math.min(0.9, 0.75 * sheen * (1 - b) + 0.7 * heat)
          if (shine > 0.02) {
            ctx.fillStyle = `rgba(255,255,255,${shine.toFixed(3)})`
            ctx.fill()
          }
          ctx.restore()
          tracePolygon(ctx, shard.poly)
          ctx.lineWidth = 1.1 / Math.max(0.05, Math.abs(scale))
          ctx.strokeStyle = `rgba(255,255,255,${(0.25 + 0.55 * (1 - b)).toFixed(3)})`
          ctx.stroke()
          if (b >= 1 && !shard.landed) {
            shard.landed = true
            if (Math.random() < 0.35) spawnSparks(t, 1, p1, 0.12)
          }
        }
        // ilk anlarda kısa parlama ve şok dalgası
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
        const [ox, oy] = toScreen(L0, origin)
        // kısa ve yerel parlama: parçaları örtmez
        if (te < 0.16) {
          const flash = 1 - te / 0.16
          const g = ctx.createRadialGradient(ox, oy, 0, ox, oy, Math.max(width, height) * 0.35)
          g.addColorStop(0, `rgba(255,255,255,${(0.45 * flash).toFixed(3)})`)
          g.addColorStop(0.25, `rgba(234,248,248,${(0.12 * flash).toFixed(3)})`)
          g.addColorStop(1, 'rgba(234,248,248,0)')
          ctx.fillStyle = g
          ctx.fillRect(0, 0, width, height)
        }
        if (te < 0.7) {
          const r = easeOut(te / 0.7) * Math.max(width, height) * 0.55
          ctx.beginPath()
          ctx.arc(ox, oy, r, 0, Math.PI * 2)
          ctx.lineWidth = 2 * (1 - te / 0.7) + 0.5
          ctx.strokeStyle = `rgba(255,255,255,${(0.35 * (1 - te / 0.7)).toFixed(3)})`
          ctx.stroke()
        }
      } else {
        // ---- yeniden kurulmuş K: kendi hareketiyle yaşar
        const since = t - LAND
        const L = finalLayout(since)
        const idle = easeInOut(since / 1.2)
        const sway = Math.sin(t * 0.45) * 0.1 * idle
        setLayout(L, 0, 0)
        // temas gölgesi
        const shadow = ctx.createRadialGradient(kCenter[0] + 30, floorY + 26, 10, kCenter[0] + 30, floorY + 26, 520)
        shadow.addColorStop(0, 'rgba(0,0,0,0.32)')
        shadow.addColorStop(1, 'rgba(0,0,0,0)')
        ctx.fillStyle = shadow
        ctx.fillRect(kCenter[0] - 560, floorY - 80, 1200, 240)
        // parlak zemindeki yansıma
        ctx.save()
        ctx.beginPath()
        ctx.rect(VIEW.x - 200, floorY, VIEW.w + 400, VIEW.h * 0.4)
        ctx.clip()
        ctx.translate(0, floorY * 2)
        ctx.scale(1, -1)
        ctx.globalAlpha = 0.1 * idle
        drawWholeK(t, idle, tilt.x, tilt.y, sway)
        ctx.restore()
        ctx.save()
        drawWholeK(t, idle, tilt.x, tilt.y, sway)
        ctx.restore()
        drawRipples(t)
        // birleşme izleri (çatlaklar) kısa sürede kaybolur
        if (since < 0.8) drawCracks(Infinity, 1 - since / 0.8)
      }

      // ---- beyaz bulanık yıldız tozu ve cam kıvılcımları
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      if (dustSprite && sparks.length) {
        ctx.globalCompositeOperation = E > 0.4 ? 'lighter' : 'source-over'
        for (const p of sparks) {
          const age = t - p.born
          const alpha =
            p.life === Infinity
              ? (0.3 + 0.7 * (0.5 + 0.5 * Math.sin(t * 2.3 + p.phase))) * Math.min(1, age * 2) * E
              : 1 - age / p.life
          if (alpha <= 0) continue
          ctx.globalAlpha = Math.min(1, alpha)
          const size = p.size * (p.life === Infinity ? 0.7 + 0.3 * Math.sin(t * 3 + p.phase) : 1)
          ctx.drawImage(dustSprite, p.x - size / 2, p.y - size / 2, size, size)
        }
        ctx.globalAlpha = 1
        ctx.globalCompositeOperation = 'source-over'
      }
    }

    let notified = false
    const step = (dt: number) => {
      if (skipRef.current && simTime < FINAL) {
        // "Geç": doğrudan son sahne (ortam değişmiş, K yerinde)
        simTime = FINAL
        STONES.forEach((_, i) => (hit[i] = true))
        burst = true
        shards.forEach((s) => (s.landed = true))
        if (sparks.length === 0) spawnSparks(simTime, 45, null, 0)
        notified = true
      }
      simTime += dt
      const t = simTime
      STEP_TIMES.forEach((t0, i) => {
        if (!hit[i] && t >= t0) {
          hit[i] = true
          springs[i].vel += IMPULSE
          ripples.push({ x: anchors[i][0], y: anchors[i][1] + 8, t0 })
        }
      })
      const sub = Math.max(1, Math.ceil(dt / (1 / 240)))
      const h = dt / sub
      for (let k = 0; k < sub; k++) {
        for (const spring of [...springs, wobble]) {
          spring.vel += (-STIFFNESS * spring.disp - DAMPING * spring.vel) * h
          spring.disp += spring.vel * h
        }
      }
      // fareye doğru yumuşak eğilme
      const focus = toScreen(L1, kCenter)
      const tx = pointer.active && t > LAND ? Math.max(-1, Math.min(1, (pointer.x - focus[0]) / (width * 0.5))) : 0
      const ty = pointer.active && t > LAND ? Math.max(-1, Math.min(1, (pointer.y - focus[1]) / (height * 0.5))) : 0
      const ease = 1 - Math.exp(-dt * 4)
      tilt.x += (tx - tilt.x) * ease
      tilt.y += (ty - tilt.y) * ease

      if (!burst && t >= EXPLODE) {
        burst = true
        spawnSparks(t, Math.round(Math.min(260, Math.max(140, (width * height) / 5000))), toScreen(L0, origin), 1, 0.28)
      }
      if (!notified && t >= NOTIFY) {
        notified = true
        notifyRef.current()
      }
      const drag = Math.exp(-2.2 * dt)
      for (let i = sparks.length - 1; i >= 0; i--) {
        const p = sparks[i]
        if (p.life !== Infinity && t - p.born > p.life) {
          sparks.splice(i, 1)
          continue
        }
        p.vx *= drag
        p.vy = p.vy * drag + p.g * dt
        if (p.life === Infinity) p.vx += Math.sin(t * 0.7 + p.phase) * 3 * dt
        p.x += p.vx * dt
        p.y += p.vy * dt
        if (p.life === Infinity) {
          if (p.x < -20) p.x = width + 20
          if (p.x > width + 20) p.x = -20
          if (p.y < -20) p.y = height + 20
          if (p.y > height + 20) p.y = -20
        }
      }
    }

    const cleanup = () => {
      window.removeEventListener('resize', resize)
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerdown', onDown)
      document.removeEventListener('pointerleave', onLeave)
    }

    if (reducedMotion) {
      // Hareket azaltma tercihi: animasyon yerine son sahne tek kare olarak çizilir.
      simTime = FINAL + 2
      burst = true
      spawnSparks(simTime, 30, null, 0)
      const paint = () => render(FINAL + 2)
      paint()
      const timer = window.setTimeout(() => notifyRef.current(), 300)
      window.addEventListener('resize', paint)
      return () => {
        window.clearTimeout(timer)
        window.removeEventListener('resize', paint)
        cleanup()
      }
    }

    let frame = 0
    let last = performance.now()
    const loop = (now: number) => {
      // Gerçek zamana bağlı: yavaş karelerde zaman çizelgesi kaymaz (sekme gizlenince en çok 0,1 sn ilerler).
      const dt = Math.min(0.1, Math.max(0, (now - last) / 1000))
      last = now
      step(dt)
      render(simTime)
      frame = requestAnimationFrame(loop)
    }
    frame = requestAnimationFrame(loop)
    return () => {
      cancelAnimationFrame(frame)
      cleanup()
    }
  }, [reducedMotion, centered])

  return <canvas ref={canvasRef} className="intro-canvas" aria-hidden="true" />
}
