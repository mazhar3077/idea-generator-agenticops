# Kubernetes Deployment Inventory (`idea-validator` Namespace)

**Target Cluster:** `kind` or `k3d` with **Calico CNI** (verifiably enforces `NetworkPolicy`)  
**Namespace:** `idea-validator`  
**Probes:** Every HTTP service exposes `/health` (`livenessProbe`) and `/ready` (`readinessProbe`).  
**Resources:** CPU and memory `requests` and `limits` tuned from observed `kubectl top pods -n idea-validator` measurements.  
**Rollout Policy:** `RollingUpdate` with `maxUnavailable: 0`, verified via `kubectl rollout status` and `kubectl rollout undo`.

---

## 1. Stateless Deployments & Services (14 Deployments)

| K8s Deployment & Service | Module | Image | Probes | Scaling / Special Policy |
|---|---|---|---|---|
| `ui` | M1 (Web UI) | `idea-ui:<sha>` | `/health`, `/ready` (`8080`) | Ingress path `/` |
| `gateway` | M1 (API Gateway) | `idea-gateway:<sha>` | `/health`, `/ready` (`8000`) | **HPA** (`minReplicas: 1`, `maxReplicas: 4`, CPU target 70%), Ingress `/api` |
| `profile-cache` | M2 (Data & Cache) | `idea-profile-cache:<sha>` | `/health`, `/ready` (`8000`) | Connects to `postgres` & `redis` |
| `orchestrator` | M3 | `idea-orchestrator:<sha>` | `/health`, `/ready` (`8000`) | Internal ClusterIP only |
| `scouts` | M4 | `idea-scouts:<sha>` | `/health`, `/ready` (`8000`) | On-demand scouting; egress allowed ONLY to `tool-layer` |
| `tool-layer` | M5 | `idea-tool-layer:<sha>` | `/health`, `/ready` (`8000`) | **Sole pod with external HTTPS egress** in `NetworkPolicy` |
| `knowledge-base` | M6 | `idea-knowledge-base:<sha>` | `/health`, `/ready` (`8000`) | Connects to `qdrant` & `postgres` |
| `niche-analyst` | M7 | `idea-niche-analyst:<sha>` | `/health`, `/ready` (`8000`) | Reads KB & writes niche series |
| `ideation` | M8 | `idea-ideation:<sha>` | `/health`, `/ready` (`8000`) | Dedicated Deployment (separate from M9) |
| `validators` | M9 | `idea-validators:<sha>` | `/health`, `/ready` (`8000`) | Dedicated Deployment (separate from M8); calls M10 & M6 |
| `scoring-model` | M10 | `idea-scoring-model:<sha>` | `/health`, `/ready` (`8000`) | Mounts `model-weights-pvc` (GGUF Q4_K_M) |
| `verdict-engine` | M11 | `idea-verdict-engine:<sha>` | `/health`, `/ready` (`8000`) | Mounts `ConfigMap/verdict-config` |
| `critic` | M12 | `idea-critic:<sha>` | `/health`, `/ready` (`8000`) | Internal ClusterIP only |
| `agenticops` | M13 | `idea-agenticops:<sha>` | `/health`, `/ready` (`8000`) | Mounts `traces-pvc` & `eval-results-pvc`; serves `/metrics` |

---

## 2. StatefulSets & PersistentVolumeClaims

| Resource | Module | Backing Storage | Purpose |
|---|---|---|---|
| `StatefulSet/postgres` + `postgres-pvc` | M2, M6, M7 | PersistentVolumeClaim (`5Gi`) | Users, profiles, ideas, versions, verdicts, scores, approvals, traces_index, KB cards/niches |
| `StatefulSet/redis` + `redis-pvc` | M2, M5 | PersistentVolumeClaim (`1Gi`) | Versioned verdict/retrieval cache + M5 request cache |
| `StatefulSet/qdrant` + `qdrant-pvc` | M6 | PersistentVolumeClaim (`5Gi`) | Dense vector index (`all-MiniLM-L6-v2`) with payload metadata |
| `PVC/model-weights-pvc` | M10 | PersistentVolumeClaim (`3Gi`) | Stores merged/quantized `Qwen2.5-1.5B-Instruct` GGUF artifact |
| `PVC/traces-pvc` | M13 | PersistentVolumeClaim (`2Gi`) | Append-only JSONL run traces (`traces/*.jsonl`) |
| `PVC/data-snapshots-pvc` | M6i | PersistentVolumeClaim (`2Gi`) | Offline snapshots of raw/processed KB cards + eval datasets/results |

---

## 3. Jobs & CronJobs

| Resource | Kind | Module | Schedule / Trigger | Purpose |
|---|---|---|---|---|
| `db-migrate` | `Job` | M2 | Pre-deploy / release | Runs `alembic upgrade head` against Postgres |
| `model-import` | `Job` | M10 | One-time / model update | Downloads release GGUF artifact into `model-weights-pvc` with SHA256 verify |
| `kb-initial-ingest` | `Job` | M6i | Initial setup / manual | Ingests >= 1,500 deduplicated cards from >= 3 sources + snapshot |
| `kb-scheduled-ingest` | `CronJob` | M6i | `0 2 * * *` (daily) | Incremental ingestion + freshness & drift report trigger |
| `scout-hn` | `CronJob` | M4 | `0 */6 * * *` | Scheduled Hacker News API collection via `tool-layer` |
| `scout-github` | `CronJob` | M4 | `15 */6 * * *` | Scheduled GitHub REST API collection via `tool-layer` |
| `scout-reddit` | `CronJob` | M4 | `30 */6 * * *` | Scheduled Reddit/YC collection via `tool-layer` |
| `eval-harness` | `Job` | M13 | Manual / Jenkins nightly | Runs labelled evaluation set, outputs confusion matrix & behaviour checks |

---

## 4. Platform Control-Plane Resources (M14)

| Resource | Manifest Directory | Contents / Rules |
|---|---|---|
| `Namespace/idea-validator` | `k8s/namespace.yaml` | Target isolated project namespace |
| `ConfigMap/verdict-config` | `k8s/configmaps/` | Weights (`startup`, `portfolio`, `course_project`), `T_go`, `T_no`, `floor`, `team_coordination_factor` (`0.75`), `confidence_threshold` |
| `ConfigMap/rubrics-config` | `k8s/configmaps/` | Versioned rubric references (`demand_pain@v1`..`learning@v1`) |
| `ConfigMap/budgets-config` | `k8s/configmaps/` | Per-run limits (`max_tokens`, `max_pages`, `max_steps`, `max_cost_usd`) |
| `ConfigMap/app-config` | `k8s/configmaps/` | Internal service URLs + runtime `API_BASE_URL` for `ui` |
| `Secret/app-secrets` | `k8s/secrets/` (template only; never commit real keys) | `POSTGRES_PASSWORD`, `JWT_SECRET`, `HOSTED_LLM_API_KEY`, optional `GITHUB_TOKEN` / `REDDIT_SECRET` |
| `Ingress/idea-ingress` | `k8s/ingress/` | Single external entry point routing `/` -> `ui:8080` and `/api` -> `gateway:8000` |
| `NetworkPolicy/default-deny-egress` | `k8s/network-policies/` | Denies all egress in `idea-validator` by default |
| `NetworkPolicy/allow-dns` | `k8s/network-policies/` | Allows UDP/TCP `53` to `kube-dns` / `coredns` |
| `NetworkPolicy/allow-internal` | `k8s/network-policies/` | Allows pod-to-pod traffic strictly within `idea-validator` |
| `NetworkPolicy/allow-tool-layer-egress` | `k8s/network-policies/` | Allows TCP `443` external internet egress **ONLY** for pods matching `app: tool-layer` (M5) |
