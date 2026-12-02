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
    network_name        = "mock-stage-vpc"
    subnetwork_name     = "mock-stage-subnet"
    pods_range_name     = "stage-pods"
    services_range_name = "stage-services"
  }
}

inputs = {
  cluster_name           = "stage-gke-project-sre-slo-platform"
  regional               = false
  network_name           = dependency.vpc.outputs.network_name
  subnetwork_name        = dependency.vpc.outputs.subnetwork_name
  pods_range_name        = dependency.vpc.outputs.pods_range_name
  services_range_name    = dependency.vpc.outputs.services_range_name
  master_ipv4_cidr_block = "172.16.1.0/28"

  # Stage cluster uses Spot VMs for cost-effective chaos and load testing
  machine_type = "e2-standard-4"
  spot         = true
  min_size     = 2
  desired_size = 3
  max_size     = 6

  labels = {
    environment = "stage"
    role        = "workload-chaos"
  }
}
