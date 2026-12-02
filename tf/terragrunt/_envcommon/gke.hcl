terraform {
  source = "${get_repo_root()}/tf/terraform/modules/gke"
}

inputs = {
  region          = "europe-west1"
  zone            = "b"
  release_channel = "REGULAR"
  disk_size_gb    = 50
}
