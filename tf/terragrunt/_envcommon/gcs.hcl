terraform {
  source = "${get_repo_root()}/tf/terraform/modules/gcs"
}

inputs = {
  region             = "europe-west1"
  storage_class      = "STANDARD"
  versioning_enabled = true
}
