include "root" {
  path = find_in_parent_folders("root.hcl")
}

include "envcommon" {
  path   = "${dirname(find_in_parent_folders("root.hcl"))}/_envcommon/gke.hcl"
  expose = true
}

dependency "vpc" {
  config_path = "../vpc"

  mock_outputs = {
    network_name        = "mock-mgmt-vpc"
    subnetwork_name     = "mock-mgmt-subnet"
    pods_range_name     = "mgmt-pods"
    services_range_name = "mgmt-services"
  }
}

inputs = {
  cluster_name           = "mgmt-gke-project-sre-slo-platform"
  regional               = false
  network_name           = dependency.vpc.outputs.network_name
  subnetwork_name        = dependency.vpc.outputs.subnetwork_name
  pods_range_name        = dependency.vpc.outputs.pods_range_name
  services_range_name    = dependency.vpc.outputs.services_range_name
  master_ipv4_cidr_block = "172.16.0.0/28"

  # Management cluster runs ArgoCD, Atlantis, ARC, Grafana, Mimir, Loki, Tempo
  machine_type = "e2-standard-4"
  spot         = false
  min_size     = 2
  desired_size = 3
  max_size     = 5

  labels = {
    environment = "mgmt"
    role        = "control-plane"
  }
}
