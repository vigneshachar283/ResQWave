# OSRM data

Self-hosted routing needs an OpenStreetMap extract + built graph.

1. Download a region `.osm.pbf` (e.g. from https://download.geofabrik.de) into `osrm/data/`.
2. Build the graph with the ambulance profile:

```bash
docker run --rm -v "$PWD/osrm/data:/data" -v "$PWD/osrm/profiles:/profiles" \
  ghcr.io/project-osrm/osrm-backend \
  osrm-extract -p /profiles/ambulance.lua /data/region.osm.pbf

docker run --rm -v "$PWD/osrm/data:/data" ghcr.io/project-osrm/osrm-backend osrm-partition /data/region.osrm
docker run --rm -v "$PWD/osrm/data:/data" ghcr.io/project-osrm/osrm-backend osrm-customize /data/region.osrm
```

3. `docker compose up osrm` (or full stack). OSRM listens on `:5000`.

The `docker-compose.yml` includes an `osrm-init` service that runs these steps automatically if `osrm/data/region.osm.pbf` exists.

`ambulance.lua` is a **scaffold** profile; validate emergency-vehicle access + turn restrictions for your jurisdiction.
