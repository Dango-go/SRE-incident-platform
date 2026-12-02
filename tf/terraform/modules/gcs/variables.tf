variable "bucket_names" {
  type        = list(string)
  description = "List of GCS bucket names to create"
  default     = []
}

variable "region" {
  type        = string
  description = "GCP region or multi-region (e.g. europe-west1 or EU)"
  default     = "europe-west1"
}

variable "storage_class" {
  type        = string
  description = "Storage class of the GCS bucket"
  default     = "STANDARD"
}

variable "versioning_enabled" {
  type        = bool
  description = "Whether to enable object versioning"
  default     = true
}

variable "lifecycle_delete_days" {
  type        = number
  description = "Days after which objects are deleted by lifecycle rule (0 to disable)"
  default     = 0
}

variable "force_destroy" {
  type        = bool
  description = "Whether to allow deleting bucket even if it contains objects"
  default     = false
}

variable "labels" {
  type        = map(string)
  description = "Key-value labels to assign to the buckets"
  default = {
    managed_by = "terragrunt"
    project    = "totemops"
  }
}
