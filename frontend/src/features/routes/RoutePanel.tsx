import { RISK_LEVELS } from '../../constants/risk'
import { formatLoad } from '../../lib/format'
import type { TripPlan } from '../../types/trip'
import { CheckpointList } from './CheckpointList'
import { RouteCard } from './RouteCard'
import './RoutePanel.css'

interface Props {
  plan: TripPlan
  selectedId: string
  onSelect: (id: string) => void
  activeCheckpoint: number | null
  onCheckpointHover: (index: number | null) => void
}

export function RoutePanel({ plan, selectedId, onSelect, activeCheckpoint, onCheckpointHover }: Props) {
  const ranked = [...plan.routes].sort((a, b) => a.rank - b.rank)
  const selected = plan.routes.find((r) => r.id === selectedId) ?? ranked[0]
  const best = plan.routes.find((r) => r.id === plan.recommended_route_id)!
  const bestHasNoTravel = best.summary.miles_by_risk.no_travel > 0

  return (
    <div className="route-panel">
      <section className="verdict" aria-live="polite">
        <p className="verdict__eyebrow">
          {plan.origin.label.split(',')[0]} → {plan.destination.label.split(',')[0]} · {formatLoad(plan.load_lb)}
        </p>
        <h2 className="verdict__title">Take {best.name}</h2>
        <p className="verdict__reason">{plan.recommendation_reason}</p>
        {bestHasNoTravel && (
          <p className="verdict__warning" role="alert">
            Every option crosses a No Travel stretch at this departure time. Consider leaving later.
          </p>
        )}
      </section>

      <section aria-labelledby="routes-title">
        <header className="section-head">
          <h2 id="routes-title">Route options</h2>
          <span className="muted">ranked by safety, then time</span>
        </header>
        <div className="route-list" role="radiogroup" aria-labelledby="routes-title">
          {ranked.map((route) => (
            <RouteCard
              key={route.id}
              route={route}
              departure={plan.departure}
              recommended={route.id === plan.recommended_route_id}
              selected={route.id === selected.id}
              onSelect={() => onSelect(route.id)}
            />
          ))}
        </div>
        <ul className="risk-key" aria-label="Risk levels">
          {RISK_LEVELS.map((r) => (
            <li key={r.slug}>
              <i style={{ background: r.color }} aria-hidden="true" />
              {r.label}
            </li>
          ))}
        </ul>
      </section>

      <CheckpointList
        route={selected}
        departure={plan.departure}
        spacingMi={plan.spacing_mi}
        activeIndex={activeCheckpoint}
        onHover={onCheckpointHover}
      />
    </div>
  )
}
