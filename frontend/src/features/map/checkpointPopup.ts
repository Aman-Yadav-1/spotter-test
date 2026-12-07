import { riskColor, riskLabel } from '../../constants/risk'
import { formatEta } from '../../lib/format'
import type { Checkpoint, RouteOption } from '../../types/trip'
import { driverText, weatherLine } from '../routes/checkpointText'

/** Built with DOM APIs (not innerHTML) so place names can never inject markup. */
export function checkpointPopup(route: RouteOption, cp: Checkpoint, departure: string): HTMLElement {
  const root = el('div', 'cp-popup')
  const head = el('div', 'cp-popup__head')
  const dot = el('span', 'cp-popup__dot')
  dot.style.background = riskColor(cp.risk)
  head.append(dot, el('strong', '', riskLabel(cp.risk)), el('span', 'cp-popup__meta', `${route.name} · mile ${Math.round(cp.mile)}`))
  root.append(
    head,
    el('div', 'cp-popup__eta', `ETA ${formatEta(cp.eta, departure)}`),
    el('div', 'cp-popup__wx', weatherLine(cp)),
  )
  if (cp.reasons.length) root.append(el('div', 'cp-popup__why', `Driven by ${driverText(cp)}`))
  return root
}

function el(tag: string, className: string, text?: string) {
  const node = document.createElement(tag)
  if (className) node.className = className
  if (text !== undefined) node.textContent = text
  return node
}
