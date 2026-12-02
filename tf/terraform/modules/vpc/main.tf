# 1. Custom VPC Network
resource "google_compute_network" "this" {
  name                    = var.network_name
  auto_create_subnetworks = false
  routing_mode            = var.routing_mode
  description             = "Custom VPC for ${var.network_name} managed by Terragrunt"
}

# 2. Subnetwork with Secondary Ranges for GKE (VPC-Native)
resource "google_compute_subnetwork" "this" {
  name                     = "${var.network_name}-subnet"
  ip_cidr_range            = var.subnet_cidr
  region                   = var.region
  network                  = google_compute_network.this.id
  private_ip_google_access = true

  secondary_ip_range {
    range_name    = var.pods_range_name
    ip_cidr_range = var.pods_cidr
  }

  secondary_ip_range {
    range_name    = var.services_range_name
    ip_cidr_range = var.services_cidr
  }
}

# 3. Cloud Router for Cloud NAT
resource "google_compute_router" "this" {
  name    = "${var.network_name}-router"
  region  = var.region
  network = google_compute_network.this.id
}

# 4. Cloud NAT (Outbound internet connectivity for private GKE nodes)
resource "google_compute_router_nat" "this" {
  name                               = "${var.network_name}-nat"
  router                             = google_compute_router.this.name
  region                             = var.region
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"

  log_config {
    enable = true
    filter = "ERRORS_ONLY"
  }
}

# 5. Firewall Rule: Allow intra-VPC internal communication
resource "google_compute_firewall" "allow_internal" {
  name        = "${var.network_name}-allow-internal"
  network     = google_compute_network.this.name
  description = "Allow internal traffic between nodes, pods and services"

  allow {
    protocol = "tcp"
  }
  allow {
    protocol = "udp"
  }
  allow {
    protocol = "icmp"
  }

  source_ranges = [
    var.subnet_cidr,
    var.pods_cidr,
    var.services_cidr
  ]
}

# 6. Firewall Rule: Allow Google Cloud Health Checks
resource "google_compute_firewall" "allow_health_checks" {
  name        = "${var.network_name}-allow-health-checks"
  network     = google_compute_network.this.name
  description = "Allow Google Cloud Load Balancer health checks"

  allow {
    protocol = "tcp"
    ports    = ["80", "443", "10250", "10256"]
  }

  # Official GCP Health Check Prober IP ranges
  source_ranges = [
    "35.191.0.0/16",
    "130.211.0.0/22"
  ]
}
