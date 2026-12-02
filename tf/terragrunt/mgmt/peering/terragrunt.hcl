include "root" {
  path = find_in_parent_folders("root.hcl")
}

include "envcommon" {
  path   = "${dirname(find_in_parent_folders("root.hcl"))}/_envcommon/peering.hcl"
  expose = true
}

dependency "mgmt_vpc" {
  config_path = "../vpc"

  mock_outputs = {
    network_self_link = "projects/mock-project/global/networks/mock-mgmt-vpc"
  }
}

dependency "stage_vpc" {
  config_path = "../../stage/vpc"

  mock_outputs = {
    network_self_link = "projects/mock-project/global/networks/mock-stage-vpc"
  }
}

dependency "prod_vpc" {
  config_path = "../../prod/vpc"

  mock_outputs = {
    network_self_link = "projects/mock-project/global/networks/mock-prod-vpc"
  }
}

inputs = {
  mgmt_vpc_self_link  = dependency.mgmt_vpc.outputs.network_self_link
  stage_vpc_self_link = dependency.stage_vpc.outputs.network_self_link
  prod_vpc_self_link  = dependency.prod_vpc.outputs.network_self_link
}