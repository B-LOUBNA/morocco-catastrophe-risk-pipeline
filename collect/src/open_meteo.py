"""Collect daily weather per region point from the Open-Meteo Archive API."""
import time
from datetime import UTC, date, datetime, timedelta

import requests

from config import load_config
from loader import load_day
from storage import build_object_path, write_gcs, write_local

DATASET = "climate"
SOURCE = "open_meteo"
RAW_TABLE = "open_meteo_daily"
MAX_RETRIES = 5


def settings() -> dict:
    """Open-Meteo section of pipeline.yaml."""
    return load_config()["sources"]["open_meteo"]


def build_params(start: date, end: date) -> dict:
    """One request covers every region point (comma-separated coordinates)."""
    om = settings()
    return {
        "latitude": ",".join(str(p["lat"]) for p in om["points"]),
        "longitude": ",".join(str(p["lon"]) for p in om["points"]),
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "daily": ",".join(om["daily_variables"]),
        "timezone": om["timezone"],
    }


def fetch_window(params: dict, timeout: int = 180) -> list[dict]:
    """Call the API, retrying on rate limits (429) and server errors (5xx).

    With several points the API returns a list (one object per point).
    """
    for attempt in range(1, MAX_RETRIES + 1):
        response = requests.get(settings()["archive_url"], params=params, timeout=timeout)
        if response.status_code == 429 or response.status_code >= 500:
            wait = 60 * attempt
            status = response.status_code
            print(f"Open-Meteo answered {status}, retry {attempt}/{MAX_RETRIES} in {wait}s")
            time.sleep(wait)
            continue
        response.raise_for_status()
        payload = response.json()
        return payload if isinstance(payload, list) else [payload]
    response.raise_for_status()  # still failing after every retry: raise the last error
    return []  # unreachable, keeps type checkers happy


def to_records(locations: list[dict], ingested_at: datetime) -> list[dict]:
    """Pivot Open-Meteo's columnar `daily` block into one row per point per day.

    Locations come back in the same order as the requested points.
    Days where every variable is null (not available yet) are skipped.
    """
    om = settings()
    variables = om["daily_variables"]
    records = []
    for point, location in zip(om["points"], locations, strict=True):
        daily = location["daily"]
        for i, day in enumerate(daily["time"]):
            values = {name: daily[name][i] for name in variables}
            if all(value is None for value in values.values()):
                continue
            records.append(
                {
                    "point_code": point["code"],
                    "obs_date": day,
                    **values,
                    "grid_latitude": location.get("latitude"),
                    "grid_longitude": location.get("longitude"),
                    "ingested_at": ingested_at.isoformat(),
                }
            )
    return records


def year_windows(start: date, end: date) -> list[tuple[date, date]]:
    """Split [start, end] into calendar-year windows (one API call each)."""
    windows = []
    current = start
    while current <= end:
        window_end = min(date(current.year, 12, 31), end)
        windows.append((current, window_end))
        current = window_end + timedelta(days=1)
    return windows


def run(
    updated_after: str | None = None,
    run_ts: datetime | None = None,
    target: str = "gcs",
) -> dict:
    """Collect daily weather, land one raw run file, then load the day into BigQuery.

    - updated_after=None   -> backfill since `backfill_start`, one API call per year
    - updated_after=<any>  -> incremental: reload the last `incremental_lookback_days`
      days (Open-Meteo has no revision timestamp and corrects recent days)
    """
    run_ts = run_ts or datetime.now(UTC)
    om = settings()
    end = run_ts.date()
    if updated_after:
        start = end - timedelta(days=om["incremental_lookback_days"])
    else:
        start = date.fromisoformat(om["backfill_start"])

    records = []
    for window_start, window_end in year_windows(start, end):
        records += to_records(fetch_window(build_params(window_start, window_end)), run_ts)
        time.sleep(om["pause_seconds"])  # stay under the free API per-minute limit

    summary = {
        "source": SOURCE,
        "mode": "incremental" if updated_after else "backfill",
        "records": len(records),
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