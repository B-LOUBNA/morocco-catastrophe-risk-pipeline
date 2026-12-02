"""Daily catastrophe-risk pipeline: collect 3 sources (Cloud Run) then transform (dbt)."""
import json
from datetime import datetime
from pathlib import Path

from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.operators.python import PythonOperator

# Written next to this file by Terraform: nothing is hardcoded in the DAG.
CONFIG = json.loads((Path(__file__).parent / "mcr_pipeline_config.json").read_text())

# Composer mounts the environment bucket's data/ folder here (dbt project uploaded by Terraform).
DBT_PROJECT_GCS_DIR = "/home/airflow/gcs/data/dbt"

# dbt runs in its own virtualenv so its dependencies never conflict with Airflow's.
DBT_SETUP = f"""
set -euo pipefail
python -m venv /tmp/dbt_venv
/tmp/dbt_venv/bin/pip install --quiet dbt-bigquery==1.9.0
rm -rf /tmp/dbt_project && cp -r {DBT_PROJECT_GCS_DIR} /tmp/dbt_project
cd /tmp/dbt_project
export GCP_PROJECT_ID={CONFIG["gcp_project_id"]} BQ_LOCATION={CONFIG["bq_location"]}
"""


def trigger_collect(source: str, updated_after: str) -> dict:
    """Call the private ingestion service with an ID token (Cloud Run auth)."""
    import google.auth.transport.requests
    import google.oauth2.id_token
    import requests

    url = CONFIG["collector_url"]
    token = google.oauth2.id_token.fetch_id_token(google.auth.transport.requests.Request(), url)
    response = requests.post(
        url,
        json={"source": source, "updated_after": updated_after},
        headers={"Authorization": f"Bearer {token}"},
        timeout=900,
    )
    response.raise_for_status()
    summary = response.json()
    print(summary)
    return summary


with DAG(
    dag_id="mcr_catastrophe_risk_pipeline",
    description="Collect USGS, EMSC and Open-Meteo, then dbt freshness, snapshot and build.",
    schedule="@daily",
    start_date=datetime(2026, 12, 1),
    catchup=False,
    default_args={"owner": "data-eng", "retries": 1},
    tags=["capstone", "evcat", "morocco"],
) as dag:
    collect_tasks = [
        PythonOperator(
            task_id=f"collect_{source}",
            python_callable=trigger_collect,
            # 2-day overlap: late revisions are caught, loads are idempotent anyway
            op_kwargs={"source": source, "updated_after": "{{ macros.ds_add(ds, -2) }}"},
        )
        for source in CONFIG["sources"]
    ]

    dbt_freshness = BashOperator(
        task_id="dbt_source_freshness",
        bash_command=DBT_SETUP + "/tmp/dbt_venv/bin/dbt source freshness --profiles-dir .",
    )
    dbt_snapshot = BashOperator(
        task_id="dbt_snapshot",
        bash_command=DBT_SETUP + "/tmp/dbt_venv/bin/dbt snapshot --profiles-dir .",
    )
    dbt_build = BashOperator(
        task_id="dbt_build",
        bash_command=DBT_SETUP + "/tmp/dbt_venv/bin/dbt build --profiles-dir .",
    )

    collect_tasks >> dbt_freshness >> dbt_snapshot >> dbt_build