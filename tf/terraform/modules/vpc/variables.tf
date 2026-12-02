variable "network_name" {
  type        = string
  description = "Name of the VPC network"
}

variable "region" {
  type        = string
  description = "GCP Region for the subnetwork and Cloud NAT"
  default     = "europe-west1"
}

variable "routing_mode" {
  type        = string
  description = "Network routing mode (REGIONAL or GLOBAL)"
  default     = "REGIONAL"
}

variable "subnet_cidr" {
  type        = string
  description = "Primary IP range for the subnetwork (GKE nodes)"
  default     = "10.10.0.0/20"
}

variable "pods_range_name" {
  type        = string
  description = "Name of the secondary range for GKE Pods"
  default     = "gke-pods"
}

variable "pods_cidr" {
  type        = string
  description = "Secondary IP range for GKE Pods"
  default     = "10.100.0.0/16"
}

variable "services_range_name" {
  type        = string
  description = "Name of the secondary range for GKE Services"
  default     = "gke-services"
}

variable "services_cidr" {
  type        = string
  description = "Secondary IP range for GKE Services"
  default     = "10.101.0.0/20"
}
