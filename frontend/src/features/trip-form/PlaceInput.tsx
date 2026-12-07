import { useEffect, useId, useRef, useState } from 'react'

import { api } from '../../services/api'
import type { Place } from '../../types/trip'

interface Props {
  label: string
  value: Place
  onChange: (place: Place) => void
  placeholder?: string
}

const DEBOUNCE_MS = 250

/**
 * Text input with place suggestions (ARIA combobox pattern).
 * Picking a suggestion stores its coordinates; free text is geocoded server-side.
 */
export function PlaceInput({ label, value, onChange, placeholder }: Props) {
  const id = useId()
  const listId = `${id}-list`
  const [suggestions, setSuggestions] = useState<Required<Place>[]>([])
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)
  const picked = useRef(false)

  const query = value.label.trim()
  useEffect(() => {
    if (picked.current || query.length < 3) {
      picked.current = false
      setSuggestions([])
      return
    }
    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      api
        .geocode(query, controller.signal)
        .then((results) => {
          setSuggestions(results)
          setActive(-1)
          setOpen(results.length > 0)
        })
        .catch(() => setSuggestions([]))
    }, DEBOUNCE_MS)
    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [query])

  const choose = (place: Required<Place>) => {
    picked.current = true
    onChange(place)
    setOpen(false)
  }

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (!open || suggestions.length === 0) return
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setActive((i) => (i + 1) % suggestions.length)
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setActive((i) => (i <= 0 ? suggestions.length - 1 : i - 1))
    } else if (e.key === 'Enter' && active >= 0) {
      e.preventDefault()
      choose(suggestions[active])
    } else if (e.key === 'Escape') {
      setOpen(false)
    }
  }

  return (
    <div className="field place-input">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        type="text"
        role="combobox"
        aria-expanded={open}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={active >= 0 ? `${listId}-${active}` : undefined}
        autoComplete="off"
        required
        placeholder={placeholder}
        value={value.label}
        onChange={(e) => onChange({ label: e.target.value })}
        onKeyDown={onKeyDown}
        onFocus={() => suggestions.length > 0 && setOpen(true)}
        onBlur={() => window.setTimeout(() => setOpen(false), 120)}
      />
      {open && (
        <ul id={listId} role="listbox" className="suggestions">
          {suggestions.map((s, i) => (
            <li
              key={`${s.label}-${i}`}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => {
                e.preventDefault()
                choose(s)
              }}
            >
              {s.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
