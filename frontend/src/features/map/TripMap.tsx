import 'maplibre-gl/dist/maplibre-gl.css'

import type { ExpressionSpecification, GeoJSONSource, Map as MlMap } from 'maplibre-gl'
import { useEffect, useRef, useState } from 'react'

import { RISK_BY_SLUG } from '../../constants/risk'
import type { Heatmap, TripPlan } from '../../types/trip'
import { checkpointPopup } from './checkpointPopup'
import maplibregl from './maplibre'
import { checkpointPoints, hashId, heatmapPoints, positionAt, routeLines } from './geo'
import './TripMap.css'

const STYLE_URL = 'https://basemaps.cartocdn.com/gl/positron-gl-style/style.json'
const US_VIEW = { center: [-96, 38.5] as [number, number], zoom: 3.6 }
const FALLBACK_STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {},
  layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#e9ebe6' } }],
}
const EMPTY: GeoJSON.FeatureCollection = { type: 'FeatureCollection', features: [] }

/**
 * MapLibre's heatmap kernel is a Gaussian; summed over a regular grid whose
 * spacing is `s` with radius `r = 2s`, the density under a uniform field of
 * weight w is ≈ 1.114·w. Dividing that out makes density ≈ risk level / 4, so the
 * colour ramp below maps density straight back onto risk levels.
 */
const RADIUS_PER_CELL = 2
const HEATMAP_INTENSITY = 1 / 1.114

const HEATMAP_COLOR: ExpressionSpecification = [
  'interpolate', ['linear'], ['heatmap-density'],
  0, 'rgba(0,0,0,0)',
  0.14, 'rgba(201,138,20,0)',
  0.25, RISK_BY_SLUG.moderate.color,
  0.5, RISK_BY_SLUG.high.color,
  0.75, RISK_BY_SLUG.severe.color,
  1, RISK_BY_SLUG.no_travel.color,
]

interface Props {
  plan: TripPlan | null
  selectedId: string | null
  onSelectRoute: (id: string) => void
  heatmap: Heatmap | null
  showHeatmap: boolean
  /** Hours after departure, fractional, 0–48 */
  hour: number
  activeCheckpoint: number | null
}

export function TripMap({ plan, selectedId, onSelectRoute, heatmap, showHeatmap, hour, activeCheckpoint }: Props) {
  const container = useRef<HTMLDivElement>(null)
  const mapRef = useRef<MlMap | null>(null)
  const truckRef = useRef<maplibregl.Marker | null>(null)
  const popupRef = useRef<maplibregl.Popup | null>(null)
  const planRef = useRef(plan)
  const [ready, setReady] = useState(false)

  // Map event handlers are bound once; refs give them the latest props.
  const onSelectRouteRef = useRef(onSelectRoute)
  useEffect(() => {
    planRef.current = plan
    onSelectRouteRef.current = onSelectRoute
  })

  // 1. Create the map once.
  useEffect(() => {
    const map = new maplibregl.Map({
      container: container.current!,
      style: STYLE_URL,
      ...US_VIEW,
      attributionControl: { compact: true },
      dragRotate: false,
      pitchWithRotate: false,
    })
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
    map.touchZoomRotate.disableRotation()
    popupRef.current = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 10, maxWidth: '280px' })

    // If the basemap can't be fetched, fall back to a plain background so routes,
    // checkpoints and the weather layer still work.
    let styleLoaded = false
    map.on('error', (e) => {
      if (!styleLoaded && !map.isStyleLoaded()) {
        console.warn('Basemap unavailable, using plain background', e.error)
        styleLoaded = true
        map.setStyle(FALLBACK_STYLE)
      }
    })
    map.once('style.load', () => {
      styleLoaded = true
      addLayers(map)
      setReady(true)
    })

    map.on('click', 'route-hit', (e) => {
      const id = e.features?.[0]?.properties?.routeId
      if (id) onSelectRouteRef.current(id)
    })
    for (const layer of ['route-hit', 'checkpoints']) {
      map.on('mouseenter', layer, () => (map.getCanvas().style.cursor = 'pointer'))
      map.on('mouseleave', layer, () => (map.getCanvas().style.cursor = ''))
    }
    map.on('mousemove', 'checkpoints', (e) => {
      const f = e.features?.[0]
      const current = planRef.current
      if (!f || !current) return
      const route = current.routes.find((r) => r.id === f.properties.routeId)
      const cp = route?.checkpoints[f.properties.index]
      if (!route || !cp) return
      popupRef.current!.setLngLat([cp.lon, cp.lat]).setDOMContent(checkpointPopup(route, cp, current.departure)).addTo(map)
    })
    map.on('mouseleave', 'checkpoints', () => popupRef.current?.remove())

    mapRef.current = map
    return () => {
      map.remove()
      mapRef.current = null
    }
  }, [])

  // 2. Routes and checkpoints; frame the trip when a new plan arrives.
  useEffect(() => {
    const map = mapRef.current
    if (!ready || !map) return
    source(map, 'routes').setData(plan && selectedId ? routeLines(plan, selectedId) : EMPTY)
    source(map, 'checkpoints').setData(plan && selectedId ? checkpointPoints(plan, selectedId) : EMPTY)
  }, [ready, plan, selectedId])

  useEffect(() => {
    const map = mapRef.current
    if (!ready || !map || !plan) return
    const [w, s, e, n] = plan.bounds
    map.fitBounds([[w, s], [e, n]], { padding: { top: 48, bottom: 120, left: 48, right: 48 }, duration: 700 })
  }, [ready, plan])

  // 3. Heatmap data and a radius that tracks the grid spacing at every zoom.
  useEffect(() => {
    const map = mapRef.current
    if (!ready || !map) return
    source(map, 'heatmap').setData(heatmap ? heatmapPoints(heatmap) : EMPTY)
    if (heatmap) {
      const cellPxAtZ0 = (heatmap.cell_deg[1] / 360) * 512
      map.setPaintProperty('heatmap', 'heatmap-radius', [
        'interpolate', ['exponential', 2], ['zoom'],
        0, cellPxAtZ0 * RADIUS_PER_CELL,
        16, cellPxAtZ0 * RADIUS_PER_CELL * 2 ** 16,
      ])
    }
  }, [ready, heatmap])

  useEffect(() => {
    const map = mapRef.current
    if (!ready || !map) return
    map.setLayoutProperty('heatmap', 'visibility', showHeatmap ? 'visible' : 'none')
  }, [ready, showHeatmap])

  // 4. Time scrubbing: cross-fade between the two neighbouring hourly frames on
  //    the GPU, and move the truck along the selected route's own timeline.
  useEffect(() => {
    const map = mapRef.current
    if (!ready || !map) return
    // Heatmap frames start on the hour; the slider counts from the exact departure minute.
    const offset = heatmap && plan ? (Date.parse(plan.departure) - Date.parse(heatmap.start)) / 3_600_000 : 0
    const frameHour = Math.min(hour + offset, 48)
    const h0 = Math.floor(frameHour)
    const h1 = Math.min(h0 + 1, 48)
    const f = frameHour - h0
    map.setPaintProperty('heatmap', 'heatmap-weight', [
      '/', ['+', ['*', ['get', `h${h0}`], 1 - f], ['*', ['get', `h${h1}`], f]], 4,
    ])

    const route = plan?.routes.find((r) => r.id === selectedId)
    if (!route) {
      truckRef.current?.remove()
      truckRef.current = null
      return
    }
    const position = positionAt(route, hour * 3600)
    if (!truckRef.current) {
      const el = document.createElement('div')
      el.className = 'truck-marker'
      el.setAttribute('aria-hidden', 'true')
      truckRef.current = new maplibregl.Marker({ element: el }).setLngLat(position).addTo(map)
    } else {
      truckRef.current.setLngLat(position)
    }
  }, [ready, hour, plan, selectedId, heatmap])

  // 5. Highlight the checkpoint hovered in the side panel.
  useEffect(() => {
    const map = mapRef.current
    if (!ready || !map || !plan || !selectedId || activeCheckpoint === null) return
    const id = hashId(selectedId, activeCheckpoint)
    map.setFeatureState({ source: 'checkpoints', id }, { active: true })
    const route = plan.routes.find((r) => r.id === selectedId)!
    const cp = route.checkpoints[activeCheckpoint]
    popupRef.current!.setLngLat([cp.lon, cp.lat]).setDOMContent(checkpointPopup(route, cp, plan.departure)).addTo(map)
    return () => {
      map.setFeatureState({ source: 'checkpoints', id }, { active: false })
      popupRef.current?.remove()
    }
  }, [ready, plan, selectedId, activeCheckpoint])

  return <div ref={container} className="trip-map" role="region" aria-label="Route map" />
}

function source(map: MlMap, id: string) {
  return map.getSource(id) as GeoJSONSource
}

function addLayers(map: MlMap) {
  // Draw our data beneath the basemap's place labels so city names stay legible.
  const firstSymbol = map.getStyle().layers.find((l) => l.type === 'symbol')?.id

  for (const id of ['heatmap', 'routes', 'checkpoints']) map.addSource(id, { type: 'geojson', data: EMPTY })

  map.addLayer(
    {
      id: 'heatmap',
      type: 'heatmap',
      source: 'heatmap',
      paint: {
        'heatmap-weight': ['/', ['get', 'h0'], 4],
        'heatmap-intensity': HEATMAP_INTENSITY,
        'heatmap-color': HEATMAP_COLOR,
        'heatmap-opacity': 0.55,
      },
    },
    firstSymbol,
  )

  const selected: ExpressionSpecification = ['boolean', ['get', 'selected'], false]
  map.addLayer(
    {
      id: 'route-casing',
      type: 'line',
      source: 'routes',
      layout: { 'line-join': 'round', 'line-cap': 'round' },
      paint: { 'line-color': '#ffffff', 'line-width': ['case', selected, 9, 6], 'line-opacity': 0.95 },
    },
    firstSymbol,
  )
  map.addLayer(
    {
      id: 'route-line',
      type: 'line',
      source: 'routes',
      layout: { 'line-join': 'round', 'line-cap': 'round' },
      paint: {
        'line-color': ['get', 'color'],
        'line-width': ['case', selected, 5, 3],
        'line-opacity': ['case', selected, 1, 0.75],
      },
    },
    firstSymbol,
  )
  // Wide invisible line so routes are easy to click.
  map.addLayer({
    id: 'route-hit',
    type: 'line',
    source: 'routes',
    filter: ['!', selected],
    paint: { 'line-color': '#000', 'line-width': 16, 'line-opacity': 0 },
  })
  map.addLayer({
    id: 'checkpoints',
    type: 'circle',
    source: 'checkpoints',
    paint: {
      'circle-color': ['get', 'color'],
      'circle-radius': [
        'case',
        ['boolean', ['feature-state', 'active'], false], 9,
        selected, 5.5,
        3,
      ],
      'circle-stroke-color': '#ffffff',
      'circle-stroke-width': ['case', selected, 2, 1],
      'circle-opacity': ['case', selected, 1, 0.7],
    },
  })
}
