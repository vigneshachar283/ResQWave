"""Simulator entry point: `python -m app.sim [--base-url ...]`.

Drives a fake ambulance along a small synthetic route, posting GPS telemetry to
the ingest API, and toggles a few simulated traffic signals. Useful for the
dashboard + green-wave demo without real GPS or hardware.
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone

import httpx

# synthetic corridor near RR Nagar, Bangalore (lat, lon); matches seed data
ROUTE = [
    (12.9100, 77.5200),  # RR Nagar center
    (12.9050, 77.5150),
    (12.9000, 77.5100),
    (12.8960, 77.5060),
    (12.8950, 77.5000),  # toward Kengeri / RRMCH (Mysore Road)
]

SIGNALS = [
    {"id": "sig-1", "lat": 12.9050, "lon": 77.5150},
    {"id": "sig-2", "lat": 12.9000, "lon": 77.5100},
    {"id": "sig-3", "lat": 12.8960, "lon": 77.5060},
    {"id": "sig-4", "lat": 12.8950, "lon": 77.5000},
]


def _interp(a: tuple[float, float], b: tuple[float, float], t: float) -> tuple[float, float]:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


async def run(base_url: str, ambulance_id: str, interval_s: float, loops: int) -> None:
    async with httpx.AsyncClient(base_url=base_url, timeout=30.0) as client:
        for n in range(loops):
            for i in range(len(ROUTE) - 1):
                for t in (0.0, 0.5):
                    lat, lon = _interp(ROUTE[i], ROUTE[i + 1], t)
                    await client.post(
                        "/api/v1/telemetry",
                        json={
                            "ambulance_id": ambulance_id,
                            "ts": datetime.now(timezone.utc).isoformat(),
                            "lat": lat,
                            "lon": lon,
                            "speed_mps": 11.0,
                        },
                    )
                    await asyncio.sleep(interval_s)
            # nudge a signal phase for visibility
            sig = SIGNALS[n % len(SIGNALS)]
            await client.post(f"/api/v1/signals/{sig['id']}/status", json={"phase_state": "GREEN", "seconds_to_change": 5})
    print("simulation complete")


def main() -> None:
    p = argparse.ArgumentParser(prog="app.sim")
    p.add_argument("--base-url", default="http://localhost:8000")
    p.add_argument("--ambulance-id", default="AMB-01")
    p.add_argument("--interval", type=float, default=0.5)
    p.add_argument("--loops", type=int, default=1)
    args = p.parse_args()
    asyncio.run(run(args.base_url, args.ambulance_id, args.interval, args.loops))


if __name__ == "__main__":
    main()
