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