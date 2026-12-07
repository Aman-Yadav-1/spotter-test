/** Mirrors the JSON returned by the Django API (`/api/plan`, `/api/heatmap`). */

export type RiskSlug = 'low' | 'moderate' | 'high' | 'severe' | 'no_travel'

export interface Place {
  label: string
  lat?: number
  lon?: number
}

export interface CheckpointWeather {
  wind_mph: number
  gust_mph: number | null
  rain_in_hr: number
  snow_in_hr: number
}

export interface Checkpoint {
  mile: number
  lat: number
  lon: number
  eta: string
  covers_mi: number
  /** null when the ETA falls outside the forecast window */
  risk: RiskSlug | null
  reasons: string[]
  factors: Record<'wind' | 'rain' | 'snow', RiskSlug> | null
  weather: CheckpointWeather | null
}

export interface RouteSummary {
  miles_by_risk: Record<RiskSlug, number>
  unknown_mi: number
  average_risk: number | null
  worst_risk: RiskSlug | null
}

export interface RouteOption {
  id: string
  name: string
  via: string[]
  rank: number
  distance_mi: number
  duration_s: number
  arrival: string
  summary: RouteSummary
  /** [lon, lat, seconds since departure] */
  geometry: [number, number, number][]
  checkpoints: Checkpoint[]
}

export interface TripPlan {
  origin: Required<Place>
  destination: Required<Place>
  departure: string
  load_lb: number
  spacing_mi: number
  forecast_until: string
  recommended_route_id: string
  recommendation_reason: string
  routes: RouteOption[]
  /** [minLon, minLat, maxLon, maxLat] */
  bounds: [number, number, number, number]
  demo_data: boolean
}

export interface TripRequest {
  origin: Place
  destination: Place
  departure: string
  load_lb: number
}

export interface Heatmap {
  start: string
  step_hours: number
  cell_deg: [number, number]
  /** [lon, lat] for each grid cell */
  points: [number, number][]
  /** frames[hour][cellIndex] = risk level 0–4, or -1 when unknown */
  frames: number[][]
  demo_data: boolean
}
