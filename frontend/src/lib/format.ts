const timeFmt = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit', timeZoneName: 'short' })
const dayTimeFmt = new Intl.DateTimeFormat(undefined, {
  weekday: 'short',
  hour: 'numeric',
  minute: '2-digit',
  timeZoneName: 'short',
})

export function formatDuration(seconds: number): string {
  const totalMin = Math.round(seconds / 60)
  const h = Math.floor(totalMin / 60)
  const m = totalMin % 60
  if (h === 0) return `${m} min`
  return m === 0 ? `${h} h` : `${h} h ${m} min`
}

export const formatMiles = (mi: number) => `${Math.round(mi).toLocaleString()} mi`

/** Times show the weekday only when the trip crosses midnight from the departure day. */
export function formatEta(iso: string, departureIso?: string): string {
  const d = new Date(iso)
  if (departureIso && new Date(departureIso).toDateString() === d.toDateString()) return timeFmt.format(d)
  return dayTimeFmt.format(d)
}

export const formatLoad = (lb: number) => `${lb.toLocaleString()} lb`

/** Value for <input type="datetime-local"> in the browser's own timezone. */
export function toLocalInputValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

export function nextQuarterHour(from = new Date()): Date {
  const d = new Date(from)
  d.setSeconds(0, 0)
  d.setMinutes(Math.ceil((d.getMinutes() + 1) / 15) * 15)
  return d
}
