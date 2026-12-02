locals {
  env          = "stage"
  cluster_name = "totemops-stage-gke"
  project_id   = get_env("GCP_PROJECT_ID", "REPLACE_WITH_YOUR_GCP_PROJECT_ID")
}
