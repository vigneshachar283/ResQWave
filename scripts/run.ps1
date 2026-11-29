#!/usr/bin/env pwsh
# ResQWave one-command start (working v1; OSRM optional -> haversine fallback).
$ErrorActionPreference = "Stop"

docker context use default
docker compose pull
docker compose up -d postgres redis backend frontend

# wait for DB
do { Start-Sleep -Seconds 2; $ready = docker compose exec -T postgres pg_isready -U resqwave -d resqwave 2>$null } until ($ready -match "accepting connections")

# seed sample data (idempotent upsert)
$repoRoot = Split-Path -Parent $PSScriptRoot
$py = Join-Path $repoRoot ".venv\Scripts\python.exe"
if (Test-Path $py) {
    $env:DATABASE_URL = "postgresql+asyncpg://resqwave:resqwave@localhost:5432/resqwave"
    & $py -m app.seed
} else {
    Write-Host "No .venv found; create it: python -m venv .venv; .venv\Scripts\pip install -e '.[test]'"
}

Write-Host "Backend  -> http://localhost:8000  (docs /docs, health /health)"
Write-Host "Dashboard-> http://localhost:5173"
Write-Host "OSRM off -> haversine fallback. Real roads: docker compose --profile osrm up -d"
