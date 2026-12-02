terraform {
  source = "${get_repo_root()}/tf/terraform/modules/kms"
}

inputs = {
  region          = "europe-west1"
  rotation_period = "7776000s" # 90 days
}
