"""Seed ResQWave with sample data for RR Nagar, Bangalore.

Run:  python -m app.seed            (needs DATABASE_URL -> a running PostGIS)
      python -m app.seed --dry-run  (print seed data, no DB)

=========================  HONESTY NOTE  =========================
* Hospital NAMES + ADDRESSES were found via public web search.
* COORDINATES are APPROXIMATE (good to ~100-300m). Verify against a real
  geocoder (or your GIS team) before any real use.
* available_beds / total_beds / icu_available / facilities are ILLUSTRATIVE
  PLACEHOLDERS. Live bed availability is NOT publicly available and changes
  constantly. Wire a real hospital feed (or PATCH /hospitals/{id}/availability)
  before relying on hospital recommendation. Required-facility tags are
  inferred from hospital type, not a verified capability list.
* Traffic-signal data is SIMULATED (objective 4 asks for a simulated
  green-wave demo), not real controller data. Wire NTCIP controllers later.
=================================================================
"""

from __future__ import annotations

import argparse
import asyncio

from sqlalchemy import delete

from app.db.models import Ambulance, Hospital, TrafficSignal, Trip, point_geom
from app.db.session import SessionLocal, init_db
from app.events.schemas import utcnow

# RR Nagar, Bangalore center (approx). Pincode 560098.
RR_NAGAR = (12.9100, 77.5200)

# Required-facility tag vocabulary used by hospital recommendation.
# (TRAUMA, ICU, EMERGENCY, CATH_LAB, STROKE, BURN, NICU, SURGERY, IMAGING,
#  DIALYSIS, TRANSPLANT, PAEDIATRIC, NEURO, ORTHO)

HOSPITALS: list[dict] = [
    {
        "id": "hosp-rrmch",
        "name": "RajaRajeswari Medical College & Hospital (RRMCH)",
        "address": "#202 Kambipura, Mysore Road, Bangalore 560074",
        "lat": 12.9055,
        "lon": 77.5035,  # approx
        "trauma_level": 1,
        "facilities": ["TRAUMA", "EMERGENCY", "ICU", "CATH_LAB", "STROKE", "BURN", "NICU", "SURGERY", "IMAGING", "PAEDIATRIC", "DIALYSIS"],
        "total_beds": 1000,   # placeholder
        "available_beds": 40,  # placeholder
        "icu_available": True,
    },
    {
        "id": "hosp-sparsh-rr",
        "name": "SS Sparsh Hospital RR Nagar (tertiary, transplant)",
        "address": "Rajarajeshwari Nagar, Mysore Road, Bangalore 560098",
        "lat": 12.9120,
        "lon": 77.5185,  # approx
        "trauma_level": 1,
        "facilities": ["TRAUMA", "EMERGENCY", "ICU", "SURGERY", "IMAGING", "TRANSPLANT", "DIALYSIS", "CATH_LAB"],
        "total_beds": 400,   # placeholder
        "available_beds": 25,  # placeholder
        "icu_available": True,
    },
    {
        "id": "hosp-rashtrotthana",
        "name": "Jayadev Memorial Rashtrotthana Hospital & Research Centre",
        "address": "RR Nagar, Bangalore 560098",
        "lat": 12.9095,
        "lon": 77.5235,  # approx
        "trauma_level": 2,
        "facilities": ["EMERGENCY", "ICU", "SURGERY", "IMAGING", "PAEDIATRIC", "DIALYSIS"],
        "total_beds": 162,   # from public listing
        "available_beds": 10,  # placeholder
        "icu_available": True,
    },
    {
        "id": "hosp-pathway",
        "name": "Pathway Hospital RR Nagar",
        "address": "1280 Uttarahalli-Kengeri Main Road, RR Nagar, Bangalore 560098",
        "lat": 12.9010,
        "lon": 77.5300,  # approx
        "trauma_level": 2,
        "facilities": ["EMERGENCY", "ICU", "SURGERY", "NEURO", "PAEDIATRIC", "ORTHO", "IMAGING"],
        "total_beds": 60,   # from public listing
        "available_beds": 8,  # placeholder
        "icu_available": True,
    },
    {
        "id": "hosp-atreum",
        "name": "Atreum Hospitals RR Nagar",
        "address": "RR Nagar, Bangalore",
        "lat": 12.9140,
        "lon": 77.5210,  # approx
        "trauma_level": 3,
        "facilities": ["EMERGENCY", "SURGERY", "IMAGING", "PAEDIATRIC"],
        "total_beds": 100,   # placeholder
        "available_beds": 12,  # placeholder
        "icu_available": False,
    },
    {
        "id": "hosp-miracle",
        "name": "MiracleHealth Hospital Uttarahalli",
        "address": "Uttarahalli, Bangalore",
        "lat": 12.9000,
        "lon": 77.5450,  # approx
        "trauma_level": 3,
        "facilities": ["EMERGENCY", "ICU", "SURGERY", "IMAGING"],
        "total_beds": 80,   # placeholder
        "available_beds": 9,  # placeholder
        "icu_available": True,
    },
    {
        "id": "hosp-bgs-kengeri",
        "name": "BGS Gleneagles Global Hospital Kengeri (Fortis network)",
        "address": "Kengeri, Bangalore 560060",
        "lat": 12.9050,
        "lon": 77.4930,  # approx
        "trauma_level": 1,
        "facilities": ["TRAUMA", "EMERGENCY", "ICU", "CATH_LAB", "SURGERY", "IMAGING", "STROKE", "DIALYSIS"],
        "total_beds": 450,   # from public listing
        "available_beds": 30,  # placeholder
        "icu_available": True,
    },
    {
        "id": "hosp-sanyra",
        "name": "Sanyra Hospital Kengeri",
        "address": "Kengeri, Bangalore",
        "lat": 12.9060,
        "lon": 77.4890,  # approx
        "trauma_level": 3,
        "facilities": ["EMERGENCY", "ICU", "DIALYSIS", "IMAGING", "SURGERY"],
        "total_beds": 100,   # placeholder
        "available_beds": 11,  # placeholder
        "icu_available": True,
    },
]

# Simulated traffic signals along a sample Mysore-Road corridor (RR Nagar -> Kengeri/RRMCH).
SIGNALS: list[dict] = [
    {"id": "sig-1", "road": "Mysore Road", "lat": 12.9050, "lon": 77.5150, "phase_state": "RED", "seconds_to_change": 12.0, "priority_capable": True},
    {"id": "sig-2", "road": "Mysore Road", "lat": 12.9000, "lon": 77.5100, "phase_state": "RED", "seconds_to_change": 20.0, "priority_capable": True},
    {"id": "sig-3", "road": "Mysore Road", "lat": 12.8960, "lon": 77.5060, "phase_state": "GREEN", "seconds_to_change": 8.0, "priority_capable": True},
    {"id": "sig-4", "road": "Mysore Road / Kengeri Rd", "lat": 12.8950, "lon": 77.5000, "phase_state": "RED", "seconds_to_change": 15.0, "priority_capable": True},
]

AMBULANCE = {"id": "AMB-01", "callsign": "AMB-01", "status": "AVAILABLE", "lat": RR_NAGAR[0], "lon": RR_NAGAR[1]}


async def seed(clear_trips: bool = False) -> None:
    await init_db()
    now = utcnow()
    async with SessionLocal() as db:
        if clear_trips:
            await db.execute(delete(Trip))
            await db.flush()

        for h in HOSPITALS:
            obj = await db.get(Hospital, h["id"])
            data = {
                "name": h["name"],
                "location": point_geom(h["lat"], h["lon"]),
                "trauma_level": h["trauma_level"],
                "facilities": h["facilities"],
                "total_beds": h["total_beds"],
                "available_beds": h["available_beds"],
                "icu_available": h["icu_available"],
                "accepting": True,
                "updated_at": now,
            }
            if obj is None:
                db.add(Hospital(id=h["id"], **data))
            else:
                for k, v in data.items():
                    setattr(obj, k, v)

        for s in SIGNALS:
            obj = await db.get(TrafficSignal, s["id"])
            data = {
                "road": s["road"],
                "location": point_geom(s["lat"], s["lon"]),
                "phase_state": s["phase_state"],
                "seconds_to_change": s["seconds_to_change"],
                "priority_capable": s["priority_capable"],
                "controller_id": f"ctrl-{s['id']}",
                "updated_at": now,
            }
            if obj is None:
                db.add(TrafficSignal(id=s["id"], **data))
            else:
                for k, v in data.items():
                    setattr(obj, k, v)

        amb = await db.get(Ambulance, AMBULANCE["id"])
        amb_data = {
            "callsign": AMBULANCE["callsign"],
            "status": AMBULANCE["status"],
            "current_location": point_geom(AMBULANCE["lat"], AMBULANCE["lon"]),
            "last_seen": now,
        }
        if amb is None:
            db.add(Ambulance(id=AMBULANCE["id"], **amb_data))
        else:
            for k, v in amb_data.items():
                setattr(amb, k, v)

        await db.commit()
    cleared = "; cleared trips" if clear_trips else ""
    print(f"seeded {len(HOSPITALS)} hospitals, {len(SIGNALS)} signals, 1 ambulance (RR Nagar, Bangalore){cleared}")


def dry_run() -> None:
    print(f"RR Nagar center: {RR_NAGAR}\n")
    print(f"HOSPITALS ({len(HOSPITALS)}):")
    for h in HOSPITALS:
        print(f"  {h['id']:18s} {h['name']}")
        print(f"      {h['address']}")
        print(f"      approx=({h['lat']}, {h['lon']}) trauma={h['trauma_level']} beds={h['available_beds']}/{h['total_beds']} icu={h['icu_available']}")
        print(f"      facilities={h['facilities']}")
    print(f"\nSIGNALS ({len(SIGNALS)}):")
    for s in SIGNALS:
        print(f"  {s['id']} {s['road']} approx=({s['lat']},{s['lon']}) {s['phase_state']} +{s['seconds_to_change']}s priority={s['priority_capable']}")
    print(f"\nAMBULANCE: {AMBULANCE}")
    print("\nNOTE: coordinates approximate; beds/facilities placeholder; signals simulated. See module docstring.")


def main() -> None:
    p = argparse.ArgumentParser(prog="app.seed")
    p.add_argument("--dry-run", action="store_true", help="print seed data without touching the DB")
    p.add_argument("--clear-trips", action="store_true", help="delete all trips before seeding (trip state is not reset otherwise)")
    args = p.parse_args()
    if args.dry_run:
        dry_run()
    else:
        asyncio.run(seed(clear_trips=args.clear_trips))


if __name__ == "__main__":
    main()
