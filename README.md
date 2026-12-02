# TotemOps — SRE Reliability & Observability Platform (GCP GKE)

> **Engineering Thesis:**  
> Reliability of a distributed platform must be **measurable, automated, and empirically proven through controlled failures (Chaos Engineering)**:  
> `CUJ → SLI/SLO (Sloth) → Multi-burn Alert → Argo Rollouts (Canary + Auto-Abort) → Chaos Mesh + k6 (open-model) → reliabilityctl + incident-recorder (A vs A2 vs B) → Error Budget Gate in PR → Postmortem`

For full system design and roadmap details, see [ARCHITECTURE.md](ARCHITECTURE.md) and [PLAN.md](PLAN.md).

---

## 🛠 Tech Stack

1. **Cloud & IaC (GCP-native):** GKE (3 clusters: `mgmt`, `stage`, `prod` in `europe-west1`), GCS, Artifact Registry (GAR), Cloud KMS, GCLB/ILB, GKE Connect Gateway, VPC Peering, Terraform + Terragrunt + Atlantis.
2. **Service Mesh & Traffic:** Istio (Sidecar mode, mTLS STRICT, `VirtualService`, `DestinationRule`, L7 telemetry).
3. **CI/CD & Progressive Delivery:**
   - **CI / DevSecOps:** GitHub Actions (ARC runners у `mgmt`, BuildKit → GAR, Trivy, Cosign + Cloud KMS, Gitleaks, Semgrep, pre-commit).
   - **CD / GitOps:** Argo CD (App-of-apps, ApplicationSets, `ignoreDifferences` for Rollouts) & **Argo Rollouts** (Canary + `AnalysisTemplates` with Empty Vector Guard).
4. **Observability (3-Click Correlation: Metric → Trace → Log):**
   - **Metrics & Exemplars:** `kube-prometheus-stack` (HA, 10d retention, OpenMetrics exemplars) → `remote_write` (`send_exemplars: true`) → **Grafana Mimir** (GCS).
   - **Tracing & Service Graph:** `prometheus_client` + OpenTelemetry SDK → OTel Collector (Tier-1 DaemonSet `spanmetrics` + Tier-2 `tail_sampling`) → **Grafana Tempo** (`service-graphs`, GCS).
   - **Logging:** **Grafana Alloy** (DaemonSet) → **Grafana Loki v3** (TSDB v13, GCS).
5. **SLO-as-Code & Alerting:** **Sloth** (`PrometheusServiceLevel`), Alertmanager HA (2×ILB + `web.config` mTLS), Slack, external Dead Man's Switch (`healthchecks.io`).
6. **Data & State:** **CloudNativePG** (PostgreSQL HA + PgBouncer, GCS backups), **Redis**, **Apache Kafka** (Strimzi).
7. **Chaos & Reliability Tooling (Python):** **Chaos Mesh**, **k6-operator** (open-model `constant-arrival-rate`), **`reliabilityctl`** (Typer CLI), **`incident-recorder`** (lightweight FastAPI webhook recorder), plus Post-Core Extension **`incident-engine`** (`EXT-01`–`EXT-03`).

---

## Visual Architecture

```text
                        Cloud DNS / Cloud Load Balancing (GCLB)
                                             │
                 ┌───────────────────────────┴───────────────────────────┐
                 ▼                                                       ▼
┌─────────────────────────────────┐                     ┌─────────────────────────────────┐
│       GKE MGMT КЛАСТЕР          │                     │    GKE STAGE ТА PROD КЛАСТЕРИ   │
│       totemops-mgmt-gke         │                     │  totemops-stage-gke / prod-gke  │
│                                 │                     │                                 │
│ • Argo CD (Root GitOps)         │──(Connect GW / NAT)►│ • GKE Control Plane (API)       │
│ • Atlantis & ARC (GH Runners)   │                     │ • 7 FastAPI мікросервісів       │
│ • Grafana (Dashboards/Correl.)  │                     │ • Istio Service Mesh (mTLS)     │
│ • Grafana Mimir (LTS Metrics)   │◄──(remote_write)────│ • Argo Rollouts (Canary + CRD)  │
│ • Grafana Loki v3               │◄──(push via Alloy)──│ • CloudNativePG (Postgres HA)   │
│ • Grafana Tempo (+ svc-graphs)  │◄──(OTLP Tier-1/2)───│ • Prometheus HA + Sloth Rules   │
│ • Alertmanager HA (2×ILB + mTLS)│◄──(re-sent evals)───│ • Redis & Kafka (Strimzi)       │
│ • incident-recorder (lightweight)◄──(alert webhooks)──│ • Grafana Alloy (DaemonSet)     │
│                                 │                     │ • OTel Collector (Tier-1/2)     │
│ [Extension-only: Incident Engine│                     │ • Chaos Mesh & k6-operator*     │
│  + Incident DB CNPG — див. §9]  │                     │                                 │
└────────────────┬────────────────┘                     └─────────────────────────────────┘
                 │                                       * Chaos Mesh лише у stage; k6 у prod
                 │ Watchdog heartbeat (60s)                генерує низький фоновий трафік (1–2 RPS)
                 ├──► Зовнішній Dead Man's Switch
                 │    (healthchecks.io)
                 ▼
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                             GOOGLE CLOUD STORAGE (GCS, europe-west1)                    │
│ • totemops-tf-state-europe-west1  — віддалений state Terraform / Terragrunt             │
│ • totemops-mimir-sre-mgmt-2026    — довготривалі TSDB блоки метрик Mimir                │
│ • totemops-loki-sre-mgmt-2026     — індекси TSDB v13 та чанки логів Loki                │
│ • totemops-tempo-sre-mgmt-2026    — розподілені трейси Grafana Tempo                    │
│ • totemops-cnpg-sre-mgmt-2026     — WAL-архіви та бекапи CloudNativePG PostgreSQL       │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 🏛️ Applications (7 Microservices)

| Service | Port | Storage | CUJ | Responsibility |
| :--- | :--- | :--- | :--- | :--- |
| `bff-customer` | 8022 | Redis | `cuj-1`, `cuj-2` | Edge BFF/Gateway: auth/JWT, cart, catalog proxy, checkout Saga entry, order status & WS GPS proxy |
| `catalog` | 8002 | PostgreSQL | `cuj-1` | Restaurants, menus, dynamic pricing & promo codes (`TOTEM10`), customer reviews |
| `order` | 8014 | PostgreSQL | `cuj-1` | Core Saga orchestrator (fan-out to `catalog`, `inventory`, `payment`, `tracking`), fraud rules, state machine |
| `inventory` | 8005 | PostgreSQL | `cuj-1` | Stock tracking, checkout reservation locking, commit / release |
| `payment` | 8006 | PostgreSQL | `cuj-1` | Idempotent payment processing, `422` (business decline) vs `500` (SLI error) |
| `tracking` | 8008 | Redis | `cuj-2` | Live courier GPS telemetry, Haversine dispatch matching, ETA calculation |
| `notification` | 8011 | PostgreSQL + Kafka | `cuj-3` | Asynchronous notification dispatch (PUSH/SMS) & audit event sink |

All 7 services implement Kubernetes probes (`/healthz`, `/readyz`) and fallback locally to SQLite (`DATABASE_URL` defaults to `sqlite:///./<service>.db`).

---

## Cloud & IaC
В терагрант реалізовано три середовища: stage, mgmt, prod.

Atlantis — бот у GitHub: коли ти відкриваєш PR зі змінами інфраструктури, Atlantis автоматично запускає terragrunt plan і пише результат у коментар, а після апруву робить apply.

Кожен кластер живе у своїй окремій приватній VPC. 
- mgmt-vpc: 10.10.0.0/16
- stage-vpc: 10.20.0.0/16
- prod-vpc: 10.30.0.0/16

Створена одна підмережа приймає відразу конкретну маску (10.x.x.x/16).
Діапазони різні щоб маршрутизація не зламалася. Непересічні CIDR дозволяють напряму з'єднати мережі. 

Задіяний VPC Peering для приватного трафіку між всіма кластерами в середовищах. 
Через цей міст іде data-plane трафік (телеметрія та алерти):
Prometheus зі stage/prod шле метрики в Mimir у mgmt (remote_write).
Grafana Alloy шле логи в Loki у mgmt.
OTel Collector шле трейси в Tempo у mgmt.
Prometheus шле алерти на внутрішні балансувальники (ILB) Alertmanager у mgmt.

При цьому stage і prod не мають пірингу між собою (stage ↔ prod ізольовані).

GKE Control Plane фізично живе не у VPC проєкту а підключений з іншої VPC через VPC Peering. VPC Peering у GCP не транзитивний. Тому щоб mgmt-кластер в якому арго міг куревувати stage і prod одночасно в проєкт задіяний GKE Connect Gateway.

Також використані GCS для збереження даних, метрик, Artifact Registry для збереження імеджів, Cloud KMS для підписів контейнерних образів, External GCLB для вхідного трафіку від користувачів в stage/prod та для опціонального доступу до UI інстурментів в mgmt кластері, Internal LB для приватного трафіку всередині VPC Peering між кластерами (stage/prod → mgmt), VPC Peering для налаштування трафіку між мережами кожного кластеру, Workload Identity

**Всі компоненти які піднімаються в проєкті:**

- **Global / Shared (поза VPC):**
      - 5 Buckets (GCS), трафік через Private Google Access на підмережі:
            - `totemops-loki-sre-mgmt-2026` (логи Loki)
            - `totemops-tempo-sre-mgmt-2026` (трейси Tempo)
            - `totemops-mimir-sre-mgmt-2026` (метрики Mimir)
            - `totemops-cnpg-sre-mgmt-2026` (бекапи CloudNativePG)
            - `totemops-tf-state-europe-west1` (Terraform State)
      - Artifact Registry (GAR) — Docker-репозиторій для мікросервісів та інструментів
      - Cloud KMS (KeyRing + CryptoKey) — підпис образів через Cosign
      - GKE Fleet + Connect Gateway (доступ Argo CD з `mgmt` до Control Plane `stage`/`prod`)
      - IAM & Workload Identity (GSA + прив'язки для Mimir, Loki, Tempo, CNPG, CI/CD runners, Argo CD)
      - GCP APIs (`container`, `compute`, `artifactregistry`, `cloudkms`, `gkehub`, `connectgateway`, `iam`)

- **Management (`mgmt-vpc` — `10.10.0.0/16`):**
      - Subnet (Nodes + secondary ranges для Pods і Services)
      - Cloud Router + Cloud NAT (вихід приватних нод в інтернет)
      - 2 VPC Network Peering (`mgmt ↔ stage` та `mgmt ↔ prod`)
      - Firewall Rules (дозволи на приватний трафік від `stage`/`prod` до Internal LB у `mgmt`: Mimir, Loki, Tempo, Alertmanager)
      - GKE-кластер `mgmt-gke-project-sre-slo-platform` — 2–5 нод (desired 3), regular VMs (mgmt/gke)

- **Stage (`stage-vpc` — `10.20.0.0/16`):**
      - Subnet (Nodes + secondary ranges для Pods і Services)
      - Cloud Router + Cloud NAT (вихід приватних нод в інтернет)
      - VPC Network Peering (`stage ↔ mgmt`; ізольований від `prod`)
      - GKE-кластер `stage-gke-project-sre-slo-platform` — 2–6 нод (desired 3), Spot VMs (stage/gke)

- **Prod (`prod-vpc` — `10.30.0.0/16`):**
      - Subnet (Nodes + secondary ranges для Pods і Services)
      - Cloud Router + Cloud NAT (вихід приватних нод в інтернет)
      - VPC Network Peering (`prod ↔ mgmt`; ізольований від `stage`)
      - GKE-кластер `prod-gke-project-sre-slo-platform` — 3–10 нод (desired 3), regular VMs

---

## Service Mesh & Ingress
Istio (Sidecar mode, mTLS STRICT, Gateway, VirtualService, DestinationRule, L7 telemetry), GKE Ingress (GCLB) 

---

## CI/CD
GitHub Actions (ARC runners + BuildKit), Atlantis (Terragrunt PR Ops), Argo CD (App-of-apps, ApplicationSets), Argo Rollouts 

---

## Observability


---

## SLO & Alerting

---

## Data & State

---

## Chaos & Load Testing

---

## 🚀 Command & scripts to running

### 1. Install dependencies
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### 2. Run End-to-End Smoke Test
Starts all 7 FastAPI microservices concurrently, verifies `/healthz` and `/readyz`, runs auth, catalog, cart, checkout Saga (`CUJ-1`), partner order lifecycle, tracking/ETA (`CUJ-2`), cancellation/refund rules, reviews, and audit events:
```bash
.venv/bin/python scripts/smoke_test.py
```

### 3. Build Container Image for Any Service
The root `Dockerfile` injects `libs/telemetry.py` and the target service via `SERVICE`:
```bash
docker build --build-arg SERVICE=order -t totemops-order:latest .
docker build --build-arg SERVICE=bff-customer -t totemops-bff-customer:latest .
```

### 4. Validate Kubernetes Overlays
```bash
kubectl kustomize cluster/apps/overlays/stage > /dev/null
kubectl kustomize cluster/apps/overlays/prod > /dev/null
```
