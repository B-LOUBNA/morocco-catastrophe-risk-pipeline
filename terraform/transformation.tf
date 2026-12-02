# PART 2 - TRANSFORM: dbt datasets, orchestrator (Cloud Composer) and its identity

data "google_project" "this" {}

# dbt target datasets: every dataset from pipeline.yaml except raw (owned by collect.tf)
resource "google_bigquery_dataset" "dbt" {
  for_each = { for layer, name in local.cfg.bigquery.datasets : layer => name if layer != "raw" }

  dataset_id                 = each.value
  location                   = local.bq_location
  description                = "dbt ${each.key} layer."
  labels                     = local.labels
  delete_contents_on_destroy = true # lab setting

  depends_on = [google_project_service.apis]
}

# Identity of Airflow workers: triggers the collector and runs dbt
resource "google_service_account" "composer" {
  account_id   = "${local.prefix}-composer"
  display_name = "Cloud Composer (Airflow + dbt)"
}

resource "google_project_iam_member" "composer" {
  for_each = toset([
    "roles/composer.worker",  # run the Airflow environment
    "roles/bigquery.jobUser", # run dbt queries
  ])

  project = local.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.composer.email}"
}

# dbt reads raw (read-only) ...
resource "google_bigquery_dataset_iam_member" "composer_raw" {
  dataset_id = google_bigquery_dataset.raw.dataset_id
  role       = "roles/bigquery.dataViewer"
  member     = "serviceAccount:${google_service_account.composer.email}"
}

# ... and writes curated, snapshots and marts
resource "google_bigquery_dataset_iam_member" "composer_dbt" {
  for_each = google_bigquery_dataset.dbt

  dataset_id = each.value.dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${google_service_account.composer.email}"
}

# Airflow may call the private ingestion service (ID token)
resource "google_cloud_run_v2_service_iam_member" "composer_invoker" {
  name     = google_cloud_run_v2_service.collector.name
  location = local.region
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.composer.email}"
}

# Required by Composer: its service agent must be able to act as our custom SA
resource "google_service_account_iam_member" "composer_agent" {
  service_account_id = google_service_account.composer.name
  role               = "roles/composer.ServiceAgentV2Ext"
  member             = "serviceAccount:service-${data.google_project.this.number}@cloudcomposer-accounts.iam.gserviceaccount.com"

  depends_on = [google_project_service.apis]
}

# ⚠️ Billed while running (~hours of a small environment): create for the demo, then destroy.
resource "google_composer_environment" "airflow" {
  name   = "${local.prefix}-composer"
  region = local.region
  labels = local.labels

  config {
    environment_size = "ENVIRONMENT_SIZE_SMALL"

    software_config {
      image_version = "composer-3-airflow-2"
    }

    node_config {
      service_account = google_service_account.composer.email
    }
  }

  depends_on = [
    google_project_iam_member.composer,
    google_service_account_iam_member.composer_agent,
  ]
}

# --- Deploy the DAG, its config and the dbt project to the Composer bucket ---
locals {
  composer_bucket = trimsuffix(
    replace(google_composer_environment.airflow.config[0].dag_gcs_prefix, "gs://", ""),
    "/dags"
  )
  dbt_dir   = "${path.module}/../transformation/dbt"
  dbt_files = setunion(
    fileset(local.dbt_dir, "{models,seeds,snapshots,tests,macros}/**"),
    ["dbt_project.yml", "profiles.yml"]
  )
}

resource "google_storage_bucket_object" "dag" {
  bucket  = local.composer_bucket
  name    = "dags/mcr_pipeline_dag.py"
  content = file("${path.module}/../transformation/dags/mcr_pipeline_dag.py")
}

resource "google_storage_bucket_object" "dag_config" {
  bucket = local.composer_bucket
  name   = "dags/mcr_pipeline_config.json"
  content = jsonencode({
    collector_url  = google_cloud_run_v2_service.collector.uri
    gcp_project_id = local.project_id
    bq_location    = local.bq_location
    sources        = ["usgs", "emsc", "open_meteo"]
  })
}

resource "google_storage_bucket_object" "dbt_project" {
  for_each = local.dbt_files

  bucket  = local.composer_bucket
  name    = "data/dbt/${each.value}"
  content = file("${local.dbt_dir}/${each.value}")
}