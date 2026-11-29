#!/usr/bin/env sh
# ResQWave one-command start (working v1; OSRM optional -> haversine fallback).
set -e

docker context use default
docker compose pull
docker compose up -d postgres redis backend frontend

# wait for DB
until docker compose exec -T postgres pg_isready -U resqwave -d resqwave 2>/dev/null | grep -q "accepting connections"; do
  sleep 2
done

if [ -x "./.venv/bin/python" ]; then
  DATABASE_URL="postgresql+asyncpg://resqwave:resqwave@localhost:5432/resqwave" ./.venv/bin/python -m app.seed
else
  echo "No .venv found; create it: python -m venv .venv && .venv/bin/pip install -e '.[test]'"
fi

echo "Backend  -> http://localhost:8000  (docs /docs, health /health)"
echo "Dashboard-> http://localhost:5173"
echo "OSRM off -> haversine fallback. Real roads: docker compose --profile osrm up -d"
