"""Collect earthquakes from the USGS FDSN Event API (GeoJSON format)."""

from datetime import UTC, datetime

import requests

from config import load_config
from storage import build_object_path, write_local

USGS_MAX_EVENTS = 20000  # hard limit of events returned per USGS query


def build_params(start: str, end: str | None = None, updated_after: str | None = None) -> dict:
    """Build USGS query parameters from pipeline.yaml.

    - Backfill: pass `start` only.
    - Incremental: pass `start` and `updated_after` (last run timestamp) to get
      only events created or revised since then.
    """
    cfg = load_config()
    bbox = cfg["sources"]["bbox"]
    usgs = cfg["sources"]["usgs"]

    params = {
        "format": "geojson",
        "starttime": start,
        "minlatitude": bbox["min_lat"],
        "maxlatitude": bbox["max_lat"],
        "minlongitude": bbox["min_lon"],
        "maxlongitude": bbox["max_lon"],
        "minmagnitude": usgs["min_magnitude"],
        "orderby": "time-asc",
    }
    if end:
        params["endtime"] = end
    if updated_after:
        params["updatedafter"] = updated_after
    return params


def fetch_events(params: dict, timeout: int = 60) -> dict:
    """Call the USGS API and return the raw GeoJSON payload."""
    base_url = load_config()["sources"]["usgs"]["base_url"]
    response = requests.get(base_url, params=params, timeout=timeout)
    response.raise_for_status()
    payload = response.json()

    count = payload["metadata"]["count"]
    if count >= USGS_MAX_EVENTS:
        raise ValueError(
            f"USGS returned {count} events (limit {USGS_MAX_EVENTS}): "
            "narrow the date window to avoid silently missing data."
        )
    return payload

def to_records(payload: dict, ingested_at: datetime) -> list[dict]:
    """Turn the GeoJSON payload into one raw record per event.

    Each feature is kept untouched in `payload` (schema-on-read: parsing
    happens later in dbt), with a few top-level fields for keys and lineage.
    """
    return [
        {
            "event_id": feature["id"],
            "updated_ms": feature["properties"]["updated"],
            "ingested_at": ingested_at.isoformat(),
            "payload": feature,
        }
        for feature in payload["features"]
    ]

def run(updated_after: str | None = None, run_ts: datetime | None = None) -> dict:
    """Collect USGS events and write one raw run file.

    - updated_after=None   -> full backfill since `backfill_start`
    - updated_after=<ISO>  -> incremental: only events created/revised since then
    """
    run_ts = run_ts or datetime.now(UTC)
    start = load_config()["sources"]["usgs"]["backfill_start"]

    payload = fetch_events(build_params(start, updated_after=updated_after))
    records = to_records(payload, run_ts)

    path = None
    if records:  # no new/revised events -> no empty file
        path = write_local(records, build_object_path("seismic", "usgs", run_ts))

    return {
        "source": "usgs",
        "mode": "incremental" if updated_after else "backfill",
        "events": len(records),
        "path": str(path) if path else None,
    }