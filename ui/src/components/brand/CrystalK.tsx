import { useId } from 'react'
import {
  ALL_SHAPES,
  GLASS,
  VIEW,
  SHAPE_BOUNDS,
  facets,
  glassTint,
  insetPolygon,
  rgba,
  starFacets,
  starPoints,
  type Pt,
} from './kGeometry'

const toPath = (points: readonly Pt[]) =>
  points.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`).join(' ') + ' Z'

/**
 * Kristal K marka işareti: saydam cam (vektör, fasetli). Başlıkta ve Genel Bakış'ta kullanılır.
 * Gövde arkasını gösterir; iç yansıma, Fresnel kenar ışığı ve hafif renk kırılması vardır.
 * [shine] ile üzerinden ara sıra bir ışık yansıması geçer.
 */
export function CrystalK({
  size = 32,
  className = '',
  title,
  shine = false,
}: {
  size?: number
  className?: string
  title?: string
  shine?: boolean
}) {
  const uid = useId().replace(/:/g, '')
  const star = starPoints()
  return (
    <svg
      className={`crystal-k ${className}`.trim()}
      width={size}
      height={size}
      viewBox={`${VIEW.x} ${VIEW.y} ${VIEW.w} ${VIEW.h}`}
      role={title ? 'img' : undefined}
      aria-hidden={title ? undefined : true}
      aria-label={title}
    >
      <defs>
        {ALL_SHAPES.map((shape) => {
          const b = SHAPE_BOUNDS(shape.points)
          return (
            <linearGradient
              key={shape.id}
              id={`${uid}-${shape.id}`}
              gradientUnits="userSpaceOnUse"
              x1={b.minX}
              y1={b.minY}
              x2={b.maxX}
              y2={b.maxY}
            >
              <stop offset="0%" stopColor={rgba(shape.fill[0], GLASS.body)} />
              <stop offset="100%" stopColor={rgba(shape.fill[1], GLASS.bodyDeep)} />
            </linearGradient>
          )
        })}
        <linearGradient id={`${uid}-glass`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#FFFFFF" stopOpacity={0.6} />
          <stop offset="38%" stopColor="#FFFFFF" stopOpacity={0.1} />
          <stop offset="52%" stopColor="#FFFFFF" stopOpacity={0.45} />
          <stop offset="58%" stopColor="#FFFFFF" stopOpacity={0.05} />
          <stop offset="100%" stopColor="#FFFFFF" stopOpacity={0.18} />
        </linearGradient>
        <radialGradient id={`${uid}-star`} cx="0.5" cy="0.5" r="0.5">
          <stop offset="0%" stopColor="rgba(255,255,255,0.95)" />
          <stop offset="45%" stopColor="rgba(234,248,248,0.6)" />
          <stop offset="100%" stopColor="rgba(159,214,216,0.45)" />
        </radialGradient>
        <radialGradient id={`${uid}-inner`} cx="0.38" cy="0.32" r="0.75">
          <stop offset="0%" stopColor="#FFFFFF" stopOpacity={0.3} />
          <stop offset="100%" stopColor="#FFFFFF" stopOpacity={0} />
        </radialGradient>
        <linearGradient id={`${uid}-sweep`} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor="#FFFFFF" stopOpacity={0} />
          <stop offset="45%" stopColor="#FFFFFF" stopOpacity={0} />
          <stop offset="50%" stopColor="#FFFFFF" stopOpacity={0.75} />
          <stop offset="55%" stopColor="#FFFFFF" stopOpacity={0} />
          <stop offset="100%" stopColor="#FFFFFF" stopOpacity={0} />
        </linearGradient>
        <clipPath id={`${uid}-clip`}>
          {ALL_SHAPES.map((shape) => (
            <path key={shape.id} d={toPath(shape.points)} />
          ))}
          <path d={toPath(star)} />
        </clipPath>
      </defs>
      {ALL_SHAPES.map((shape) => {
        const { ring, table } = facets(shape.points)
        return (
          <g key={shape.id} strokeLinejoin="round">
            <path d={toPath(shape.points)} fill={`url(#${uid}-${shape.id})`} />
            <path d={toPath(shape.points)} fill={`url(#${uid}-inner)`} />
            {ring.map((facet, i) =>
              glassTint(facet.shade).map((color, j) => <path key={`${i}-${j}`} d={toPath(facet.points)} fill={color} />),
            )}
            <path d={toPath(insetPolygon(shape.points))} fill="none" stroke={rgba(shape.edge, 0.32)} strokeWidth={5} />
            <path d={toPath(table)} fill={`url(#${uid}-glass)`} stroke="#FFFFFF" strokeOpacity={0.7} strokeWidth={3} />
            {shape.points.map(([x, y], i) => (
              <line key={i} x1={x} y1={y} x2={table[i][0]} y2={table[i][1]} stroke="#FFFFFF" strokeOpacity={0.45} strokeWidth={2} />
            ))}
            {ring
              .filter((facet) => facet.shade >= 0.25)
              .map((facet, i) => (
                <line
                  key={`hl${i}`}
                  x1={facet.points[0][0]}
                  y1={facet.points[0][1]}
                  x2={facet.points[1][0]}
                  y2={facet.points[1][1]}
                  stroke="#FFFFFF"
                  strokeOpacity={0.7 * facet.shade}
                  strokeWidth={8}
                  strokeLinecap="round"
                />
              ))}
            <path d={toPath(shape.points)} fill="none" stroke="rgba(229,147,121,0.45)" strokeWidth={3} transform="translate(2.4 1.6)" />
            <path d={toPath(shape.points)} fill="none" stroke="rgba(98,181,184,0.5)" strokeWidth={3} transform="translate(-2.4 -1.6)" />
            <path d={toPath(shape.points)} fill="none" stroke={rgba(shape.edge, 0.85)} strokeWidth={6} />
            <path d={toPath(insetPolygon(shape.points, 0.975))} fill="none" stroke="#FFFFFF" strokeOpacity={GLASS.rim} strokeWidth={2.2} />
          </g>
        )
      })}
      <path d={toPath(star)} fill={`url(#${uid}-star)`} />
      {starFacets(star).map((facet, i) =>
        glassTint(facet.shade).map((color, j) => <path key={`s${i}-${j}`} d={toPath(facet.points)} fill={color} />),
      )}
      <path d={toPath(star)} fill="none" stroke="rgba(95,174,178,0.85)" strokeWidth={6} strokeLinejoin="round" />
      <path d={toPath(insetPolygon(star, 0.96))} fill="none" stroke="#FFFFFF" strokeOpacity={0.9} strokeWidth={2} strokeLinejoin="round" />
      {shine && (
        <g clipPath={`url(#${uid}-clip)`}>
          {/* Işık yansıması: camın üzerinden soldan sağa geçer (CSS ile hareket eder). */}
          <g className="crystal-k-sweep">
            <rect
              x={VIEW.x - VIEW.w * 0.6}
              y={VIEW.y - VIEW.h * 0.2}
              width={VIEW.w * 0.6}
              height={VIEW.h * 1.4}
              fill={`url(#${uid}-sweep)`}
              transform="skewX(-18)"
            />
          </g>
        </g>
      )}
    </svg>
  )
}

/** "Kariyerİzin" yazısı: İ'nin noktası Aqua Splash elmas. */
export function Wordmark({ className = '' }: { className?: string }) {
  return (
    <span className={`wordmark ${className}`.trim()} aria-label="Kariyerİzin">
      <span aria-hidden="true">
        Kariyer
        <span className="wordmark-i">
          I<span className="wordmark-dot" />
        </span>
        zin
      </span>
    </span>
  )
}
