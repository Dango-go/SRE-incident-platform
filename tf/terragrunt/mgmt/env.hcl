locals {
  env          = "mgmt"
  cluster_name = "totemops-mgmt-gke"
  project_id   = get_env("GCP_PROJECT_ID", "REPLACE_WITH_YOUR_GCP_PROJECT_ID")
}
