import { useCallback, useState } from 'react'

import { MapLegend } from './features/map/MapLegend'
import { TimeSlider } from './features/map/TimeSlider'
import { TripMap } from './features/map/TripMap'
import { RoutePanel } from './features/routes/RoutePanel'
import { TripForm } from './features/trip-form/TripForm'
import { useHeatmap, useTripPlan } from './hooks/useTripPlan'
import './App.css'

export default function App() {
  const { status, plan, error, submit } = useTripPlan()
  const { heatmap, loading: heatmapLoading, error: heatmapError } = useHeatmap(plan)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [hour, setHour] = useState(0)
  const [showHeatmap, setShowHeatmap] = useState(true)
  const [activeCheckpoint, setActiveCheckpoint] = useState<number | null>(null)

  // A new plan selects its recommended route and rewinds the clock. Adjusting
  // state during render (rather than in an effect) avoids a flash of stale UI.
  const [shownPlan, setShownPlan] = useState(plan)
  if (plan !== shownPlan) {
    setShownPlan(plan)
    setSelectedId(plan?.recommended_route_id ?? null)
    setHour(0)
    setActiveCheckpoint(null)
  }

  const selectRoute = useCallback((id: string) => {
    setSelectedId(id)
    setActiveCheckpoint(null)
  }, [])

  const selectedRoute = plan?.routes.find((r) => r.id === selectedId) ?? null
  const heatmapState = !showHeatmap ? 'off' : heatmapLoading ? 'loading' : heatmapError ? 'error' : 'ready'

  return (
    <div className="app">
      <aside className="panel">
        <header className="brand">
          <span className="brand__mark" aria-hidden="true" />
          <div>
            <h1>Headwind</h1>
            <p>Weather-safe truck routing</p>
          </div>
        </header>

        <TripForm loading={status === 'loading'} onSubmit={submit} />

        {status === 'error' && error && (
          <p className="notice notice--error" role="alert">
            {error}
          </p>
        )}

        {plan?.demo_data && status !== 'loading' && (
          <p className="notice notice--demo">Demo mode: routes and weather below are simulated, not live forecasts.</p>
        )}

        {status === 'loading' && <PanelSkeleton />}

        {plan && status !== 'loading' && selectedId && (
          <RoutePanel
            plan={plan}
            selectedId={selectedId}
            onSelect={selectRoute}
            activeCheckpoint={activeCheckpoint}
            onCheckpointHover={setActiveCheckpoint}
          />
        )}

        {status === 'idle' && <Intro />}
      </aside>

      <main className="map-area">
        <TripMap
          plan={plan}
          selectedId={selectedId}
          onSelectRoute={selectRoute}
          heatmap={heatmap}
          showHeatmap={showHeatmap}
          hour={hour}
          activeCheckpoint={activeCheckpoint}
        />
        <MapLegend showHeatmap={showHeatmap} onToggleHeatmap={setShowHeatmap} />
        {plan && (
          <TimeSlider
            hour={hour}
            onChange={setHour}
            departure={plan.departure}
            route={selectedRoute}
            heatmapState={heatmapState}
          />
        )}
      </main>
    </div>
  )
}

function Intro() {
  return (
    <section className="intro">
      <h2>How it works</h2>
      <ol>
        <li>We find up to three truck routes between your stops.</li>
        <li>Along each, we check the forecast every 10–50 miles for the hour you'll actually be there.</li>
        <li>Wind, rain and snow are rated against your load, and the route with the fewest dangerous miles wins, with travel time breaking ties.</li>
      </ol>
    </section>
  )
}

function PanelSkeleton() {
  return (
    <div className="skeleton" aria-busy="true" aria-label="Loading routes">
      <span style={{ height: 72 }} />
      <span style={{ height: 96 }} />
      <span style={{ height: 96 }} />
      <span style={{ height: 96 }} />
    </div>
  )
}
