# Single source of truth: the same YAML file is read by the Python code.

locals {
  cfg = yamldecode(file("${path.module}/../collect/config/pipeline.yaml"))

  project_id  = local.cfg.gcp.project_id
  region      = local.cfg.gcp.region
  bq_location = local.cfg.gcp.bq_location
  prefix      = local.cfg.naming.prefix

   labels = {
    project    = "morocco-catastrophe-risk"
    managed_by = "terraform"
  }
}