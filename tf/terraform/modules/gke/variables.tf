variable "project_id" {
  type        = string
  description = "GCP Project ID"
}

variable "cluster_name" {
  type        = string
  description = "Name of the GKE cluster"
}

variable "region" {
  type        = string
  description = "GCP Region for GKE"
  default     = "europe-west1"
}

variable "zone" {
  type        = string
  description = "GCP Zone if regional=false"
  default     = "b"
}

variable "regional" {
  type        = bool
  description = "Whether to create a regional (HA control plane across 3 zones) or zonal cluster"
  default     = false
}

variable "network_name" {
  type        = string
  description = "Name of the VPC network"
}

variable "subnetwork_name" {
  type        = string
  description = "Name of the subnetwork"
}

variable "pods_range_name" {
  type        = string
  description = "Name of secondary IP range for Pods"
}

variable "services_range_name" {
  type        = string
  description = "Name of secondary IP range for Services"
}

variable "master_ipv4_cidr_block" {
  type        = string
  description = "Dedicated /28 CIDR block for GKE control plane"
  default     = "172.16.0.0/28"
}

variable "release_channel" {
  type        = string
  description = "GKE release channel (RAPID, REGULAR, STABLE)"
  default     = "REGULAR"
}

variable "machine_type" {
  type        = string
  description = "Compute Engine machine type for worker nodes (e.g. e2-standard-2, e2-standard-4)"
  default     = "e2-standard-2"
}

variable "spot" {
  type        = bool
  description = "Whether to use Spot VMs for worker nodes"
  default     = false
}

variable "disk_size_gb" {
  type        = number
  description = "Disk size for worker nodes in GB"
  default     = 50
}

variable "min_size" {
  type        = number
  description = "Minimum node count for autoscaling"
  default     = 1
}

variable "max_size" {
  type        = number
  description = "Maximum node count for autoscaling"
  default     = 5
}

variable "desired_size" {
  type        = number
  description = "Desired/initial node count"
  default     = 2
}

variable "labels" {
  type        = map(string)
  description = "Labels to apply to node pool"
  default     = {}
}
