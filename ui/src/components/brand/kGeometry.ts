/**
 * Kristal "K" logosunun geometrisi (Kariyerizin logosundan alınmıştır).
 * Koordinatlar logonun 1920×1920 tuvalindeki noktalardır; hem SVG marka işareti
 * hem de açılış animasyonu (canvas) aynı veriyi kullanır.
 */
export type Pt = readonly [number, number]

export type CrystalShape = {
  id: string
  kind: 'column' | 'leg' | 'stone'
  points: Pt[]
  /** Dolgu geçişi: [başlangıç, bitiş] renkleri (sol üst → sağ alt). */
  fill: readonly [string, string]
  /** Kenar çizgisi rengi. */
  edge: string
}

export const PALETTE = {
  pearl: '#FAF8F4',
  slate: '#1A2130',
  aqua: '#62B5B8',
  lavender: '#8591C8',
  peach: '#E59379',
  ice: '#EAF8F8',
} as const

export const VIEW = { x: 420, y: 150, w: 1100, h: 1120 } as const

export const COLUMN: CrystalShape = {
  id: 'column',
  kind: 'column',
  points: [
    [583, 285],
    [735, 285],
    [838, 395],
    [838, 640],
    [598, 800],
    [583, 790],
  ],
  fill: ['#BFE8E8', '#AEB6E6'],
  edge: '#62A9B4',
}

export const LEG: CrystalShape = {
  id: 'leg',
  kind: 'leg',
  points: [
    [988, 962],
    [1160, 820],
    [1490, 1222],
    [1475, 1250],
    [1213, 1250],
  ],
  fill: ['#C5CBEE', '#F2B49C'],
  edge: '#C98B7C',
}

/** Alttan üste yükselen yedi basamak (iz bırakılan kristal taşlar). */
export const STONES: CrystalShape[] = [
  {
    id: 'stone-1',
    kind: 'stone',
    points: [
      [440, 1215],
      [483, 1105],
      [510, 1095],
      [790, 1115],
      [810, 1137],
      [808, 1235],
      [780, 1250],
      [462, 1250],
    ],
    fill: ['#B9E6E4', '#F2BCA6'],
    edge: '#6FB3B3',
  },
  {
    id: 'stone-2',
    kind: 'stone',
    points: [
      [520, 1018],
      [578, 930],
      [605, 920],
      [855, 967],
      [866, 997],
      [822, 1078],
      [530, 1050],
    ],
    fill: ['#BEE7E6', '#EDB9A8'],
    edge: '#6FB0B4',
  },
  {
    id: 'stone-3',
    kind: 'stone',
    points: [
      [652, 855],
      [668, 815],
      [750, 785],
      [962, 846],
      [967, 880],
      [895, 938],
      [665, 885],
    ],
    fill: ['#C2E6EC', '#C6BCE8'],
    edge: '#7C97C4',
  },
  {
    id: 'stone-4',
    kind: 'stone',
    points: [
      [817, 735],
      [910, 685],
      [1105, 745],
      [1106, 775],
      [1025, 828],
      [822, 765],
    ],
    fill: ['#CCD2F1', '#B9C0EA'],
    edge: '#7D86C2',
  },
  {
    id: 'stone-5',
    kind: 'stone',
    points: [
      [982, 640],
      [1062, 602],
      [1245, 650],
      [1247, 680],
      [1177, 732],
      [985, 662],
    ],
    fill: ['#CCD2F1', '#C4D3F0'],
    edge: '#7D86C2',
  },
  {
    id: 'stone-6',
    kind: 'stone',
    points: [
      [1118, 557],
      [1183, 516],
      [1356, 545],
      [1357, 575],
      [1303, 625],
      [1123, 582],
    ],
    fill: ['#C9D4F1', '#B4E2E2'],
    edge: '#6FAFB4',
  },
  {
    id: 'stone-7',
    kind: 'stone',
    points: [
      [1215, 470],
      [1263, 428],
      [1417, 437],
      [1420, 467],
      [1393, 512],
      [1218, 490],
    ],
    fill: ['#C2E9E8', '#A9DEDE'],
    edge: '#62B5B8',
  },
]

/** Zirvedeki dört köşeli kristal yıldız. */
export const STAR = { cx: 1365, cy: 284, outer: 114, inner: 26 } as const

export function starPoints(cx: number = STAR.cx, cy: number = STAR.cy, outer: number = STAR.outer, inner: number = STAR.inner): Pt[] {
  const pts: Pt[] = []
  for (let i = 0; i < 8; i++) {
    const angle = -Math.PI / 2 + (i * Math.PI) / 4
    const r = i % 2 === 0 ? (i % 4 === 0 ? outer : outer * 0.97) : inner
    pts.push([cx + Math.cos(angle) * r, cy + Math.sin(angle) * r])
  }
  return pts
}

export function centroid(points: readonly Pt[]): Pt {
  let x = 0
  let y = 0
  for (const [px, py] of points) {
    x += px
    y += py
  }
  return [x / points.length, y / points.length]
}

/** Kristal yüzey etkisi için içe çekilmiş (hafif yukarı kaydırılmış) iç çokgen. */
export function innerFacet(points: readonly Pt[], scale = 0.62): Pt[] {
  const [cx, cy] = centroid(points)
  return points.map(([x, y]) => [cx + (x - cx) * scale - 6, cy + (y - cy) * scale - 8] as const)
}

/** Basamağın üst yüzündeki ayak izi noktası (taşın üst kenarına yakın). */
export function stepAnchor(stone: CrystalShape): Pt {
  const [cx, cy] = centroid(stone.points)
  return [cx - 4, cy - 10]
}

export const ALL_SHAPES: CrystalShape[] = [COLUMN, ...STONES, LEG]

/** Işık yönü (sol üstten). Yüzey normali bu yöne baktıkça yüzey parlar. */
export const LIGHT: Pt = (() => {
  const x = -0.55
  const y = -0.85
  const l = Math.hypot(x, y)
  return [x / l, y / l] as const
})()

export type Facet = { points: Pt[]; shade: number }

/**
 * Gerçekçi kristal görünümü için yüzeyler: dış kenar ile iç "tabla" arasındaki
 * her şerit bir faset olur; parlaklığı (shade: -1..1) ışığa bakışına göre hesaplanır.
 */
export function facets(points: readonly Pt[], scale = 0.62): { ring: Facet[]; table: Pt[] } {
  const table = innerFacet(points, scale)
  const [cx, cy] = centroid(points)
  const ring = points.map((p, i) => {
    const j = (i + 1) % points.length
    const q = points[j]
    const mx = (p[0] + q[0]) / 2
    const my = (p[1] + q[1]) / 2
    let nx = q[1] - p[1]
    let ny = -(q[0] - p[0])
    const l = Math.hypot(nx, ny) || 1
    nx /= l
    ny /= l
    if (nx * (mx - cx) + ny * (my - cy) < 0) {
      nx = -nx
      ny = -ny
    }
    return { points: [p, q, table[j], table[i]], shade: nx * LIGHT[0] + ny * LIGHT[1] }
  })
  return { ring, table }
}

/** Fasetin üstüne bindirilecek renk(ler): ışığa bakan yüz beyazlaşır, gölgedeki lavanta/slate alır. */
export function facetTint(shade: number): string[] {
  if (shade >= 0) return [`rgba(255,255,255,${(0.06 + 0.46 * shade).toFixed(3)})`]
  const d = -shade
  return [`rgba(133,145,200,${(0.1 + 0.2 * d).toFixed(3)})`, `rgba(26,33,48,${(0.03 + 0.08 * d).toFixed(3)})`]
}

/** Yıldızın merkezden kollarına üçgen fasetleri. */
export function starFacets(points: readonly Pt[], cx: number = STAR.cx, cy: number = STAR.cy): Facet[] {
  return points.map((p, i) => {
    const q = points[(i + 1) % points.length]
    const mx = (p[0] + q[0]) / 2 - cx
    const my = (p[1] + q[1]) / 2 - cy
    const l = Math.hypot(mx, my) || 1
    return { points: [[cx, cy] as const, p, q], shade: (mx / l) * LIGHT[0] + (my / l) * LIGHT[1] }
  })
}

export const SHAPE_BOUNDS = (points: readonly Pt[]) => {
  const xs = points.map((p) => p[0])
  const ys = points.map((p) => p[1])
  return { minX: Math.min(...xs), minY: Math.min(...ys), maxX: Math.max(...xs), maxY: Math.max(...ys) }
}

/** "#RRGGBB" rengini saydamlıkla birlikte rgba(...) yapar (cam gövde için). */
export function rgba(hex: string, alpha: number): string {
  const v = hex.replace('#', '')
  const n = parseInt(v.length === 3 ? v.replace(/./g, (c) => c + c) : v, 16)
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${alpha.toFixed(3)})`
}

/** Saydam cam ayarları: gövde ne kadar görünsün, fasetler ne kadar koyulaşsın. */
export const GLASS = { body: 0.34, bodyDeep: 0.5, facet: 0.7, rim: 0.92 } as const

/** Fasetin cam üzerindeki tonu: opak kristale göre daha hafif. */
export function glassTint(shade: number): string[] {
  return facetTint(shade).map((c) =>
    c.replace(/rgba\((\d+),(\d+),(\d+),([\d.]+)\)/, (_, r, g, b, a) => `rgba(${r},${g},${b},${(Number(a) * GLASS.facet).toFixed(3)})`),
  )
}

/** İçe doğru küçültülmüş kopya: kalın camın iç yüzeyindeki yansıma çizgisi için. */
export function insetPolygon(points: readonly Pt[], scale = 0.86): Pt[] {
  const [cx, cy] = centroid(points)
  return points.map(([x, y]) => [cx + (x - cx) * scale, cy + (y - cy) * scale] as const)
}
