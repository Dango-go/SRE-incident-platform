# mgmt → stage
resource "google_compute_network_peering" "mgmt_to_stage" {
  name                 = "peering-mgmt-to-stage"
  network              = var.mgmt_vpc_self_link
  peer_network         = var.stage_vpc_self_link
  export_custom_routes = true
  import_custom_routes = true
  stack_type           = "IPV4_ONLY"
}

# stage → mgmt
resource "google_compute_network_peering" "stage_to_mgmt" {
  name                 = "peering-stage-to-mgmt"
  network              = var.stage_vpc_self_link
  peer_network         = var.mgmt_vpc_self_link
  export_custom_routes = true
  import_custom_routes = true
  stack_type           = "IPV4_ONLY"
}

# mgmt → prod
resource "google_compute_network_peering" "mgmt_to_prod" {
  name                 = "peering-mgmt-to-prod"
  network              = var.mgmt_vpc_self_link
  peer_network         = var.prod_vpc_self_link
  export_custom_routes = true
  import_custom_routes = true
  stack_type           = "IPV4_ONLY"
}

# prod → mgmt
resource "google_compute_network_peering" "prod_to_mgmt" {
  name                 = "peering-prod-to-mgmt"
  network              = var.prod_vpc_self_link
  peer_network         = var.mgmt_vpc_self_link
  export_custom_routes = true
  import_custom_routes = true
  stack_type           = "IPV4_ONLY"
}
