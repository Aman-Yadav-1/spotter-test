import { RISK_BY_SLUG } from '../../constants/risk'
import { formatDuration, formatEta, formatMiles } from '../../lib/format'
import type { RiskSlug, RouteOption } from '../../types/trip'
import { RiskBar } from './RiskBar'

interface Props {
  route: RouteOption
  departure: string
  recommended: boolean
  selected: boolean
  onSelect: () => void
}

// The three tiers the recommendation ranks on, most serious first.
const HEADLINE_LEVELS: RiskSlug[] = ['no_travel', 'severe', 'high']

export function RouteCard({ route, departure, recommended, selected, onSelect }: Props) {
  const { summary } = route
  const flagged = HEADLINE_LEVELS.filter((slug) => summary.miles_by_risk[slug] > 0)

  return (
    <button
      type="button"
      role="radio"
      aria-checked={selected}
      className={`route-card${selected ? ' is-selected' : ''}`}
      onClick={onSelect}
    >
      <div className="route-card__head">
        <span className="route-card__name">{route.name}</span>
        {recommended && <span className="badge badge--recommended">Recommended</span>}
        <span className="route-card__time">{formatDuration(route.duration_s)}</span>
      </div>
      <div className="route-card__meta">
        {route.via.length > 0 && <span>via {route.via.join(', ')}</span>}
        <span>{formatMiles(route.distance_mi)}</span>
        <span>arrives {formatEta(route.arrival, departure)}</span>
      </div>

      <RiskBar summary={summary} total={route.distance_mi} />

      <div className="route-card__flags">
        {flagged.length === 0 ? (
          <span className="flag flag--clear">No High, Severe or No Travel miles</span>
        ) : (
          flagged.map((slug) => (
            <span key={slug} className="flag">
              <i style={{ background: RISK_BY_SLUG[slug].color }} aria-hidden="true" />
              {RISK_BY_SLUG[slug].label} {Math.round(summary.miles_by_risk[slug])} mi
            </span>
          ))
        )}
        {summary.unknown_mi > 0 && <span className="flag flag--muted">{Math.round(summary.unknown_mi)} mi beyond forecast</span>}
      </div>
    </button>
  )
}
