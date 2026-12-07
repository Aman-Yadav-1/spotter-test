import type { Checkpoint } from '../../types/trip'

export function weatherLine(cp: Checkpoint): string {
  const w = cp.weather
  if (!w) return 'ETA is beyond the forecast window'
  const parts = [`Wind ${Math.round(w.wind_mph)} mph${w.gust_mph ? ` (gusts ${Math.round(w.gust_mph)})` : ''}`]
  if (w.rain_in_hr >= 0.01) parts.push(`rain ${w.rain_in_hr.toFixed(2)} in/hr`)
  if (w.snow_in_hr >= 0.05) parts.push(`snow ${w.snow_in_hr.toFixed(1)} in/hr`)
  if (parts.length === 1) parts.push('dry')
  return parts.join(' · ')
}

/** "snow", "wind and rain", or the load rule that escalated the wind level. */
export const driverText = (cp: Checkpoint) =>
  cp.reasons.map((r) => r.charAt(0).toLowerCase() + r.slice(1)).join(' and ')
