"""Collect earthquakes from the EMSC SeismicPortal FDSN Event API (GeoJSON format)."""
from datetime import UTC, datetime

import requests

from config import load_config
from loader import load_day
from storage import build_object_path, write_gcs, write_local

DATASET = "seismic"
SOURCE = "emsc"
RAW_TABLE = "emsc_events"

EMPTY_PAYLOAD = {"metadata": {"count": 0}, "features": []}


def build_params(start: str, end: str | None = None, updated_after: str | None = None) -> dict:
    """Build EMSC query parameters from pipeline.yaml (same FDSN standard as USGS)."""
    cfg = load_config()
    bbox = cfg["sources"]["bbox"]
    emsc = cfg["sources"]["emsc"]

    params = {
        "format": "json",
        "starttime": start,
        "minlatitude": bbox["min_lat"],
        "maxlatitude": bbox["max_lat"],
        "minlongitude": bbox["min_lon"],
        "maxlongitude": bbox["max_lon"],
        "minmagnitude": emsc["min_magnitude"],
        "limit": emsc["max_events"],
    }
    if end:
        params["endtime"] = end
    if updated_after:
        params["updatedafter"] = updated_after
    return params


def fetch_events(params: dict, timeout: int = 180) -> dict:
    """Call the EMSC API and return the raw GeoJSON payload.

    FDSN services answer 204 No Content (empty body) when nothing matches,
    which is normal for an incremental run with no new or revised events.
    """
    base_url = load_config()["sources"]["emsc"]["base_url"]
    response = requests.get(base_url, params=params, timeout=timeout)
    if response.status_code == 204:
        return EMPTY_PAYLOAD
    response.raise_for_status()
    payload = response.json()

    count = len(payload["features"])
    if count >= params["limit"]:
        raise ValueError(
            f"EMSC returned {count} events (limit {params['limit']}): "
            "narrow the date window to avoid silently missing data."
        )
    return payload


def to_records(payload: dict, ingested_at: datetime) -> list[dict]:
    """Turn the GeoJSON payload into one raw record per event (feature kept as-is)."""
    return [
        {
            "event_id": feature["id"],
            "last_update": feature["properties"]["lastupdate"],
            "ingested_at": ingested_at.isoformat(),
            "payload": feature,
        }
        for feature in payload["features"]
    ]


def run(
    updated_after: str | None = None,
    run_ts: datetime | None = None,
    target: str = "gcs",
) -> dict:
    """Collect EMSC events, land one raw run file, then load the day into BigQuery."""
    run_ts = run_ts or datetime.now(UTC)
    start = load_config()["sources"]["emsc"]["backfill_start"]

    payload = fetch_events(build_params(start, updated_after=updated_after))
    records = to_records(payload, run_ts)

    summary = {
        "source": SOURCE,
        "mode": "incremental" if updated_after else "backfill",
        "events": len(records),
        "file": None,
        "partition_rows": 0,
    }
    if not records:
        return summary

    object_path = build_object_path(DATASET, SOURCE, run_ts)
    if target == "local":
        summary["file"] = str(write_local(records, object_path))
        return summary

    summary["file"] = write_gcs(records, object_path)
    summary["partition_rows"] = load_day(DATASET, SOURCE, RAW_TABLE, run_ts.date())
    return summary