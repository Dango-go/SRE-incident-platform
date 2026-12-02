include "root" {
  path = find_in_parent_folders("root.hcl")
}

include "envcommon" {
  path   = "${dirname(find_in_parent_folders("root.hcl"))}/_envcommon/iam.hcl"
  expose = true
}

dependency "gcs" {
  config_path = "../gcs"

  mock_outputs = {
    mimir_bucket = "totemops-mimir-sre-mgmt-2026"
    loki_bucket  = "totemops-loki-sre-mgmt-2026"
    tempo_bucket = "totemops-tempo-sre-mgmt-2026"
    cnpg_bucket  = "totemops-cnpg-sre-mgmt-2026"
  }
}

inputs = {
  mimir_bucket = dependency.gcs.outputs.mimir_bucket
  loki_bucket  = dependency.gcs.outputs.loki_bucket
  tempo_bucket = dependency.gcs.outputs.tempo_bucket
  cnpg_bucket  = dependency.gcs.outputs.cnpg_bucket
}