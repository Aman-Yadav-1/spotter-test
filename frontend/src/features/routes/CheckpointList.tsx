import { riskColor, riskLabel } from '../../constants/risk'
import { formatEta } from '../../lib/format'
import type { RouteOption } from '../../types/trip'
import { driverText, weatherLine } from './checkpointText'

interface Props {
  route: RouteOption
  departure: string
  spacingMi: number
  activeIndex: number | null
  onHover: (index: number | null) => void
}

export function CheckpointList({ route, departure, spacingMi, activeIndex, onHover }: Props) {
  return (
    <section className="checkpoints" aria-labelledby="checkpoints-title">
      <header className="section-head">
        <h2 id="checkpoints-title">{route.name} checkpoints</h2>
        <span className="muted">every {spacingMi} mi · weather at ETA</span>
      </header>
      <ol className="checkpoint-list" onMouseLeave={() => onHover(null)}>
        {route.checkpoints.map((cp, i) => (
          <li
            key={cp.mile}
            className={i === activeIndex ? 'is-active' : undefined}
            onMouseEnter={() => onHover(i)}
            onFocus={() => onHover(i)}
            tabIndex={0}
          >
            <span className="cp-mile">{Math.round(cp.mile)}</span>
            <span className="cp-dot" style={{ background: riskColor(cp.risk) }} aria-hidden="true" />
            <div className="cp-body">
              <div className="cp-line">
                <span className="cp-risk">{riskLabel(cp.risk)}</span>
                <span className="cp-eta">{formatEta(cp.eta, departure)}</span>
              </div>
              <div className="cp-weather">{weatherLine(cp)}</div>
              {cp.reasons.length > 0 && <div className="cp-reasons">Driven by {driverText(cp)}</div>}
            </div>
          </li>
        ))}
      </ol>
    </section>
  )
}
