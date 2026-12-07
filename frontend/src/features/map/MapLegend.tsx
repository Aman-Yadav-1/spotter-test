import { RISK_LEVELS, RISK_RULES } from '../../constants/risk'

interface Props {
  showHeatmap: boolean
  onToggleHeatmap: (show: boolean) => void
}

export function MapLegend({ showHeatmap, onToggleHeatmap }: Props) {
  return (
    <details className="map-legend">
      <summary>
        <span>Risk legend</span>
        <label className="switch" onClick={(e) => e.stopPropagation()}>
          <input type="checkbox" checked={showHeatmap} onChange={(e) => onToggleHeatmap(e.target.checked)} />
          <span>Weather layer</span>
        </label>
      </summary>
      <table>
        <thead>
          <tr>
            <th scope="col">Level</th>
            <th scope="col">Wind</th>
            <th scope="col">Rain</th>
            <th scope="col">Snow</th>
          </tr>
        </thead>
        <tbody>
          {RISK_LEVELS.map((r, i) => (
            <tr key={r.slug}>
              <th scope="row">
                <i style={{ background: r.color }} aria-hidden="true" />
                {r.label}
              </th>
              <td>{RISK_RULES.wind[i]}</td>
              <td>{RISK_RULES.rain[i]}</td>
              <td>{RISK_RULES.snow[i]}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p>
        Load rules: 45–54 mph with over 30,000 lb is No Travel; 35–44 mph with over 40,000 lb is Severe. The weather
        layer paints Moderate and above; clear areas are Low.
      </p>
    </details>
  )
}
