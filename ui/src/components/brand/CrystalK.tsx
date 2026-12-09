import { useId } from 'react'
import { ALL_SHAPES, VIEW, SHAPE_BOUNDS, facetTint, facets, starFacets, starPoints, type Pt } from './kGeometry'

const toPath = (points: readonly Pt[]) =>
  points.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`).join(' ') + ' Z'

/** Kristal K marka işareti (vektör, fasetli). Başlıkta ve Genel Bakış'ta kullanılır. */
export function CrystalK({
  size = 32,
  className = '',
  title,
}: {
  size?: number
  className?: string
  title?: string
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
              <stop offset="0%" stopColor={shape.fill[0]} />
              <stop offset="100%" stopColor={shape.fill[1]} />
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
          <stop offset="0%" stopColor="#FFFFFF" />
          <stop offset="100%" stopColor="#9FD6D8" />
        </radialGradient>
      </defs>
      {ALL_SHAPES.map((shape) => {
        const { ring, table } = facets(shape.points)
        return (
          <g key={shape.id} strokeLinejoin="round">
            <path d={toPath(shape.points)} fill={`url(#${uid}-${shape.id})`} />
            {ring.map((facet, i) =>
              facetTint(facet.shade).map((color, j) => <path key={`${i}-${j}`} d={toPath(facet.points)} fill={color} />),
            )}
            <path d={toPath(table)} fill={`url(#${uid}-glass)`} stroke="#FFFFFF" strokeOpacity={0.75} strokeWidth={3.5} />
            {shape.points.map(([x, y], i) => (
              <line key={i} x1={x} y1={y} x2={table[i][0]} y2={table[i][1]} stroke="#FFFFFF" strokeOpacity={0.55} strokeWidth={2.5} />
            ))}
            <path d={toPath(shape.points)} fill="none" stroke={shape.edge} strokeWidth={7} />
          </g>
        )
      })}
      <path d={toPath(star)} fill={`url(#${uid}-star)`} />
      {starFacets(star).map((facet, i) =>
        facetTint(facet.shade).map((color, j) => <path key={`s${i}-${j}`} d={toPath(facet.points)} fill={color} />),
      )}
      <path d={toPath(star)} fill="none" stroke="#5FAEB2" strokeWidth={7} strokeLinejoin="round" />
    </svg>
  )
}

/** "Kariyerİzi" yazısı: İ'nin noktası Aqua Splash elmas. */
export function Wordmark({ className = '' }: { className?: string }) {
  return (
    <span className={`wordmark ${className}`.trim()} aria-label="Kariyerİzi">
      <span aria-hidden="true">
        Kariyer
        <span className="wordmark-i">
          I<span className="wordmark-dot" />
        </span>
        zi
      </span>
    </span>
  )
}
