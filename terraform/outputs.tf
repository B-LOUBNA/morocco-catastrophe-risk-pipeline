output "landing_bucket" {
  description = "Landing bucket of the raw run files."
  value       = google_storage_bucket.landing.name
}

output "collector_url" {
  description = "URL of the private ingestion service (called by Airflow)."
  value       = google_cloud_run_v2_service.collector.uri
}