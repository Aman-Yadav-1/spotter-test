import type { Heatmap, Place, TripPlan, TripRequest } from '../types/trip'

const BASE = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')

export class ApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let resp: Response
  try {
    resp = await fetch(`${BASE}${path}`, {
      ...init,
      headers: { 'Content-Type': 'application/json', ...init?.headers },
    })
  } catch (err) {
    if ((err as Error).name === 'AbortError') throw err
    throw new ApiError('Could not reach the server. Check your connection.', 0)
  }
  const body = await resp.json().catch(() => null)
  if (!resp.ok) throw new ApiError(errorMessage(body), resp.status)
  return body as T
}

/** DRF returns either `{detail}` or `{field: [messages]}`; flatten to one sentence. */
function errorMessage(body: unknown): string {
  if (!body || typeof body !== 'object') return 'Something went wrong. Please try again.'
  const record = body as Record<string, unknown>
  if (typeof record.detail === 'string') return record.detail
  const first = Object.entries(record)[0]
  if (!first) return 'Something went wrong. Please try again.'
  const [field, value] = first
  const text = Array.isArray(value) ? String(value[0]) : typeof value === 'object' ? errorMessage(value) : String(value)
  return field === 'non_field_errors' ? text : `${humanize(field)}: ${text}`
}

const humanize = (field: string) => field.replace(/_lb$/, '').replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase())

export const api = {
  geocode: (q: string, signal?: AbortSignal) =>
    request<{ results: Required<Place>[] }>(`/api/geocode?q=${encodeURIComponent(q)}`, { signal }).then((r) => r.results),

  plan: (body: TripRequest, signal?: AbortSignal) =>
    request<TripPlan>('/api/plan', { method: 'POST', body: JSON.stringify(body), signal }),

  heatmap: (bounds: TripPlan['bounds'], start: string, loadLb: number, signal?: AbortSignal) => {
    const params = new URLSearchParams({ bbox: bounds.join(','), start, load_lb: String(loadLb) })
    return request<Heatmap>(`/api/heatmap?${params}`, { signal })
  },
}
