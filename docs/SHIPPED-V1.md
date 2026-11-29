# Shipped working v1 + honest limits

## Works end-to-end (verified)

- PostGIS + Redis; `POST /api/v1/telemetry`; live ambulance tracking
- **Hospital recommendation** (real seeded hospitals; road-time with OSRM + haversine fallback)
- **Trip** creation; **route** + **ETA**; **mid-journey reassessment** logic; **simulated green-wave**
- **Live MapLibre dashboard** (ambulance + route + hospitals + signals + ETA/hospital/green-wave panels + event log)
- `app.sim`; **26 unit tests**; reproducible `scripts/run.ps1` / `scripts/run.sh` / `scripts/build-osrm.ps1`
- **OSRM optional** (`docker compose --profile osrm up -d`); **`car.lua`**; app runs **without OSRM**

## Honest limits (not done in v1)

- **Objective 2 real road-network routing needs OSRM.** Without it, routing is **straight-line + travel-time estimate** (haversine fallback). A **small Bangalore extract + Docker memory (~5-6GB on 8GB)** is needed; full Karnataka OOMs. `ambulance.lua` is a scaffold; compose uses OSRM **`car.lua`**. OSRM is **optional**.
- **Green-wave is simulated**; seeded signals; needs signals on route (OSRM) to highlight. No real **NTCIP** controllers.
- **Seed data is illustrative**: real hospital names/addresses, **approximate coordinates**, **placeholder beds/facilities**; signals simulated. Not live data.
- **`events` append-only audit table persisted best-effort** (in-memory still works if DB unavailable); **`GET /api/v1/events`**; **no periodic scheduler** (objective 5 event-driven); **`create_all`** not **Alembic**; **no auth**; **not production-hardened**.
- **No ML training** (not required; ETA model optional later).
- **Tiny auto-seed**: compose `seed` service runs `python -m app.seed` once after backend is healthy; `python -m app.seed --clear-trips` clears `trips`.
