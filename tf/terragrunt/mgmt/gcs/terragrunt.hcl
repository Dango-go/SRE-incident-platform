include "root" {
  path = find_in_parent_folders("root.hcl")
}

include "envcommon" {
  path = "${dirname(find_in_parent_folders("root.hcl"))}/_envcommon/gcs.hcl"
}

inputs = {
  # Observability buckets for Loki, Tempo, Mimir, CloudNativePG
  bucket_names = [
    "totemops-loki-sre-mgmt-2026",
    "totemops-tempo-sre-mgmt-2026",
    "totemops-mimir-sre-mgmt-2026",
    "totemops-cnpg-sre-mgmt-2026"
  ]

  labels = {
    environment = "mgmt"
    role        = "observability"
  }
}
