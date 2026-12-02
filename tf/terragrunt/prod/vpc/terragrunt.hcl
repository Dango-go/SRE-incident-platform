include "root" {
  path = find_in_parent_folders("root.hcl")
}

include "envcommon" {
  path   = "${dirname(find_in_parent_folders("root.hcl"))}/_envcommon/vpc.hcl"
  expose = true
}

inputs = {
  network_name        = "totemops-prod-vpc"
  subnet_cidr         = "10.30.0.0/20"
  pods_range_name     = "prod-pods"
  pods_cidr           = "10.210.0.0/16"
  services_range_name = "prod-services"
  services_cidr       = "10.211.0.0/20"
}