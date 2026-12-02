#!/usr/bin/env bash
# TotemOps — Management Cluster Bootstrap & Deployment Script
# Target: GCP GKE (totemops-mgmt-gke)

set -euo pipefail

if ! command -v pre-commit &> /dev/null; then
    echo "pre-commit is not installed. Skipping pre-commit hook installation."
else
    pre-commit install || true
fi

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLATFORM_DIR="${ROOT_DIR}/cluster/platform"
GKE_TF_DIR="${ROOT_DIR}/tf/terragrunt/mgmt/gke"

CYAN='\033[0;36m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

log_info()    { echo -e "${CYAN}[INFO]${NC} $1"; }
log_success() { echo -e "${GREEN}[SUCCESS]${NC} $1"; }
log_warn()    { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error()   { echo -e "${RED}[ERROR]${NC} $1"; }

read -r -p "Enter GCP Project ID [or set GCP_PROJECT_ID env]: " INPUT_PROJECT
GCP_PROJECT_ID="${INPUT_PROJECT:-${GCP_PROJECT_ID:-}}"
if [[ -z "${GCP_PROJECT_ID}" ]]; then
  GCP_PROJECT_ID="$(gcloud config get-value project 2>/dev/null || true)"
fi
if [[ -z "${GCP_PROJECT_ID}" ]]; then
  log_error "GCP_PROJECT_ID is required."
  exit 1
fi
export GCP_PROJECT_ID

read -r -p "Enter GCP Region [Enter for europe-west1]: " GCP_REGION
GCP_REGION="${GCP_REGION:-europe-west1}"
export GCP_REGION

# ------------------------------------------------------------------------------
# 0. Infrastructure Sync (Terragrunt / Terraform)
# ------------------------------------------------------------------------------
read -r -p "Apply Terragrunt infrastructure for mgmt cluster first? [y/N]: " APPLY_TF
if [[ "${APPLY_TF}" =~ ^[Yy]$ ]]; then
  log_info "Applying mgmt infrastructure via Terragrunt..."
  terragrunt run-all apply --terragrunt-non-interactive --terragrunt-working-dir "${ROOT_DIR}/tf/terragrunt/mgmt"
  log_success "Terragrunt mgmt infrastructure applied successfully!"
fi

DETECTED_CLUSTER=$(terragrunt --terragrunt-working-dir "${GKE_TF_DIR}" output -raw cluster_name 2>/dev/null || true)
DEFAULT_CLUSTER="${DETECTED_CLUSTER:-totemops-mgmt-gke}"

read -r -p "Enter GKE cluster name [Enter for ${DEFAULT_CLUSTER}]: " CLUSTER_NAME
CLUSTER_NAME="${CLUSTER_NAME:-${DEFAULT_CLUSTER}}"

log_info "Updating kubeconfig for GKE cluster '${CLUSTER_NAME}' in '${GCP_REGION}'..."
gcloud container clusters get-credentials "${CLUSTER_NAME}" \
  --region "${GCP_REGION}" \
  --project "${GCP_PROJECT_ID}"

log_info "Verifying Kubernetes cluster connectivity..."
if ! kubectl cluster-info >/dev/null 2>&1; then
  log_error "Unable to connect to GKE cluster '${CLUSTER_NAME}'."
  exit 1
fi
log_success "Connected to cluster: $(kubectl config current-context)"

# ------------------------------------------------------------------------------
# 1. Helm Repositories Registration & Sync
# ------------------------------------------------------------------------------
log_info "Updating Helm repositories..."
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts >/dev/null 2>&1 || true
helm repo add argo https://argoproj.github.io/argo-helm >/dev/null 2>&1 || true
helm repo add runatlantis https://runatlantis.github.io/helm-charts >/dev/null 2>&1 || true
helm repo add grafana https://grafana.github.io/helm-charts >/dev/null 2>&1 || true
helm repo update
log_success "Helm repositories synchronized!"

# ------------------------------------------------------------------------------
# 2. StorageClass (GKE PD CSI)
# ------------------------------------------------------------------------------
log_info "Applying GKE StorageClass (totem-ssd)..."
kubectl apply -f "${PLATFORM_DIR}/sc/sc.yaml"
log_success "StorageClass applied!"

# ------------------------------------------------------------------------------
# 3. Observability: kube-prometheus-stack (deployed before Argo CD for CRDs)
# ------------------------------------------------------------------------------
log_info "Deploying kube-prometheus-stack..."
helm upgrade --install monitoring prometheus-community/kube-prometheus-stack \
  --namespace monitoring \
  --create-namespace \
  --values "${PLATFORM_DIR}/observability/prometheus/custom.yaml"
log_success "Prometheus Stack deployed!"

# ------------------------------------------------------------------------------
# 4. GitOps Engine: Argo CD
# ------------------------------------------------------------------------------
log_info "Deploying Argo CD..."
helm upgrade --install argocd argo/argo-cd \
  --namespace argocd \
  --create-namespace \
  --values "${PLATFORM_DIR}/argocd/custom.yaml"
log_success "Argo CD deployed!"

# ------------------------------------------------------------------------------
# 5. IaC Automation: Atlantis
# ------------------------------------------------------------------------------
log_info "Deploying Atlantis..."
helm upgrade --install atlantis runatlantis/atlantis \
  --namespace atlantis \
  --create-namespace \
  --values "${PLATFORM_DIR}/atlantis/custom.yaml"
log_success "Atlantis deployed!"

# ------------------------------------------------------------------------------
# 6. Central Observability Backends (Loki, Tempo, Mimir)
# ------------------------------------------------------------------------------
log_info "Deploying Grafana Loki..."
helm upgrade --install loki grafana/loki \
  --namespace monitoring \
  --create-namespace \
  --values "${PLATFORM_DIR}/observability/loki/custom.yaml"
log_success "Loki deployed!"

log_info "Deploying Grafana Tempo..."
helm upgrade --install tempo grafana/tempo \
  --namespace monitoring \
  --create-namespace \
  --values "${PLATFORM_DIR}/observability/tempo/custom.yaml"
log_success "Tempo deployed!"

if [[ -f "${PLATFORM_DIR}/observability/mimir/custom.yaml" ]]; then
  log_info "Deploying Grafana Mimir..."
  helm upgrade --install mimir grafana/mimir-distributed \
    --namespace monitoring \
    --create-namespace \
    --values "${PLATFORM_DIR}/observability/mimir/custom.yaml"
  log_success "Mimir deployed!"
else
  log_warn "Skipping Mimir: ${PLATFORM_DIR}/observability/mimir/custom.yaml not created yet."
fi

echo -e "\n=============================================================================="
log_success "TOTEMOPS MGMT GKE CLUSTER BOOTSTRAPPED SUCCESSFULLY!"
echo -e "==============================================================================\n"
echo -e "${CYAN}Useful commands:${NC}"
echo "   Argo CD UI:  kubectl port-forward svc/argocd-server -n argocd 8080:80"
echo "   Grafana UI:  kubectl port-forward svc/monitoring-grafana -n monitoring 3000:80"
