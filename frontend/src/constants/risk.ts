import type { RiskSlug } from '../types/trip'

/**
 * Ordinal risk ramp: lightness falls monotonically from Low to No Travel so the
 * order reads even without hue (validated for colour-vision deficiency). Every
 * place a colour appears, the level's name appears with it.
 */
export const RISK_LEVELS: { slug: RiskSlug; label: string; color: string }[] = [
  { slug: 'low', label: 'Low', color: '#86c29a' },
  { slug: 'moderate', label: 'Moderate', color: '#c98a14' },
  { slug: 'high', label: 'High', color: '#d05a1a' },
  { slug: 'severe', label: 'Severe', color: '#b52c28' },
  { slug: 'no_travel', label: 'No Travel', color: '#68163d' },
]

export const UNKNOWN_COLOR = '#aab1ba'

export const RISK_BY_SLUG = Object.fromEntries(RISK_LEVELS.map((r) => [r.slug, r])) as Record<
  RiskSlug,
  (typeof RISK_LEVELS)[number]
>

export const riskColor = (slug: RiskSlug | null) => (slug ? RISK_BY_SLUG[slug].color : UNKNOWN_COLOR)
export const riskLabel = (slug: RiskSlug | null) => (slug ? RISK_BY_SLUG[slug].label : 'No forecast')

/** Thresholds shown in the legend, straight from the spec table. */
export const RISK_RULES = {
  wind: ['< 25 mph', '25–34', '35–44', '45–54', '≥ 55'],
  rain: ['< 0.10 in/hr', '0.10–0.25', '0.25–0.50', '0.50–1.00', '> 1.00'],
  snow: ['< 0.5 in/hr', '0.5–1.0', '1.0–2.0', '2.0–3.0', '> 3.0'],
}
