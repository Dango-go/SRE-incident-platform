include "root" {
  path = find_in_parent_folders("root.hcl")
}

include "envcommon" {
  path   = "${dirname(find_in_parent_folders("root.hcl"))}/_envcommon/vpc.hcl"
  expose = true
}

inputs = {
  network_name        = "totemops-stage-vpc"
  subnet_cidr         = "10.20.0.0/20"
  pods_range_name     = "stage-pods"
  pods_cidr           = "10.200.0.0/16"
  services_range_name = "stage-services"
  services_cidr       = "10.201.0.0/20"
}