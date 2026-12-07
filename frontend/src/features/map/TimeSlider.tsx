import { useEffect, useRef, useState } from 'react'

import { formatEta } from '../../lib/format'
import type { RouteOption } from '../../types/trip'

export const MAX_HOUR = 48
const HOURS_PER_SECOND = 2.5

interface Props {
  hour: number
  onChange: (hour: number) => void
  departure: string
  route: RouteOption | null
  heatmapState: 'loading' | 'ready' | 'error' | 'off'
}

export function TimeSlider({ hour, onChange, departure, route, heatmapState }: Props) {
  const [playing, setPlaying] = useState(false)
  const hourRef = useRef(hour)
  useEffect(() => {
    hourRef.current = hour
  }, [hour])

  // Playback advances in real time on animation frames; the map cross-fades
  // between hourly frames so motion stays continuous rather than stepping.
  useEffect(() => {
    if (!playing) return
    let raf = 0
    let last = performance.now()
    const tick = (now: number) => {
      const next = hourRef.current + ((now - last) / 1000) * HOURS_PER_SECOND
      last = now
      if (next >= MAX_HOUR) {
        onChange(MAX_HOUR)
        setPlaying(false)
        return
      }
      onChange(next)
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [playing, onChange])

  const togglePlay = () => {
    if (!playing && hour >= MAX_HOUR) onChange(0)
    setPlaying((p) => !p)
  }

  const at = new Date(Date.parse(departure) + hour * 3_600_000).toISOString()

  return (
    <div className="time-slider">
      <button
        type="button"
        className="time-slider__play"
        onClick={togglePlay}
        aria-label={playing ? 'Pause forecast playback' : 'Play forecast'}
      >
        {playing ? (
          <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M4 3h3v10H4zM9 3h3v10H9z" fill="currentColor" /></svg>
        ) : (
          <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M4 2.5v11l9-5.5z" fill="currentColor" /></svg>
        )}
      </button>

      <div className="time-slider__track">
        <div className="time-slider__labels">
          <span className="time-slider__now">
            <strong>+{Math.floor(hour)}h</strong> {formatEta(at, departure)}
          </span>
          <span className="time-slider__truck">{truckStatus(route, hour)}</span>
        </div>
        <input
          type="range"
          min={0}
          max={MAX_HOUR}
          step={0.25}
          value={hour}
          onChange={(e) => {
            setPlaying(false)
            onChange(Number(e.target.value))
          }}
          aria-label="Hours after departure"
          aria-valuetext={`${Math.floor(hour)} hours after departure, ${formatEta(at, departure)}`}
        />
        <div className="time-slider__ticks" aria-hidden="true">
          {[0, 12, 24, 36, 48].map((h) => (
            <span key={h}>{h}h</span>
          ))}
        </div>
      </div>

      <span className={`time-slider__status is-${heatmapState}`}>
        {heatmapState === 'loading' && 'Loading forecast…'}
        {heatmapState === 'error' && 'Heatmap unavailable'}
      </span>
    </div>
  )
}

function truckStatus(route: RouteOption | null, hour: number): string {
  if (!route) return ''
  const seconds = hour * 3600
  if (seconds >= route.duration_s) return `${route.name}: arrived`
  const cps = route.checkpoints
  const elapsed = (iso: string) => (Date.parse(iso) - Date.parse(cps[0].eta)) / 1000
  let i = 0
  while (i < cps.length - 2 && elapsed(cps[i + 1].eta) < seconds) i++
  const t0 = elapsed(cps[i].eta)
  const t1 = elapsed(cps[i + 1].eta)
  const mile = cps[i].mile + ((cps[i + 1].mile - cps[i].mile) * (seconds - t0)) / Math.max(t1 - t0, 1)
  return `${route.name}: truck at mile ${Math.round(mile)}`
}
