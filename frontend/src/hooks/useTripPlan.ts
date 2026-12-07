import { useCallback, useEffect, useRef, useState } from 'react'

import { ApiError, api } from '../services/api'
import type { Heatmap, TripPlan, TripRequest } from '../types/trip'

type Status = 'idle' | 'loading' | 'success' | 'error'

/** Owns the plan request lifecycle; a new submit cancels the one in flight. */
export function useTripPlan() {
  const [status, setStatus] = useState<Status>('idle')
  const [plan, setPlan] = useState<TripPlan | null>(null)
  const [error, setError] = useState<string | null>(null)
  const inflight = useRef<AbortController | null>(null)

  const submit = useCallback(async (req: TripRequest) => {
    inflight.current?.abort()
    const controller = new AbortController()
    inflight.current = controller
    setStatus('loading')
    setError(null)
    try {
      const result = await api.plan(req, controller.signal)
      setPlan(result)
      setStatus('success')
    } catch (err) {
      if ((err as Error).name === 'AbortError') return
      setError(err instanceof ApiError ? err.message : 'Something went wrong. Please try again.')
      setStatus('error')
    }
  }, [])

  useEffect(() => () => inflight.current?.abort(), [])

  return { status, plan, error, submit }
}

/** Fetches the 0–48 h corridor heatmap once a plan exists. */
export function useHeatmap(plan: TripPlan | null) {
  const [result, setResult] = useState<{ plan: TripPlan; heatmap?: Heatmap; error?: string } | null>(null)

  useEffect(() => {
    if (!plan) return
    const controller = new AbortController()
    api
      .heatmap(plan.bounds, plan.departure, plan.load_lb, controller.signal)
      .then((heatmap) => setResult({ plan, heatmap }))
      .catch((err: Error) => {
        if (err.name !== 'AbortError') setResult({ plan, error: err.message })
      })
    return () => controller.abort()
  }, [plan])

  // A result only counts for the plan it was fetched for.
  const current = result && result.plan === plan ? result : null
  return {
    heatmap: current?.heatmap ?? null,
    loading: plan !== null && current === null,
    error: current?.error ?? null,
  }
}
