"""Write raw run files to the landing zone (local folder now, GCS later)."""
import json
from datetime import datetime
from pathlib import Path

LOCAL_LANDING_DIR = Path(__file__).resolve().parents[2] / "data" / "landing"


def build_object_path(dataset: str, source: str, run_ts: datetime) -> str:
    """Return the landing path of one run (Hive-style partitions).

    Example: seismic/source=usgs/dt=2026-12-01/run_20261201T100432Z.ndjson
    """
    return (
        f"{dataset}/source={source}/dt={run_ts:%Y-%m-%d}/"
        f"run_{run_ts:%Y%m%dT%H%M%SZ}.ndjson"
    )


def to_ndjson(records: list[dict]) -> str:
    """Serialize records as newline-delimited JSON (one record per line)."""
    return "\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n"


def write_local(records: list[dict], object_path: str) -> Path:
    """Write records as NDJSON under data/landing/ and return the file path."""
    target = LOCAL_LANDING_DIR / object_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(to_ndjson(records), encoding="utf-8")
    return target