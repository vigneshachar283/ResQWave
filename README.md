# ResQWave

**Real-time ambulance dispatch & routing system.** Tracks an ambulance live, picks the fastest road-network route, recommends the best hospital, coordinates emergency traffic signals with a simulated green-wave, continuously recalculates, reassesses the hospital mid-journey, computes live ETA, and shows everything on a centralized dashboard.

> Status: **working v1 (demo).** Architecture in place; pure-logic cores (hospital scoring, ETA, green-wave, geometry, trip transitions) are real and unit-tested; **PostGIS seeding + hospital recommendation + telemetry + trip + ETA + live WebSocket dashboard verified end-to-end** on a local stack. **Runs out of the box WITHOUT OSRM (haversine fallback).** See "Honest limits" below.

## The eight objectives → where they live

| # | Objective | Implementation |
|---|---|---|
| 1 | Real-time ambulance tracking | `app/ingest` + `ambulances` + PostGIS + `AMBULANCE_UPDATE` events |
| 2 | Optimized route selection | `app/routing` + self-hosted **OSRM** (`car.lua`; `ambulance.lua` scaffold) + travel-time; **haversine fallback**; **OSRM optional** |
| 3 | Hospital recommendation | `app/hospitals` scoring: road-network ETA + bed availability + required facilities |
| 4 | Emergency traffic-signal coordination | `app/signals` upcoming-signal detection + **simulated green-wave** |
| 5 | Continuous route monitoring | `app/trips` monitoring loop + recalculation triggers |
| 6 | Mid-journey hospital reassessment | `app/trips` reassessment + hysteresis + `HOSPITAL_CHANGED` |
| 7 | ETA calculation | `app/eta` live ETA + `ETA_UPDATED` + confidence |
| 8 | Centralized dashboard | `app/realtime` WebSocket + `frontend/` React map UI + event log + persisted `events` history |

## Stack

- **Backend:** Python 3.11+ · FastAPI · Pydantic v2 · SQLAlchemy 2 async · **PostgreSQL + PostGIS** · Redis (optional) · `httpx`
- **Routing:** self-hosted **OSRM** + custom `osrm/profiles/ambulance.lua`, haversine fallback
- **Realtime:** WebSocket + in-process event bus (Redis pub/sub slot-in ready)
- **Frontend:** React + TypeScript + Vite + MapLibre GL JS
- **Simulation:** `app.sim` (fake GPS + simulated signal controllers)
- **Deploy:** Docker Compose

## Repo layout

```
backend/
  app/
    main.py            FastAPI app + lifespan + routers + CORS
    config.py          settings (env-driven)
    db/                SQLAlchemy base, async session, PostGIS models
    events/            event schemas + async event bus
    ingest/            telemetry + availability + signal ingest API
    routing/           OSRM client + RoutingService + haversine fallback
    hospitals/         scoring (pure) + service + router
    trips/             state machine + monitoring + reassessment + recalculation
    eta/               ETA engine (pure)
    signals/           upcoming-signal query + green-wave simulator (pure) + router
    realtime/          WebSocket gateway + fan-out
    sim/               demo simulator
  tests/               pure-logic unit tests (no DB / no network)
frontend/              React + TS + Vite dashboard skeleton
osrm/profiles/         custom OSRM ambulance routing profile
docker-compose.yml     postgis + redis + osrm + backend + frontend
```

## Shipped working v1 + honest limits

See [`docs/SHIPPED-V1.md`](docs/SHIPPED-V1.md). **Runs without OSRM (haversine fallback); OSRM optional for objective 2.** Verified end-to-end + 26 tests.

## Quickstart

### Option A — Docker Compose (full stack)

```bash
cp .env.example .env
docker compose up --build          # works WITHOUT OSRM; `seed` service auto-seeds once
# or one-shot: .\scripts\run.ps1  (Windows) / ./scripts/run.sh
# optional: python -m app.seed --clear-trips  # reset stale trip state
# real road routing (objective 2): put a SMALL region.osm.pbf in osrm/data, then:
docker compose --profile osrm up -d   # builds graph with OSRM car.lua; see osrm/README
```

- Backend API: http://localhost:8000  (docs at `/docs`, health at `/health`)
- Dashboard: http://localhost:5173
- OSRM: http://localhost:5000

### Option B — local Python (backend only)

```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -e ".[test]"

cp .env.example .env          # adjust DATABASE_URL / OSRM_URL for your services
uvicorn app.main:app --app-dir backend --reload
```

### Frontend (local)

```bash
cd frontend
npm install
npm run dev
```

### Run tests (pure logic; no DB/network needed)

```bash
pip install -e ".[test]"
pytest
```

### Run the simulator (against a running backend)

```bash
python -m app.sim --base-url http://localhost:8000
# with backend on PYTHONPATH=backend, or inside the container
```

## API (REST + WebSocket)

```
POST   /api/v1/telemetry                                  ambulance GPS ping
GET    /api/v1/ambulances                 GET /api/v1/ambulances/{id}

POST   /api/v1/trips                      GET  /api/v1/trips/{id}
POST   /api/v1/trips/{id}/reassess        force mid-journey hospital reassessment
POST   /api/v1/trips/{id}/recalculate     force route recalculation
GET    /api/v1/trips/{id}/route           GET /api/v1/trips/{id}/eta
GET    /api/v1/trips/{id}/signals         upcoming signals + green-wave status

GET    /api/v1/hospitals                  GET /api/v1/hospitals/{id}
GET    /api/v1/hospitals/recommend?lat&lon&require=...   ranked recommendation
PATCH  /api/v1/hospitals/{id}/availability

GET    /api/v1/route?from_lat&from_lon&to_lat&to_lon     OSRM route (fallback haversine)
POST   /api/v1/signals/{id}/status        signal controller update (simulated or real)

WS     /api/v1/ws                          live event stream
GET    /api/v1/events?type&trip_id&limit  persisted event history
GET    /health                             liveness
```

### Live events (`WS /api/v1/ws`)

`AMBULANCE_UPDATE` · `TRIP_STATE` · `ROUTE_UPDATED` · `ETA_UPDATED` · `HOSPITAL_CHANGED` · `SIGNAL_UPDATE` · `GREEN_WAVE_UPDATE`

## Rollout phases

1. Telemetry ingest + live map + tracking (1, 8)
2. OSRM routing + route display + ETA (2, 7)
3. Hospital recommendation (3)
4. Upcoming signals + simulated green-wave (4)
5. Continuous monitoring + recalculation (5)
6. Mid-journey reassessment (6)
7. Full dashboard + event log + simulation (8)

See the architecture notes in `docs/` (if present) or ask for the full design.
