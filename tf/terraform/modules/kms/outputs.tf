output "key_ring_id" {
  value       = google_kms_key_ring.this.id
  description = "Identifier of the created KMS Keyring"
}

output "crypto_key_id" {
  value       = google_kms_crypto_key.this.id
  description = "Identifier of the created KMS CryptoKey"
}

output "crypto_key_name" {
  value       = google_kms_crypto_key.this.name
  description = "Name of the created KMS CryptoKey"
}
