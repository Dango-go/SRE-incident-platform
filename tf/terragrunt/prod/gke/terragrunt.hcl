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
    network_name        = "mock-prod-vpc"
    subnetwork_name     = "mock-prod-subnet"
    pods_range_name     = "prod-pods"
    services_range_name = "prod-services"
  }
}

inputs = {
  cluster_name           = "prod-gke-project-sre-slo-platform"
  regional               = false # Set to true for 3-zone HA control plane across region
  network_name           = dependency.vpc.outputs.network_name
  subnetwork_name        = dependency.vpc.outputs.subnetwork_name
  pods_range_name        = dependency.vpc.outputs.pods_range_name
  services_range_name    = dependency.vpc.outputs.services_range_name
  master_ipv4_cidr_block = "172.16.2.0/28"

  # Production cluster: Argo Rollouts Canary + high reliability
  machine_type = "e2-standard-4"
  spot         = false
  min_size     = 3
  desired_size = 3
  max_size     = 10

  labels = {
    environment = "prod"
    role        = "production-workload"
  }
}
