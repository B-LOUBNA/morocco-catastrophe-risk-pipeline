# PART 1 - COLLECT: landing bucket (one raw file per run = history)
resource "google_storage_bucket" "landing" {
  name                        = "${local.project_id}-${local.cfg.storage.landing_bucket_suffix}"
  location                    = local.region
  storage_class               = "STANDARD"
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  labels                      = local.labels

  # Lab setting: lets `terraform destroy` delete the bucket even if it contains files.
  # In production this would be false, to protect the raw history.
  force_destroy = true

  depends_on = [google_project_service.apis]
}

# Raw dataset: source payloads loaded as-is from the landing bucket
resource "google_bigquery_dataset" "raw" {
  dataset_id  = local.cfg.bigquery.datasets.raw
  location    = local.bq_location
  description = "Raw landing tables: source payloads loaded as-is from the landing bucket."
  labels      = local.labels

  # Lab setting: lets `terraform destroy` drop the dataset even if it has tables.
  delete_contents_on_destroy = true

  depends_on = [google_project_service.apis]
}

# Raw tables: one per source, defined in pipeline.yaml (add a table = edit YAML only)
resource "google_bigquery_table" "raw" {
  for_each = local.cfg.bigquery.raw_tables

  dataset_id  = google_bigquery_dataset.raw.dataset_id
  table_id    = each.key
  description = each.value.description
  schema      = jsonencode(each.value.schema)
  labels      = local.labels

  time_partitioning {
    type  = "DAY"
    field = each.value.partition_field
  }

  # Lab setting: allows `terraform destroy`. In production: true.
  deletion_protection = false
}

# Docker repository for the ingestion service images
resource "google_artifact_registry_repository" "ingestion" {
  repository_id = "${local.prefix}-ingestion"
  location      = local.region
  format        = "DOCKER"
  description   = "Docker images of the ingestion service (Cloud Run)."
  labels        = local.labels

  depends_on = [google_project_service.apis]
}

# Dedicated identity for Cloud Build (builds and pushes the ingestion image)
resource "google_service_account" "build" {
  account_id   = "${local.prefix}-build"
  display_name = "Cloud Build - ingestion image"
}

resource "google_project_iam_member" "build" {
  for_each = toset([
    "roles/artifactregistry.writer", # push the image to Artifact Registry
    "roles/logging.logWriter",       # write build logs to Cloud Logging
    "roles/storage.objectViewer",    # read the uploaded source archive
  ])

  project = local.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.build.email}"
}

# Runtime identity of the ingestion service (least privilege, scoped to its own resources)
resource "google_service_account" "collector" {
  account_id   = "${local.prefix}-collector"
  display_name = "Ingestion service runtime (Cloud Run)"
}

# Write run files and let BigQuery load jobs read them - on the landing bucket only
resource "google_storage_bucket_iam_member" "collector" {
  for_each = toset(["roles/storage.objectCreator", "roles/storage.objectViewer"])

  bucket = google_storage_bucket.landing.name
  role   = each.value
  member = "serviceAccount:${google_service_account.collector.email}"
}

# Write into raw tables - on the raw dataset only
resource "google_bigquery_dataset_iam_member" "collector" {
  dataset_id = google_bigquery_dataset.raw.dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${google_service_account.collector.email}"
}

# Run BigQuery load jobs (jobs are a project-level permission)
resource "google_project_iam_member" "collector_jobs" {
  project = local.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${google_service_account.collector.email}"
}

# Ingestion service: private Cloud Run service, called by Airflow with an ID token
resource "google_cloud_run_v2_service" "collector" {
  name                = "${local.prefix}-collector"
  location            = local.region
  deletion_protection = false # lab setting
  labels              = local.labels

  template {
    service_account                  = google_service_account.collector.email
    timeout                          = "600s"
    max_instance_request_concurrency = 1

    scaling {
      max_instance_count = 1
    }

    containers {
      image = "${local.region}-docker.pkg.dev/${local.project_id}/${google_artifact_registry_repository.ingestion.repository_id}/collector:${var.ingestion_image_tag}"

      resources {
        limits = {
          cpu    = "1"
          memory = "512Mi"
        }
      }
    }
  }
  lifecycle {
    # Service-level scaling is filled with defaults by the API: ignore that perpetual drift.
    ignore_changes = [scaling]
  }
  depends_on = [
    google_storage_bucket_iam_member.collector,
    google_bigquery_dataset_iam_member.collector,
    google_project_iam_member.collector_jobs,
  ]
}