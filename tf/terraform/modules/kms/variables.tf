variable "keyring_name" {
  type        = string
  description = "Name of the KMS Keyring"
}

variable "key_name" {
  type        = string
  description = "Name of the KMS CryptoKey"
}

variable "region" {
  type        = string
  description = "GCP Region for the KMS Keyring"
  default     = "europe-west1"
}

variable "rotation_period" {
  type        = string
  description = "Every that period key is rotated (in seconds with trailing 's')"
  default     = "7776000s" # 90 days
}