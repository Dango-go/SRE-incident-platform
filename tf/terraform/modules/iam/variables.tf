variable "project_id" {
  description = "GCP Project ID"
  type        = string
}

variable "mimir_bucket" {
  description = "GCS bucket name for Mimir"
  type        = string
}

variable "loki_bucket" {
  description = "GCS bucket name for Loki"
  type        = string
}

variable "tempo_bucket" {
  description = "GCS bucket name for Tempo"
  type        = string
}

variable "cnpg_bucket" {
  description = "GCS bucket name for CloudNativePG backups"
  type        = string
}
