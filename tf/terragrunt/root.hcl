locals {
  # 1. Project ID: can be set via env var GCP_PROJECT_ID or configured per-environment in env.hcl
  env_vars = fileexists("${get_terragrunt_dir()}/../env.hcl") ? read_terragrunt_config("${get_terragrunt_dir()}/../env.hcl") : (
    fileexists("${get_terragrunt_dir()}/../../env.hcl") ? read_terragrunt_config("${get_terragrunt_dir()}/../../env.hcl") : read_terragrunt_config("${get_repo_root()}/tf/terragrunt/mgmt/env.hcl")
  )

  project_id = get_env("GCP_PROJECT_ID", try(local.env_vars.locals.project_id, "REPLACE_WITH_YOUR_GCP_PROJECT_ID"))
  region     = "europe-west1"
}

remote_state {
  backend = "gcs"
  generate = {
    path      = "backend.tf"
    if_exists = "overwrite_terragrunt"
  }
  config = {
    bucket = get_env("GCP_STATE_BUCKET", "totemops-tf-state-europe-west1")
    prefix = "${path_relative_to_include()}"
  }
}

generate "provider" {
  path      = "provider.tf"
  if_exists = "overwrite_terragrunt"
  contents  = <<EOF
terraform {
  required_version = ">= 1.9.0"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.8.0"
    }
    google-beta = {
      source  = "hashicorp/google-beta"
      version = "~> 6.8.0"
    }
  }
}

provider "google" {
  project = "${local.project_id}"
  region  = "${local.region}"
}

provider "google-beta" {
  project = "${local.project_id}"
  region  = "${local.region}"
}
EOF
}

# Pass common variables to all child Terraform modules
inputs = {
  project_id = local.project_id
  region     = local.region
}