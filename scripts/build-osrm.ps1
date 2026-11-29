#!/usr/bin/env pwsh
# Build a small OSRM graph. Requires osrm/data/region.osm.pbf (small region, e.g. Bangalore-only).
$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$data = Join-Path $repoRoot "osrm\data"

if (-not (Test-Path (Join-Path $data "region.osm.pbf"))) {
    throw "Put a small region.osm.pbf in $data first (see osrm/README.md). NOT full Karnataka on a low-RAM box."
}
Remove-Item (Join-Path $data "region.osrm*") -Force -ErrorAction SilentlyContinue

docker compose --profile osrm up -d osrm
Write-Host "OSRM starting on http://localhost:5000 ..."
