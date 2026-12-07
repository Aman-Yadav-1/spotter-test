import { describe, expect, it } from 'vitest'

import type { Checkpoint, RouteOption, TripPlan } from '../../types/trip'
import { positionAt, routeLines } from './geo'

const DEPARTURE = '2026-12-07T12:00:00Z'

function checkpoint(mile: number, seconds: number, risk: Checkpoint['risk']): Checkpoint {
  return {
    mile,
    lat: 0,
    lon: mile,
    eta: new Date(Date.parse(DEPARTURE) + seconds * 1000).toISOString(),
    covers_mi: 10,
    risk,
    reasons: [],
    factors: null,
    weather: null,
  }
}

const route: RouteOption = {
  id: 'A',
  name: 'Route A',
  via: [],
  rank: 1,
  distance_mi: 20,
  duration_s: 2000,
  arrival: DEPARTURE,
  summary: { miles_by_risk: { low: 20, moderate: 0, high: 0, severe: 0, no_travel: 0 }, unknown_mi: 0, average_risk: 0, worst_risk: 'low' },
  // Straight line along the equator, one vertex per 100 s.
  geometry: Array.from({ length: 21 }, (_, i) => [i, 0, i * 100] as [number, number, number]),
  checkpoints: [checkpoint(0, 0, 'low'), checkpoint(10, 1000, 'high'), checkpoint(20, 2000, 'severe')],
}

const plan = { departure: DEPARTURE, routes: [route] } as unknown as TripPlan

describe('positionAt', () => {
  it('interpolates along the route timeline', () => {
    expect(positionAt(route, 250)).toEqual([2.5, 0])
  })

  it('clamps before departure and after arrival', () => {
    expect(positionAt(route, -10)).toEqual([0, 0])
    expect(positionAt(route, 99_999)).toEqual([20, 0])
  })
})

describe('routeLines', () => {
  it('colours the selected route by the checkpoint covering each stretch', () => {
    const pieces = routeLines(plan, 'A').features
    expect(pieces.map((f) => f.properties?.color)).toEqual(['#86c29a', '#d05a1a', '#b52c28'])
    // Boundaries sit halfway between checkpoint ETAs (500 s and 1500 s → lon 5 and 15).
    expect(pieces[0].geometry.coordinates.at(-1)).toEqual([5, 0])
    expect(pieces[2].geometry.coordinates[0]).toEqual([15, 0])
  })

  it('keeps pieces contiguous so the line has no gaps', () => {
    const pieces = routeLines(plan, 'A').features
    for (let i = 1; i < pieces.length; i++) {
      expect(pieces[i].geometry.coordinates[0]).toEqual(pieces[i - 1].geometry.coordinates.at(-1))
    }
  })

  it('draws unselected routes as a single neutral line', () => {
    const lines = routeLines(plan, 'B').features
    expect(lines).toHaveLength(1)
    expect(lines[0].properties?.selected).toBe(false)
  })
})
