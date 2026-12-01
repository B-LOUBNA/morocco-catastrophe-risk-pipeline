"""Write raw run files to the landing zone (local folder now, GCS later)."""
import json
from datetime import datetime
from pathlib import Path

from google.cloud import storage as gcs

from config import load_config

UPLOAD_CHUNK_SIZE = 5 * 1024 * 1024  # 5 MiB: resumable upload in chunks
UPLOAD_TIMEOUT_SECONDS = 300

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

def landing_bucket_name() -> str:
    """Landing bucket name, built from config exactly like in Terraform."""
    cfg = load_config()
    return f"{cfg['gcp']['project_id']}-{cfg['storage']['landing_bucket_suffix']}"


def write_gcs(records: list[dict], object_path: str) -> str:
    """Upload records as one NDJSON object to the landing bucket and return its gs:// URI.

    Large files are sent as a resumable upload in 5 MiB chunks, so a slow
    connection retries one chunk instead of timing out on the whole file.
    """
    client = gcs.Client(project=load_config()["gcp"]["project_id"])
    blob = client.bucket(landing_bucket_name()).blob(object_path)
    blob.chunk_size = UPLOAD_CHUNK_SIZE
    blob.upload_from_string(
        to_ndjson(records),
        content_type="application/x-ndjson",
        timeout=UPLOAD_TIMEOUT_SECONDS,
    )
    return f"gs://{landing_bucket_name()}/{object_path}"