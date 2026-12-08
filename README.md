# Headwind — weather-safe truck routing

Headwind helps a truck driver pick the safest route. Enter an origin, a destination, a departure time and a load weight. It finds up to three truck routes, checks the forecast at checkpoints along each one **for the hour the truck will actually be there**, rates the risk against the load, and recommends a route.

- **Backend:** Django + Django REST Framework. The app is stateless, so there is no database.
- **Frontend:** React + TypeScript (Vite), with MapLibre GL for the map.
- **APIs:** [OpenRouteService](https://openrouteservice.org) for truck routing and geocoding (served from `api.heigit.org`, since `api.openrouteservice.org` was retired in November 2026), and [Open-Meteo](https://open-meteo.com) for hourly forecasts.

## What it does

| Requirement | How it's handled |
|---|---|
| 3 route options | Uses ORS's `driving-hgv` profile with the truck's gross weight as a restriction. ORS only returns alternatives for trips under 100 km, so longer trips get detours forced through via points either side of the direct line. When a via point lands off the main road, the out-and-back trip to reach it is cut from the route. Near-duplicates and routes that are too slow are dropped (see [`route_options.py`](backend/trips/services/route_options.py)). |
| Sample every 10 / 25 / 50 mi | Spacing is chosen from trip length: up to 150 mi → 10, up to 600 mi → 25, longer → 50. All three routes use the same spacing so their mileage totals are comparable. |
| Weather at the ETA | Each checkpoint's ETA comes from the routing engine's own per-step durations, spread over the route geometry. ETAs therefore reflect slow city streets and fast interstate stretches, not one average speed. The nearest forecast hour is used. |
| Risk rules | Implemented and tested in [`risk.py`](backend/trips/domain/risk.py) (wind, rain, snow, plus the load rules). |
| Recommendation | Ranks routes in strict priority order (details below) in [`recommend.py`](backend/trips/domain/recommend.py). The UI explains which criterion decided it. |
| Map | Shows all routes. The selected route is coloured by risk, stretch by stretch, and checkpoints show ETA, weather and what drove the risk. A truck marker follows the route timeline. |
| Heatmap with 0–48 h slider | The API returns all 49 hourly frames in one response. The slider crossfades between neighbouring hours on the GPU, so scrubbing and playback never wait on the network. |

## Risk and recommendation logic

### Classifying one checkpoint

The worst of the three conditions sets the checkpoint's level:

| Level | Wind (sustained) | Rain | Snow |
|---|---|---|---|
| Low | < 25 mph | < 0.10 in/hr | < 0.5 in/hr |
| Moderate | 25–34 | 0.10–0.25 | 0.5–1.0 |
| High | 35–44 | 0.25–0.50 | 1.0–2.0 |
| Severe | 45–54 | 0.50–1.00 | 2.0–3.0 |
| No Travel | ≥ 55 | > 1.00 | > 3.0 |

**Load rules** (wind only; they can only raise a level):
- ≥ 55 mph → No Travel for any load
- 45–54 mph with a load over 30,000 lb → No Travel
- 35–44 mph with a load over 40,000 lb → Severe

**How shared boundaries are handled.** The spec table lists some values in two bands. Lower bounds are inclusive, so 0.25 in/hr of rain is High and 45 mph is Severe. The No Travel thresholds for rain and snow say "greater than", so 1.00 in/hr of rain is still Severe. Every boundary has a unit test.

### Ranking routes

Each checkpoint stands for the road within half an interval either side of it, so checkpoint mileage adds up exactly to the route length. Routes are then ranked in this order:

0. **Fewest No Travel miles.** The spec doesn't list this. No Travel is worse than Severe, though, so a route that crosses it must never win on a technicality.
1. Fewest Severe miles
2. Fewest High miles
3. Lowest average risk (mile-weighted, Low = 0 … No Travel = 4)
4. Shortest travel time

Mileage is compared to 0.1 mi, so floating-point noise never decides a tie. If even the best route crosses No Travel weather, the UI suggests leaving later.

### Assumptions

- **Gross weight for routing** is the cargo weight plus 35,000 lb of typical tractor-trailer tare. The risk rules use the load weight exactly as entered.
- **Wind** means sustained 10 m wind speed. Gusts are shown but not scored, because the spec's thresholds describe sustained wind.
- **Rain** is Open-Meteo `rain` + `showers`. **Snow** is `snowfall`. Both are hourly totals, which is the same thing as an in/hr rate. Units are converted explicitly in [`weather.py`](backend/trips/services/weather.py).
- **ETAs** don't include rest breaks or hours-of-service stops.
- **Forecast range:** Open-Meteo covers about 16 days. A checkpoint past that horizon is marked *no forecast* and counted as unknown, never as Low.

## Architecture

```
backend/
  config/                 settings (12-factor, env-driven), URLs
  trips/
    domain/               pure Python, no Django, no I/O ← the logic under test
      risk.py             thresholds, load rules, assess()
      route.py            Route timeline, checkpoint placement, spacing
      recommend.py        scoring + ranking + explanation
    services/             third-party APIs
      ors.py              geocoding, HGV directions, response → Route
      route_options.py    3 distinct options (native alternatives or via points)
      weather.py          batched, grid-snapped, cached Open-Meteo client
      fakes.py            deterministic stand-ins (tests + offline demo)
    planner.py            orchestration: routes → checkpoints → weather → risk → rank
    views.py / serializers.py   thin HTTP layer with validation
  tests/                  rule boundaries, ranking, parsing, API
frontend/src/
  features/trip-form/     form + accessible place autocomplete
  features/routes/        verdict, route cards, risk bars, checkpoint timeline
  features/map/           MapLibre map, GeoJSON builders, time slider, legend
  hooks/ services/ types/ constants/ lib/ styles/
```

**Design choices**
- **Domain logic is pure and table-driven.** It is the 40% that matters most, so it has no framework dependencies and is tested at every boundary.
- **External APIs sit behind small clients** with caching (routes 15 min, weather 30 min, geocoding 24 h). Checkpoints are snapped to a 0.1° grid, so nearby points share one weather lookup. Weather requests are batched at 100 locations per call.
- **The heatmap uses MapLibre's native `heatmap` layer**, calibrated so that density maps back onto risk level: the kernel radius tracks the grid spacing at every zoom and the intensity is normalised (derivation in `TripMap.tsx`). Low-risk areas stay clear, so only hazards are painted.
- **The risk palette is an ordinal ramp** whose lightness falls steadily from Low to No Travel. It was checked for colour-vision deficiency, and every colour on screen appears next to its level name.
- **One deployable unit.** Django serves the built React app through WhiteNoise, so production needs one service and no CORS.

## API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/geocode?q=denver` | Place suggestions |
| `POST` | `/api/plan` | `{origin, destination, departure, load_lb}` → routes, checkpoints, ranking |
| `GET` | `/api/heatmap?bbox=…&start=…&load_lb=…` | 49 hourly risk frames over the corridor |
| `GET` | `/api/health` | Health check |

`origin` and `destination` accept `{label, lat, lon}` from autocomplete, or `{label}` alone, which is geocoded on the server. Validation errors return 400. "No route found" or an unknown place returns 422, and upstream outages return 502/503 with a readable `detail`.

## Running locally

Requires Python 3.12+ and Node 20+.

```bash
# Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
export DJANGO_DEBUG=1 ORS_API_KEY=your-key      # or MOCK_UPSTREAMS=1 to run offline
python manage.py runserver

# Frontend (second terminal)
cd frontend
npm install
npm run dev            # http://localhost:5173 (proxies /api to :8000)
```

`MOCK_UPSTREAMS=1` swaps both APIs for deterministic fakes: three arcs between your stops and a drifting storm. Use it to try the app without a key or network access. The UI says clearly when it's showing demo data.

### Tests

```bash
cd backend && pytest          # risk rules, ranking, parsing, API
cd frontend && npm test       # map geometry helpers
cd frontend && npm run lint && npm run build
```

## Deploying

The repository includes a `Dockerfile` that builds the frontend and serves it from Django with gunicorn, and a `render.yaml` blueprint.

1. On Render: **New → Blueprint**, then pick this repository.
2. Set `ORS_API_KEY`. `DJANGO_SECRET_KEY` is generated for you.

The same image runs on any Docker host. Set `ORS_API_KEY`, `DJANGO_SECRET_KEY` and `DJANGO_ALLOWED_HOSTS`.

## Known limitations / next steps

- ETAs ignore mandatory rest breaks. Modelling hours-of-service would shift late checkpoints later.
- Forecasts are point samples at about 7 mi resolution. A narrow squall line between checkpoints can be missed on long trips with 50 mi spacing.
- The in-memory cache is per process. With several instances, a shared cache such as Redis would save upstream calls.
- Open-Meteo's free tier is for non-commercial use. A commercial deployment would switch to their paid endpoint and API key, a small change in `weather.py`.
