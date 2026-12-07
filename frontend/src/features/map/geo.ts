/** Pure data → GeoJSON builders for the map. No MapLibre imports here. */

import type { Feature, FeatureCollection, LineString, Point } from 'geojson'

import { riskColor } from '../../constants/risk'
import type { Heatmap, RouteOption, TripPlan } from '../../types/trip'

const secondsSince = (iso: string, startIso: string) => (Date.parse(iso) - Date.parse(startIso)) / 1000

/**
 * Lines for every route. The selected route is cut into pieces, one per
 * checkpoint, each coloured by that checkpoint's risk, so the line itself shows
 * where along the trip the danger is. Other routes stay neutral.
 */
export function routeLines(plan: TripPlan, selectedId: string): FeatureCollection<LineString> {
  const features: Feature<LineString>[] = []
  for (const route of plan.routes) {
    const selected = route.id === selectedId
    if (!selected) {
      features.push({
        type: 'Feature',
        properties: { routeId: route.id, selected: false, color: '#7d8794' },
        geometry: { type: 'LineString', coordinates: route.geometry.map(([lon, lat]) => [lon, lat]) },
      })
      continue
    }
    features.push(...riskSegments(route, plan.departure))
  }
  // Selected route last so it draws on top.
  features.sort((a, b) => Number(a.properties!.selected) - Number(b.properties!.selected))
  return { type: 'FeatureCollection', features }
}

function riskSegments(route: RouteOption, departure: string): Feature<LineString>[] {
  const cpTimes = route.checkpoints.map((cp) => secondsSince(cp.eta, departure))
  // Boundary between checkpoint i and i+1 is halfway between their ETAs.
  const bounds = cpTimes.slice(1).map((t, i) => (t + cpTimes[i]) / 2)

  const pieces: Feature<LineString>[] = []
  let cpIndex = 0
  let coords: number[][] = [route.geometry[0].slice(0, 2)]
  for (let k = 1; k < route.geometry.length; k++) {
    const [lon, lat, t] = route.geometry[k]
    const prevT = route.geometry[k - 1][2]
    const mid = (t + prevT) / 2
    let next = cpIndex
    while (next < bounds.length && mid > bounds[next]) next++
    if (next !== cpIndex) {
      pieces.push(segment(route, cpIndex, coords))
      coords = [route.geometry[k - 1].slice(0, 2)]
      cpIndex = next
    }
    coords.push([lon, lat])
  }
  pieces.push(segment(route, cpIndex, coords))
  return pieces
}

function segment(route: RouteOption, cpIndex: number, coords: number[][]): Feature<LineString> {
  return {
    type: 'Feature',
    properties: { routeId: route.id, selected: true, color: riskColor(route.checkpoints[cpIndex].risk) },
    geometry: { type: 'LineString', coordinates: coords },
  }
}

export function checkpointPoints(plan: TripPlan, selectedId: string): FeatureCollection<Point> {
  return {
    type: 'FeatureCollection',
    features: plan.routes.flatMap((route) =>
      route.checkpoints.map((cp, index) => ({
        type: 'Feature' as const,
        id: hashId(route.id, index),
        properties: {
          routeId: route.id,
          index,
          selected: route.id === selectedId,
          color: riskColor(cp.risk),
        },
        geometry: { type: 'Point' as const, coordinates: [cp.lon, cp.lat] },
      })),
    ),
  }
}

/** Numeric feature ids let MapLibre's feature-state highlight a checkpoint cheaply. */
export const hashId = (routeId: string, index: number) => routeId.charCodeAt(0) * 10_000 + index

export function heatmapPoints(heatmap: Heatmap): FeatureCollection<Point> {
  return {
    type: 'FeatureCollection',
    features: heatmap.points.map((coords, cell) => {
      const properties: Record<string, number> = {}
      heatmap.frames.forEach((frame, hour) => {
        properties[`h${hour}`] = Math.max(0, frame[cell])
      })
      return { type: 'Feature', properties, geometry: { type: 'Point', coordinates: coords } }
    }),
  }
}

/** Where the truck is `seconds` after departure, by interpolating the route's own timeline. */
export function positionAt(route: RouteOption, seconds: number): [number, number] {
  const g = route.geometry
  if (seconds <= 0) return [g[0][0], g[0][1]]
  if (seconds >= g[g.length - 1][2]) return [g[g.length - 1][0], g[g.length - 1][1]]
  let lo = 0
  let hi = g.length - 1
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1
    if (g[mid][2] <= seconds) lo = mid
    else hi = mid
  }
  const [lon0, lat0, t0] = g[lo]
  const [lon1, lat1, t1] = g[hi]
  const f = t1 === t0 ? 0 : (seconds - t0) / (t1 - t0)
  return [lon0 + (lon1 - lon0) * f, lat0 + (lat1 - lat0) * f]
}
