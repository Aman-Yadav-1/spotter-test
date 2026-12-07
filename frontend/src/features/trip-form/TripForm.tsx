import { useState } from 'react'

import { nextQuarterHour, toLocalInputValue } from '../../lib/format'
import type { Place, TripRequest } from '../../types/trip'
import { PlaceInput } from './PlaceInput'
import './TripForm.css'

interface Props {
  loading: boolean
  onSubmit: (req: TripRequest) => void
}

const MAX_DAYS_AHEAD = 14

export function TripForm({ loading, onSubmit }: Props) {
  const [origin, setOrigin] = useState<Place>({ label: '' })
  const [destination, setDestination] = useState<Place>({ label: '' })
  const [departure, setDeparture] = useState(() => toLocalInputValue(nextQuarterHour()))
  const [load, setLoad] = useState('42000')

  // Bounds for the date picker; the server re-validates on submit.
  const [{ minDeparture, maxDeparture }] = useState(() => {
    const now = new Date()
    return { minDeparture: now, maxDeparture: new Date(now.getTime() + MAX_DAYS_AHEAD * 86_400_000) }
  })

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    onSubmit({
      origin,
      destination,
      // datetime-local has no zone; `new Date` reads it as browser-local time.
      departure: new Date(departure).toISOString(),
      load_lb: Number(load),
    })
  }

  const swap = () => {
    setOrigin(destination)
    setDestination(origin)
  }

  return (
    <form className="trip-form" onSubmit={handleSubmit}>
      <div className="trip-form__places">
        <PlaceInput label="From" value={origin} onChange={setOrigin} placeholder="City or address" />
        <PlaceInput label="To" value={destination} onChange={setDestination} placeholder="City or address" />
        <button type="button" className="swap" onClick={swap} aria-label="Swap origin and destination">
          <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
            <path d="M5 2v11M5 13l-3-3M5 13l3-3M11 14V3M11 3l-3 3M11 3l3 3" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
      </div>

      <div className="trip-form__row">
        <div className="field">
          <label htmlFor="departure">Departure</label>
          <input
            id="departure"
            type="datetime-local"
            required
            value={departure}
            min={toLocalInputValue(minDeparture)}
            max={toLocalInputValue(maxDeparture)}
            onChange={(e) => setDeparture(e.target.value)}
          />
        </div>
        <div className="field field--load">
          <label htmlFor="load">Load weight</label>
          <div className="input-suffix">
            <input
              id="load"
              type="number"
              inputMode="numeric"
              required
              min={100}
              max={100000}
              step={100}
              value={load}
              onChange={(e) => setLoad(e.target.value)}
            />
            <span aria-hidden="true">lb</span>
          </div>
        </div>
      </div>

      <button type="submit" className="btn-primary" disabled={loading}>
        {loading ? 'Checking routes…' : 'Compare routes'}
      </button>
    </form>
  )
}
