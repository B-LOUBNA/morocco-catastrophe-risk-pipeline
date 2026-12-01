"""Load raw run files from the landing bucket into BigQuery raw tables."""
from datetime import date

from google.cloud import bigquery

from config import load_config
from storage import landing_bucket_name


def load_day(dataset: str, source: str, table: str, day: date) -> int:
    """(Re)load every run file of one day into that day's partition.

    WRITE_TRUNCATE on the partition decorator ($YYYYMMDD) makes the load
    idempotent: re-running replaces the partition instead of appending duplicates.
    """
    cfg = load_config()
    project = cfg["gcp"]["project_id"]
    uri = f"gs://{landing_bucket_name()}/{dataset}/source={source}/dt={day:%Y-%m-%d}/*.ndjson"
    destination = f"{project}.{cfg['bigquery']['datasets']['raw']}.{table}${day:%Y%m%d}"

    job_config = bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
    )
    client = bigquery.Client(project=project, location=cfg["gcp"]["bq_location"])
    job = client.load_table_from_uri(uri, destination, job_config=job_config)
    job.result()  # wait for the job and raise if it failed
    return job.output_rows