output "bucket_names" {
  value       = [for b in google_storage_bucket.this : b.name]
  description = "Names of the created GCS buckets"
}

output "bucket_urls" {
  value       = { for name, b in google_storage_bucket.this : name => b.url }
  description = "Map of bucket names to gs:// URLs"
}

output "bucket_self_links" {
  value       = { for name, b in google_storage_bucket.this : name => b.self_link }
  description = "Map of bucket names to self_links"
}
