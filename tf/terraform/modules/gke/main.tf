# 1. Dedicated Service Account for GKE Nodes
resource "google_service_account" "nodes" {
  account_id   = "${substr(var.cluster_name, 0, 22)}-sa"
  display_name = "GKE Node Service Account for ${var.cluster_name}"
}

# Least-privilege IAM bindings for GKE nodes
locals {
  node_roles = [
    "roles/logging.logWriter",
    "roles/monitoring.metricWriter",
    "roles/monitoring.viewer",
    "roles/artifactregistry.reader",
    "roles/stackdriver.resourceMetadata.writer"
  ]
}

resource "google_project_iam_member" "node_roles" {
  for_each = toset(local.node_roles)
  project  = var.project_id
  role     = each.value
  member   = "serviceAccount:${google_service_account.nodes.email}"
}

# 2. GKE Cluster (VPC-native, Private Nodes, Workload Identity)
resource "google_container_cluster" "this" {
  name     = var.cluster_name
  location = var.regional ? var.region : "${var.region}-${var.zone}"

  network    = var.network_name
  subnetwork = var.subnetwork_name

  remove_default_node_pool = true
  initial_node_count       = 1

  ip_allocation_policy {
    cluster_secondary_range_name  = var.pods_range_name
    services_secondary_range_name = var.services_range_name
  }

  private_cluster_config {
    enable_private_nodes    = true
    enable_private_endpoint = false
    master_ipv4_cidr_block  = var.master_ipv4_cidr_block
  }

  workload_identity_config {
    workload_pool = "${var.project_id}.svc.id.goog"
  }

  addons_config {
    http_load_balancing {
      disabled = false
    }
    horizontal_pod_autoscaling {
      disabled = false
    }
  }

  release_channel {
    channel = var.release_channel
  }

  deletion_protection = false

  lifecycle {
    ignore_changes = [
      initial_node_count,
    ]
  }
}

# 3. GKE Node Pool
resource "google_container_node_pool" "this" {
  name     = "${var.cluster_name}-pool"
  location = google_container_cluster.this.location
  cluster  = google_container_cluster.this.name

  initial_node_count = var.desired_size

  autoscaling {
    min_node_count = var.min_size
    max_node_count = var.max_size
  }

  management {
    auto_repair  = true
    auto_upgrade = true
  }

  node_config {
    machine_type = var.machine_type
    spot         = var.spot
    disk_size_gb = var.disk_size_gb
    disk_type    = "pd-balanced"

    service_account = google_service_account.nodes.email
    oauth_scopes    = ["https://www.googleapis.com/auth/cloud-platform"]

    workload_metadata_config {
      mode = "GKE_METADATA"
    }

    labels = var.labels
    tags   = ["gke-node", var.cluster_name]
  }

  lifecycle {
    ignore_changes = [
      initial_node_count,
    ]
  }
}
