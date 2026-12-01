"""HTTP entrypoint of the ingestion service (Cloud Run), called by Airflow."""
import functions_framework

import emsc
import open_meteo
import usgs

COLLECTORS = {"usgs": usgs.run, "emsc": emsc.run, "open_meteo": open_meteo.run}


@functions_framework.http
def collect(request):
    """POST JSON body: {"source": "usgs", "updated_after": "<ISO timestamp>" (optional)}."""
    body = request.get_json(silent=True) or {}
    source = body.get("source", "usgs")
    if source not in COLLECTORS:
        return {"error": f"unknown source '{source}'"}, 400

    summary = COLLECTORS[source](updated_after=body.get("updated_after"))
    print(summary)  # Cloud Run forwards stdout to Cloud Logging
    return summary, 200