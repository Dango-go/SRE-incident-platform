output "network_id" {
  value       = google_compute_network.this.id
  description = "The ID of the VPC network"
}

output "network_name" {
  value       = google_compute_network.this.name
  description = "The name of the VPC network"
}

output "network_self_link" {
  value       = google_compute_network.this.self_link
  description = "The URI of the VPC network"
}

output "subnetwork_id" {
  value       = google_compute_subnetwork.this.id
  description = "The ID of the subnetwork"
}

output "subnetwork_name" {
  value       = google_compute_subnetwork.this.name
  description = "The name of the subnetwork"
}

output "subnetwork_self_link" {
  value       = google_compute_subnetwork.this.self_link
  description = "The URI of the subnetwork"
}

output "pods_range_name" {
  value       = var.pods_range_name
  description = "The name of the secondary range for pods"
}

output "services_range_name" {
  value       = var.services_range_name
  description = "The name of the secondary range for services"
}
