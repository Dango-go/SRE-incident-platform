output "cluster_id" {
  value       = google_container_cluster.this.id
  description = "The ID of the GKE cluster"
}

output "cluster_name" {
  value       = google_container_cluster.this.name
  description = "The name of the GKE cluster"
}

output "cluster_endpoint" {
  value       = google_container_cluster.this.endpoint
  description = "The IP address of the GKE cluster control plane"
}

output "cluster_ca_certificate" {
  value       = google_container_cluster.this.master_auth[0].cluster_ca_certificate
  description = "The public CA certificate for the cluster"
  sensitive   = true
}

output "node_service_account_email" {
  value       = google_service_account.nodes.email
  description = "Service Account email used by the GKE worker nodes"
}

output "node_pool_id" {
  value       = google_container_node_pool.this.id
  description = "The ID of the node pool"
}
