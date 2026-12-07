import { RISK_LEVELS, UNKNOWN_COLOR } from '../../constants/risk'
import type { RouteSummary } from '../../types/trip'

/** Stacked bar of route miles by risk level, Low → No Travel, left to right. */
export function RiskBar({ summary, total }: { summary: RouteSummary; total: number }) {
  const segments = [
    ...RISK_LEVELS.map((r) => ({ key: r.slug, label: r.label, color: r.color, miles: summary.miles_by_risk[r.slug] })),
    { key: 'unknown', label: 'No forecast', color: UNKNOWN_COLOR, miles: summary.unknown_mi },
  ].filter((s) => s.miles > 0)

  const description = segments.map((s) => `${s.label} ${Math.round(s.miles)} mi`).join(', ')

  return (
    <div className="risk-bar" role="img" aria-label={`Miles by risk: ${description}`}>
      {segments.map((s) => (
        <span
          key={s.key}
          className="risk-bar__seg"
          style={{ flexGrow: s.miles / total, background: s.color }}
          title={`${s.label}: ${Math.round(s.miles)} mi`}
        />
      ))}
    </div>
  )
}
