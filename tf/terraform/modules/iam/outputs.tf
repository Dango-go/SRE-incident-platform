output "mimir_sa_email" {
  value = google_service_account.mimir.email
}

output "loki_sa_email" {
  value = google_service_account.loki.email
}

output "tempo_sa_email" {
  value = google_service_account.tempo.email
}

output "cnpg_sa_email" {
  value = google_service_account.cnpg.email
}

output "cicd_sa_email" {
  value = google_service_account.cicd.email
}

output "argocd_sa_email" {
  value = google_service_account.argocd.email
}
