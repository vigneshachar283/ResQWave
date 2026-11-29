# Contributing to ResQWave

## Setup

```powershell
git clone <repo>; cd <repo>
cp .env.example .env
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[test]"
# Docker Desktop running + `docker context use default`
```

## Run

```powershell
.\scripts\run.ps1            # or ./scripts/run.sh
# or: docker compose up --build
```

Backend `http://localhost:8000`, dashboard `http://localhost:5173`, WS `ws://localhost:8000/api/v1/ws`.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest      # pure logic; no DB/network
cd frontend; npm install; npm run build   # typecheck + build
```

## Optional real road routing (OSRM)

```powershell
# small region.osm.pbf (e.g. Bangalore-only) in osrm\data\ ; Docker mem ~5-6GB on 8GB
.\scripts\build-osrm.ps1                  # or: docker compose --profile osrm up -d
```

Without it, ResQWave uses a **haversine fallback**. Objective 2 "road-network" needs OSRM; everything else works.

## Data caveats

Seeded hospital/signal data in `backend/app/seed.py` is **illustrative**: real names/addresses, **approximate coordinates**, **placeholder beds/facilities**, **simulated signals**. Replace with live feeds; don't commit `.env`, `osrm/data`, venv, `node_modules`, or DB volumes.

## Branch + PR

Branch off `main`; open a PR; CI runs tests + build. **Do not push artifacts** (`osrm/data`, `region.osrm*`, `.env`, venv, `node_modules`, Docker volumes). No secrets.
