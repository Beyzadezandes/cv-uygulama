import { CrystalK } from './brand/CrystalK'

export type HeroTarget = 'basecv' | 'review' | 'cvs'

type Node = {
  id: string
  label: string
  value: string
  detail: string
  tone: 'ok' | 'idle'
  target: HeroTarget
}

/**
 * Genel Bakış'ın merkezi: heykelsi kristal K, yörünge halkası ve ince geometrik
 * çizgilerle bağlı üç telemetri düğümü. Sayılar kullanıcının gerçek verisinden gelir.
 */
export default function OverviewHero({
  cvState,
  matched,
  matchAvg,
  pdfCount,
  loading,
  firstName,
  onNavigate,
  onReplayIntro,
}: {
  cvState: 'own' | 'demo' | 'none'
  matched: number
  matchAvg: number | null
  pdfCount: number
  loading: boolean
  firstName: string
  onNavigate: (target: HeroTarget) => void
  onReplayIntro: () => void
}) {
  const nodes: Node[] = [
    {
      id: '01',
      label: 'ANA CV',
      value: cvState === 'own' ? 'DOĞRULANDI' : cvState === 'demo' ? 'DEMO VERİ' : 'YÜKLENMEDİ',
      detail: cvState === 'own' ? '%100 GERÇEK VERİ' : cvState === 'demo' ? 'KENDİ CV’NİZİ YÜKLEYİN' : 'İLK ADIM: CV YÜKLE',
      tone: cvState === 'own' ? 'ok' : 'idle',
      target: 'basecv',
    },
    {
      id: '02',
      label: 'EŞLEŞEN İLAN',
      value: loading ? '—' : `${matched} EŞLEŞEN İLAN`,
      detail: matchAvg !== null ? `ORT. %${matchAvg} UYUM` : 'HENÜZ PUANLANMADI',
      tone: matched > 0 ? 'ok' : 'idle',
      target: 'review',
    },
    {
      id: '03',
      label: 'ATS PDF',
      value: loading ? '—' : `${pdfCount} ATS PDF`,
      detail: pdfCount > 0 ? 'TEK SÜTUN • HAZIR' : 'TEK SÜTUN • BEKLİYOR',
      tone: pdfCount > 0 ? 'ok' : 'idle',
      target: 'cvs',
    },
  ]

  return (
    <section className="hero" aria-label="Genel Bakış özeti">
      <div className="hero-head">
        <div>
          <span className="hero-kicker">GENEL BAKIŞ</span>
          <h1 className="hero-title">{firstName ? `Hoş geldin, ${firstName}.` : 'Kariyer izine hoş geldin.'}</h1>
        </div>
        <button className="btn btn-sm btn-ghost" type="button" onClick={onReplayIntro}>
          ↺ İzi Tekrar İzle
        </button>
      </div>

      <div className="hero-stage">
        <svg className="hero-lines" viewBox="0 0 1000 460" aria-hidden="true">
          <g className="hero-orbit">
            <circle cx="500" cy="230" r="168" />
            <circle className="hero-orbit-dash" cx="500" cy="230" r="186" />
          </g>
          <polyline points="368,126 330,86 300,86" />
          <polyline points="666,212 700,196 735,196" />
          <polyline points="376,336 350,362 330,362" />
          {[
            [368, 126],
            [666, 212],
            [376, 336],
          ].map(([x, y]) => (
            <rect key={`${x}-${y}`} className="hero-joint" x={x - 4} y={y - 4} width="8" height="8" transform={`rotate(45 ${x} ${y})`} />
          ))}
        </svg>
        <div className="hero-k">
          <CrystalK size={260} title="Kariyerİzin kristal K" shine />
        </div>
        {nodes.map((node, i) => (
          <button
            key={node.id}
            type="button"
            className={`hud hud-${i + 1} is-${node.tone}`}
            onClick={() => onNavigate(node.target)}
          >
            <span className="hud-id">
              {node.id} // {node.label}
            </span>
            <strong className="hud-value">{node.value}</strong>
            <span className="hud-detail">{node.detail}</span>
          </button>
        ))}
      </div>
    </section>
  )
}
