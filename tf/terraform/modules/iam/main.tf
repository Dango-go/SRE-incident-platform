locals {
  wi_pool = "${var.project_id}.svc.id.goog"
}

# 1. Mimir (mgmt)
resource "google_service_account" "mimir" {
  account_id   = "totemops-mimir-sa" # totemops-mimir-sa@<PROJECT_ID>.iam.gserviceaccount.com
  display_name = "TotemOps Mimir Workload Identity SA"
}

resource "google_storage_bucket_iam_member" "mimir_gcs" {
  bucket = var.mimir_bucket
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${google_service_account.mimir.email}"
}

resource "google_service_account_iam_member" "mimir_wi" {
  service_account_id = google_service_account.mimir.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "serviceAccount:${local.wi_pool}[monitoring/mimir]"
}

# 2. Loki (mgmt)
resource "google_service_account" "loki" {
  account_id   = "totemops-loki-sa"
  display_name = "TotemOps Loki Workload Identity SA"
}

resource "google_storage_bucket_iam_member" "loki_gcs" {
  bucket = var.loki_bucket
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${google_service_account.loki.email}"
}

resource "google_service_account_iam_member" "loki_wi" {
  service_account_id = google_service_account.loki.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "serviceAccount:${local.wi_pool}[monitoring/loki]"
}

# 3. Tempo (mgmt)
resource "google_service_account" "tempo" {
  account_id   = "totemops-tempo-sa"
  display_name = "TotemOps Tempo Workload Identity SA"
}

resource "google_storage_bucket_iam_member" "tempo_gcs" {
  bucket = var.tempo_bucket
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${google_service_account.tempo.email}"
}

resource "google_service_account_iam_member" "tempo_wi" {
  service_account_id = google_service_account.tempo.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "serviceAccount:${local.wi_pool}[monitoring/tempo]"
}

# 4. CloudNativePG (stage & prod)
resource "google_service_account" "cnpg" {
  account_id   = "totemops-cnpg-sa"
  display_name = "TotemOps CNPG Backup Workload Identity SA"
}

resource "google_storage_bucket_iam_member" "cnpg_gcs" {
  bucket = var.cnpg_bucket
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${google_service_account.cnpg.email}"
}

resource "google_service_account_iam_member" "cnpg_wi" {
  for_each = toset([
    "serviceAccount:${local.wi_pool}[totem-stage/cnpg-postgres]",
    "serviceAccount:${local.wi_pool}[totem-prod/cnpg-postgres]"
  ])
  service_account_id = google_service_account.cnpg.name
  role               = "roles/iam.workloadIdentityUser"
  member             = each.value
}

# 5. CI/CD ARC Runners (mgmt)
resource "google_service_account" "cicd" {
  account_id   = "totemops-cicd-sa"
  display_name = "TotemOps GitHub ARC Runners SA"
}

resource "google_project_iam_member" "cicd_roles" {
  for_each = toset([
    "roles/artifactregistry.writer",
    "roles/cloudkms.signerVerifier"
  ])
  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.cicd.email}"
}

resource "google_service_account_iam_member" "cicd_wi" {
  service_account_id = google_service_account.cicd.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "serviceAccount:${local.wi_pool}[arc-runners/arc-runner-sa]"
}

# 6. Argo CD (mgmt -> Connect Gateway -> stage/prod)
resource "google_service_account" "argocd" {
  account_id   = "totemops-argocd-sa"
  display_name = "TotemOps Argo CD Connect Gateway SA"
}

resource "google_project_iam_member" "argocd_roles" {
  for_each = toset([
    "roles/gkehub.gatewayEditor",
    "roles/container.admin"
  ])
  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.argocd.email}"
}

resource "google_service_account_iam_member" "argocd_wi" {
  for_each = toset([
    "serviceAccount:${local.wi_pool}[argocd/argocd-application-controller]",
    "serviceAccount:${local.wi_pool}[argocd/argocd-server]"
  ])
  service_account_id = google_service_account.argocd.name
  role               = "roles/iam.workloadIdentityUser"
  member             = each.value
}
