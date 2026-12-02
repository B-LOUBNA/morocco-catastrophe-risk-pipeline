# Google APIs required by the pipeline (enabled as code, nothing clicked by hand).
locals {
  apis = [
    "storage.googleapis.com",              # Cloud Storage (landing bucket)
    "bigquery.googleapis.com",             # BigQuery (raw, curated, marts)
    "run.googleapis.com",                  # Cloud Run (ingestion service)
    "artifactregistry.googleapis.com",     # Docker images of the ingestion service
    "cloudbuild.googleapis.com",           # builds those Docker images
    "iam.googleapis.com",                  # service accounts
    "cloudresourcemanager.googleapis.com", # project-level IAM bindings
    "composer.googleapis.com",             # Cloud Composer (Airflow)
    "aiplatform.googleapis.com",           # Vertex AI (Gemini for the Streamlit assistant)  
  ]
}

resource "google_project_service" "apis" {
  for_each = toset(local.apis)
  service  = each.value

  disable_on_destroy = false
}