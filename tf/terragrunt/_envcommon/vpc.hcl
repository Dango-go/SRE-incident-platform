terraform {
  source = "${get_repo_root()}/tf/terraform/modules/vpc"
}

inputs = {
  region       = "europe-west1"
  routing_mode = "REGIONAL"
}
