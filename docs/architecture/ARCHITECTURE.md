# Architecture & Technology Selection — Idea Generator with GO / NO-GO

**Course:** CS4032 Software Construction and Development  
**Authoritative Specs:** `Semester_Project_Description.pdf`, `Semester_Project_Guide.pdf`  
**Kubernetes Namespace:** `idea-validator`  
**GitHub Repository:** `mazhar3077/idea-generator-agenticops` (Private)

---

## 1. Architectural Principle: One Deployable Unit Per Module

Per `Semester_Project_Description.pdf` (Sections 1.2 & 4) and `Semester_Project_Guide.pdf` (Section 4.1), **every module runs as its own deployable unit with its own Dockerfile and Kubernetes workload**:
- **M8 (`services/ideation`)** and **M9 (`services/validators`)** are **separate deployable services with separate Dockerfiles and Kubernetes Deployments/Services**.
- **M4 (`services/scouts`)** and **M6i (`jobs/ingestion`)** are **separate deployable units with separate Dockerfiles** (on-demand/CronJob scouts vs. batch KB ingestion Job/CronJob).
- **M13 (`services/agenticops`)** and **Evaluation Harness (`jobs/evaluation`)** are **separate deployable units with separate Dockerfiles**.
- **M1 (`services/ui` + `services/gateway`)** separates the static/SPA frontend (`ui`) and API Gateway (`gateway`), while **M2** consists of the PostgreSQL & Redis stateful units, Alembic migration job (`jobs/migrations`), and the layered `routes/ -> services/ -> repositories/` data/cache access tier.

See [DOCKER_INVENTORY.md](file:///c:/Users/HP/Desktop/SCD_project/docs/architecture/DOCKER_INVENTORY.md) and [K8S_INVENTORY.md](file:///c:/Users/HP/Desktop/SCD_project/docs/architecture/K8S_INVENTORY.md) for the complete container and Kubernetes resource inventories.

---

## 2. Technology Selection & Rationale

| Module | Directory | Selected Technology | Deployment Artifact |
|---|---|---|---|
| **M1 Web UI** | `services/ui` | React 18 + TypeScript + Vite + Tailwind CSS + Nginx (non-root) | `services/ui/Dockerfile` -> K8s `Deployment/ui` |
| **M1 API Gateway** | `services/gateway` | Python 3.12 + FastAPI + JWT + SlowAPI + SSE | `services/gateway/Dockerfile` -> K8s `Deployment/gateway` (+ HPA) |
| **M2 Profile, Session & Cache** | `services/gateway/src/{routes,services,repositories}`, `jobs/migrations` | PostgreSQL 16 + Redis 7 + SQLAlchemy 2 + Alembic | `StatefulSet/postgres`, `StatefulSet/redis`, `jobs/migrations/Dockerfile` -> K8s `Job/db-migrate` |
| **M3 Orchestrator** | `services/orchestrator` | Python 3.12 + FastAPI + `asyncio` state machines | `services/orchestrator/Dockerfile` -> K8s `Deployment/orchestrator` |
| **M4 Scout Agents** | `services/scouts` | Python 3.12 + FastAPI (`httpx` via M5 only; HN, GitHub, Reddit/YC) | `services/scouts/Dockerfile` -> K8s `Deployment/scouts` + `CronJob/scout-*` |
| **M5 Tool Layer** | `services/tool_layer` | Python 3.12 + FastAPI + `urllib.robotparser` + `beautifulsoup4` + Redis cache | `services/tool_layer/Dockerfile` -> K8s `Deployment/tool-layer` (sole internet egress) |
| **M6 Knowledge Base (RAG)** | `services/knowledge_base` | Qdrant + `rank_bm25` + `all-MiniLM-L6-v2` + `ms-marco-MiniLM-L-6-v2` | `services/knowledge_base/Dockerfile` -> K8s `Deployment/knowledge-base` + `StatefulSet/qdrant` |
| **M6i Ingestion Jobs** | `jobs/ingestion` | Python 3.12 batch pipeline (validate, dedupe, chunk, embed, index, snapshot) | `jobs/ingestion/Dockerfile` -> K8s `Job/kb-ingest` + `CronJob/kb-ingest` |
| **M7 Niche & Trend Analyst** | `services/niche_analyst` | Python 3.12 + FastAPI + `scikit-learn` (TF-IDF + clustering + monthly series) | `services/niche_analyst/Dockerfile` -> K8s `Deployment/niche-analyst` |
| **M8 Idea Generator Agents** | `services/ideation` | Python 3.12 + FastAPI (Ideator, Gap Analyst, Skeptic; <= 3 debate rounds) | `services/ideation/Dockerfile` -> K8s `Deployment/ideation` |
| **M9 Validation Agents** | `services/validators` | Python 3.12 + FastAPI (4 parallel scoring agents -> 6 dimensions) | `services/validators/Dockerfile` -> K8s `Deployment/validators` |
| **M10 Scoring Model** | `services/scoring_model` | `Qwen/Qwen2.5-1.5B-Instruct` GGUF (`llama-cpp-python`) + Hosted LLM fallback | `services/scoring_model/Dockerfile` -> K8s `Deployment/scoring-model` + model PVC |
| **M10t Fine-Tuning Pipeline** | `jobs/finetune` | Python 3.12 + HF `peft` + `trl` + `bitsandbytes` (Colab/Kaggle GPU + offline CLI) | `jobs/finetune/Dockerfile` + `colab_finetune.ipynb` (offline / release artifact) |
| **M11 Verdict Engine** | `services/verdict_engine` | Pure Python 3.12 + FastAPI (zero LLM calls; ConfigMap-driven rules) | `services/verdict_engine/Dockerfile` -> K8s `Deployment/verdict-engine` |
| **M12 Critic & Guardrails** | `services/critic` | Python 3.12 + FastAPI (claim check, prompt-injection rail, budget gate) | `services/critic/Dockerfile` -> K8s `Deployment/critic` |
| **M13 AgenticOps** | `services/agenticops` + `jobs/evaluation` | Python 3.12 + FastAPI (JSONL traces, replay, budgets, registry, drift, `/metrics`) | `services/agenticops/Dockerfile` -> `Deployment/agenticops`; `jobs/evaluation/Dockerfile` -> `Job/eval-harness` |
| **M14 Platform** | `.github/`, `Jenkinsfile`, `k8s/` | Multi-stage non-root Docker, GitHub Actions, Jenkins, K8s (`kind`/`k3d` + Calico) | CI/CD pipelines + `idea-validator` namespace |

---

## 3. Overall System Architecture

```mermaid
flowchart TB
    User["Student (Browser)"] -->|HTTP / SSE| Ingress["K8s Ingress"]
    Ingress --> UI["M1 Web UI (Deployment: ui)"]
    UI -->|REST / SSE| GW["M1 API Gateway (Deployment: gateway)"]

    GW <-->|SQL / Versioned Cache| M2[("M2 Postgres + Redis")]
    GW --> Orch["M3 Orchestrator (Deployment: orchestrator)"]

    Orch --> Analyst["M7 Niche Analyst (Deployment: niche-analyst)"]
    Orch --> Ideation["M8 Ideation Agents (Deployment: ideation)"]
    Orch --> Validators["M9 Validation Agents (Deployment: validators)"]
    Orch --> Verdict["M11 Verdict Engine (Deployment: verdict-engine)"]
    Orch --> Critic["M12 Critic & Guardrails (Deployment: critic)"]

    Validators --> Scorer["M10 Scoring Model (Deployment: scoring-model)"]
    Ideation --> Critic
    Validators --> KB["M6 Knowledge Base (Deployment: knowledge-base)"]
    Analyst --> KB
    KB <--> QD[("Qdrant StatefulSet")]
    Orch -->|On-demand| Scouts["M4 Scout Agents (Deployment: scouts)"]
    Scouts -->|Only exit| Tools["M5 Tool Layer (Deployment: tool-layer)"]
    Tools -->|Allowed Egress 443| Ext["External APIs (HN, GitHub, Reddit, YC)"]

    Ingestion["M6i Ingestion (Job / CronJob)"] --> Scouts
    Ingestion --> KB
    Finetune["M10t Offline Fine-Tuning (Colab/Kaggle)"] -.->|GGUF Release Artifact| Scorer

    GW -.->|Traces / Metrics| Ops["M13 AgenticOps (Deployment: agenticops)"]
    Orch -.-> Ops
    Tools -.-> Ops
    Ideation -.-> Ops
    Validators -.-> Ops
    Verdict -.-> Ops
    Critic -.-> Ops
```

---

## 4. Workflows (M3 Supervisor)

### 4.1 Discover Workflow (Max 3 Debate Rounds)
```mermaid
flowchart LR
    S1["1. Request\nProfile + Niche Wish\n(M1, M2)"] --> S2["2. Niches\nPick fitting niches & trends\n(M7, M6)"]
    S2 --> S3["3. Ideator\nPropose ideas citing gap evidence\n(M8)"]
    S3 --> S4["4. Gap Analyst\nAdd complaints & missing features\n(M8, M6)"]
    S4 --> S5["5. Skeptic\nArgue against ideas with evidence\n(M8)"]
    S5 --> S6["6. Critic\nKeep evidence-backed objections;\ndrop defeated ideas\n(M12)"]
    S6 -->|Debate round <= 3| S3
    S6 -->|Surviving ideas| S7["7. Validate\nRun Validate workflow\n(M9, M10, M11)"]
    S7 --> S8["8. Result\nRanked ideas + verdict cards\n(M1, M13)"]
```

### 4.2 Validate Workflow
```mermaid
flowchart LR
    V1["1. Intake\nIdea + Profile;\nclarify only if material\n(M1, M3)"] --> V2["2. Evidence\nHybrid KB search; on-demand M4/M5\nscout with budget gate\n(M6, M4, M5)"]
    V2 --> V3["3. Parallel Scorers\n4 Scorers -> 6 Dimensions\nunder versioned rubrics\n(M9, M10)"]
    V2 --> V4["4. Computed Features\nSource counts, growth, clones\n(M6, M7)"]
    V3 --> V5["5. Deterministic Verdict\n4 Hard Gates -> Weighted Score\n-> Confidence\n(M11)"]
    V4 --> V5
    V5 --> V6["6. Challenge\nSkeptic objections &\nCritic claim check\n(M8, M12)"]
    V6 --> V7["7. Stability\nSensitivity (14 runs)\n& What-would-make-GO\n(M11)"]
    V7 --> V8["8. Card & Trace\nPersist version, emit card,\nrecord trace & cost\n(M1, M2, M13)"]
```

---

## 5. Mathematical, Retrieval, & Agent Specifications

### 5.1 M9 Four Parallel Scorers -> Six Dimensions
M9 runs **4 parallel scoring agents** via `asyncio.gather`, collectively outputting **6 distinct `DimensionScore` objects** (`0–5` score, `0–1` confidence, `evidence_ids`, `features`, `reason`, `rubric_version`, `model`):

| Parallel Agent (M9) | Dimension(s) Produced | Versioned Rubric(s) | Abstention Rule |
|---|---|---|---|
| **Agent 1: `demand_pain_scorer`** | `demand_pain` | `rubrics/demand_pain.yaml` | Abstains (`confidence=0`, no fabricated score) if zero valid `evidence_id`s exist |
| **Agent 2: `market_competition_scorer`** | `competition`, `differentiation` | `rubrics/competition.yaml`, `rubrics/differentiation.yaml` | Abstains on any dimension lacking cited KB evidence |
| **Agent 3: `feasibility_learning_scorer`** | `feasibility`, `learning` | `rubrics/feasibility.yaml`, `rubrics/learning.yaml` | Evaluates effort vs. student hours/skills/compute (`feasibility`) + CV/skill value (`learning`) |
| **Agent 4: `risk_scorer`** | `risk` | `rubrics/risk.yaml` | Evaluates legal, privacy, safety, and platform-dependency risks |

### 5.2 M11 Deterministic Verdict Engine (Zero LLM Calls)
All weights, thresholds, floors, and feasibility parameters are externalized in `config/verdict_config.yaml` and mounted via K8s `ConfigMap/verdict-config`.

1. **Hard-Gate Precedence (Evaluated First; First Failure Decides Verdict):**
   - **Gate 1 — `evidence`:** Passes iff `unique_sources >= 3` AND `unique_platforms >= 2`. Failure -> `INSUFFICIENT_EVIDENCE` (states exact missing sources/platforms).
   - **Gate 2 — `feasibility`:** Determines whether `estimated_effort_hours` fits the student/team's available capacity:
     - `StudentProfile` stores `hours_per_week` (weekly hours **per student**), `weeks_available`, and `team_size`.
     - For a solo student (`team_size == 1`), `available_hours = hours_per_week * weeks_available` (e.g., 10h/wk * 2w = 20h, matching Description Section 2).
     - For teams (`team_size > 1`), naive linear multiplication (`* team_size`) ignores communication/integration overhead (Brooks' Law). Instead, we apply a configurable diminishing-returns factor in `verdict-config`: `effective_team_factor = 1.0 + team_efficiency * (team_size - 1)` with default `team_efficiency = 0.75` (e.g., `team_size = 2` -> `1.75x`), yielding `available_hours = round(hours_per_week * weeks_available * effective_team_factor, 1)`.
     - Passes iff `estimated_effort_hours <= available_hours`.
     - Failure -> `NO-GO`, reporting `hours_gap = round(estimated_effort_hours - available_hours, 1)` (e.g., `"Estimated effort 180.0h exceeds available capacity 120.0h (10h/wk * 12w * 1.0x) by 60.0h"`).
   - **Gate 3 — `risk`:** Passes iff no hard legal or safety blocker is present (`risk_blocker is None`). Failure -> `NO-GO`, naming the exact blocker.
   - **Gate 4 — `duplicate`:** Passes iff no existing KB product has the same core features for the same target user, **unless** `differentiation >= 3.0`. Failure -> `NO-GO`, naming the existing product.
2. **Weight Normalization & Weighted Score (0–100):**
   - Preset goal weights (`startup`: `25/20/20/15/15/5`; `portfolio`: `15/15/15/25/10/20`; `course_project`: `10/10/15/35/10/20`) are validated and normalized so $\sum_{i=1}^6 w_i = 100.0$ ($w_i = 100 \cdot w_i^{\text{raw}} / \sum_j w_j^{\text{raw}}$).
   - Weighted score: $\text{score} = \frac{1}{5}\sum_{i=1}^{6} w_i \cdot s_i \in [0, 100]$.
3. **Confidence Calculation:**
   - $\text{confidence} = 0.7 \times \left(\frac{1}{6}\sum_{i=1}^{6} c_i\right) + 0.3 \times \min\left(1.0, \frac{\text{unique\_sources}}{5}\right)$
   - If $\text{confidence} < 0.5$: verdict = `INSUFFICIENT_EVIDENCE` (abstains instead of guessing).
4. **Thresholds & Floor (`T_go = 70.0`, `T_no = 50.0`, `floor = 1.5`):**
   - Floor check applies **only to the first five dimensions** (`demand_pain`, `competition`, `differentiation`, `feasibility`, `risk`), excluding `learning`.
   - If `score < T_no`: verdict = `NO-GO`.
   - Else if `score >= T_go` AND $\min(s_1 \dots s_5) \ge \text{floor}$: verdict = `GO`.
   - Else (`T_no <= score < T_go` OR any of $s_1 \dots s_5 < \text{floor}$): verdict = `PIVOT`, naming `weakest_dimension`.
5. **Challenge Adjustment:**
   - Each M12-accepted evidence-backed objection lowers the matching dimension score by `0.5` (maximum total reduction `1.0` per dimension, clamped $\ge 0.0$) and lowers its confidence by `0.1` (clamped $\ge 0.0$).
   - Unsupported objections are discarded by M12 Critic with zero effect.
   - All gates, weighted score, confidence, thresholds, and sensitivity are recomputed deterministically afterward.
6. **Sensitivity Analysis (`14` Runs) & `BORDERLINE` Behavior:**
   - **12 weight perturbations:** Each weight $w_k$ is perturbed by $\delta \in \{+0.20, -0.20\}$ ($w'_k = w_k(1+\delta)$); the freed/absorbed delta $\Delta = w_k - w'_k$ is redistributed proportionally across the other 5 weights: $w'_j = w_j + \Delta \cdot \frac{w_j}{\sum_{m \neq k} w_m}$, preserving $\sum w' = 100.0$.
   - **2 score perturbations:** The dimension with the lowest confidence (deterministic tie-break by dimension index) is perturbed by $+1.0$ and $-1.0$, clamped to $[0.0, 5.0]$.
   - Each of the 14 runs re-evaluates the full deterministic verdict rule (including gates/floor/thresholds/confidence). If any run changes the verdict, `stability = "BORDERLINE"` and `sensitivity.flips` records what caused the flip; otherwise `stability = "STABLE"`.
7. **What-Would-Make-This-GO & Versioning:**
   - Computes minimal meaningful dimension/gate adjustments that achieve `GO` (preferring minimal change yielding **stable GO** where achievable).
   - Applying a suggested change creates a new `idea_version` (`v2`, etc.), re-runs affected scoring & M11 stages, persists new `idea_versions`, `verdicts`, and `dimension_scores` rows, and keys Redis cache by the new `idea_version`.

### 5.3 Hybrid Retrieval Pipeline (M6)
1. Apply metadata filters (`published_at`, `source`, `niche_tags`).
2. Run **Dense Vector Search** (`Qdrant`, `all-MiniLM-L6-v2`, top-50) and **Sparse Keyword Search** (`rank_bm25`, top-50) in parallel.
3. Fuse via **Reciprocal Rank Fusion (RRF)**: $\text{RRF}(d) = \sum_r \frac{1}{60 + \text{rank}_r(d)}$ -> top-25 candidates.
4. Rerank top-25 with **Cross-Encoder** (`cross-encoder/ms-marco-MiniLM-L-6-v2`) -> return `EvidenceItem` records preserving `evidence_id` (`card_<id>#c<idx>`), `card_id`, `source`, `url`, `quote`, and `retrieved_at`.

### 5.4 Fine-Tuning Execution Plan (M10t / M10)
Local hardware has 8 CPU cores and no NVIDIA GPU (`nvidia-smi` unavailable):
- **Dataset (`jobs/finetune/build_dataset.py`):** >= 300 JSONL chat examples from collected KB cards across all 6 dimensions and 0–5 score levels, **split by idea (80/20)**, strictly disjoint from `eval/verdicts/labelled_ideas.jsonl`.
- **Human Review (`>= 60` examples):** `jobs/finetune/review_cli.py` records genuine human verification (`human_checked: true`, `reviewer`, `reviewed_at`).
- **External Free GPU Training:** Execute `jobs/finetune/colab_finetune.ipynb` / `train_lora.py` on **Google Colab (T4 16GB) or Kaggle (P100/T4)** using `Qwen/Qwen2.5-1.5B-Instruct` + QLoRA (`peft`, `trl`), merge adapter, quantize to **GGUF Q4_K_M** (~1.0 GB), and attach weights to a GitHub Release (never committed to Git).
- **CPU Serving (`services/scoring_model`):** Serves GGUF via `llama-cpp-python` on CPU behind `POST /score` with schema validation, 1 retry, and logged hosted-LLM fallback.

### 5.5 Frontend Screen Map (M1 — 20 Screens)
1. Landing (`/`) | 2. Register (`/register`) | 3. Login (`/login`) | 4. Onboarding (`/onboarding`) | 5. Profile Editor (`/profile`) | 6. Main Dashboard (`/dashboard`) | 7. Discover Workspace (`/discover`) | 8. Live Agent Activity (stream panel) | 9. Generated Idea Results (`/discover/results/:runId`) | 10. Validate Workspace (`/validate`) | 11. Clarification Interface (`/runs/:id/clarify`) | 12. Verdict Card (`/ideas/:id`) | 13. Evidence Viewer (drawer) | 14. Challenge Interface (drawer/tab) | 15. What-If Interface (panel/tab) | 16. Idea History (`/ideas`) | 17. Idea Comparison (`/compare`) | 18. Run History (`/runs`) | 19. Observability Dashboard (`/observability`) | 20. Settings (`/settings`).

---

## 6. API Contracts & JSON Schemas (Guide Sections 2 & 3)

### 6.1 Shared JSON Contracts (`schemas/`)
All inter-service payloads are validated with Pydantic v2 and exported as JSON Schemas in `schemas/`:
- `IdeaCard` (`id`, `name`, `summary`, `problem`, `customer`, `niche_tags`, `stage`, `funding_usd`, `source`, `url`, `published_at`, `fetched_at`, `text`)
- `StudentProfile` (`user_id`, `skills`, `hours_per_week`, `weeks_available`, `team_size`, `compute`, `goal`, `interests`, `preferred_niche`)
- `EvidenceItem` (`evidence_id`, `card_id`, `quote`, `source`, `url`, `retrieved_at`)
- `DimensionScore` (`dimension`, `score`, `confidence`, `evidence_ids`, `features`, `reason`, `rubric_version`, `model`)
- `VerdictResult` (`idea_id`, `version`, `run_id`, `verdict`, `stability`, `score`, `confidence`, `gates`, `weights`, `thresholds`, `scores`, `weakest_dimension`, `what_would_make_go`, `sensitivity`, `versions`)
- `TraceRecord` (`run_id`, `step_id`, `parent_step`, `agent`, `kind`, `tool`, `input`, `output`, `tokens_in`, `tokens_out`, `cost_usd`, `latency_ms`, `retries`, `model`, `cache_hit`, `error`, `ts`)

### 6.2 Public & Internal Endpoints
- **Every service:** `GET /health` (process alive) and `GET /ready` (dependencies reachable).
- **M1 Gateway Public Endpoints:** `POST /auth/register`, `POST /auth/login`, `GET /profile`, `PUT /profile`, `POST /discover`, `POST /validate`, `GET /runs/{id}`, `GET /runs/{id}/events`, `POST /runs/{id}/answer`, `POST /runs/{id}/approve`, `POST /ideas/{id}/challenge`, `POST /ideas/{id}/whatif`, `GET /ideas`, `GET /ideas/{id}/versions`, `GET /compare`, `GET /metrics`.
- **Internal Service Endpoints:**
  - M3 Orchestrator: `POST /orchestrate/discover`, `POST /orchestrate/validate`, `POST /runs/{id}/answer`, `POST /runs/{id}/approve`
  - M4 Scouts: `POST /scout/collect`
  - M5 Tool Layer: `POST /fetch`
  - M6 Knowledge Base: `POST /search`, `POST /cards/upsert`, `GET /stats`
  - M7 Niche Analyst: `POST /analyze`, `GET /niches`, `GET /gaps`
  - M8 Ideation: `POST /ideate`, `POST /skeptic/challenge`
  - M9 Validators: `POST /score-all`
  - M10 Scoring Model: `POST /score`
  - M11 Verdict Engine: `POST /verdict`, `POST /whatif`, `POST /challenge`
  - M12 Critic: `POST /check`, `POST /sanitize`
  - M13 AgenticOps: `POST /trace`, `GET /runs/{id}/trace`, `GET /metrics`, `GET /drift`

---

## 7. Database Relationship Diagram & Redis Cache Key Schema (M2 + M6 + M7)

```mermaid
erDiagram
    USERS ||--|| PROFILES : has
    USERS ||--o{ IDEAS : owns
    IDEAS ||--o{ IDEA_VERSIONS : versions
    IDEAS ||--o{ CONVERSATIONS : discusses
    IDEA_VERSIONS ||--o{ VERDICTS : evaluated_by
    VERDICTS ||--o{ DIMENSION_SCORES : contains
    TRACES_INDEX ||--o{ APPROVALS : gates

    NICHES ||--o{ CARDS : categorizes
    NICHES ||--o{ NICHE_STATS : tracks_monthly
    CARDS ||--o{ CARD_SOURCES : attributed_to
    CARDS ||--o{ VECTOR_CHUNKS : embedded_as
    INGESTION_RUNS {
        string run_id PK
        string source
        int added
        int updated
        int skipped
        int dropped
        datetime ran_at
    }
```

**Redis Cache Key Schema (No Stale Verdicts):**
- Verdict key: `verdict:{idea_id}:iv{idea_version}:pv{profile_version}:rv{rubric_version}:ev{engine_config_version}:kb{kb_collection_version}`
- Retrieval key: `retrieval:{sha256(query_and_filters)}:kb{kb_collection_version}`

---

## 8. Kubernetes Deployment & NetworkPolicy Architecture

```mermaid
flowchart TB
    subgraph Cluster["Kubernetes Namespace: idea-validator (Calico CNI)"]
        Ing["Ingress (Single Entry Point)"] --> UI["Deployment: ui"]
        Ing --> GW["Deployment: gateway (HPA)"]
        GW --> Orch["Deployment: orchestrator"]
        GW --> PG[("StatefulSet: postgres (PVC)")]
        GW --> RD[("StatefulSet: redis (PVC)")]
        Orch --> Ideation["Deployment: ideation (M8)"]
        Orch --> Validators["Deployment: validators (M9)"]
        Orch --> Analyst["Deployment: niche-analyst (M7)"]
        Orch --> Critic["Deployment: critic (M12)"]
        Orch --> Verdict["Deployment: verdict-engine (M11)"]
        Validators --> Model["Deployment: scoring-model (M10 + PVC)"]
        Validators --> KB["Deployment: knowledge-base (M6)"]
        Ideation --> KB
        Analyst --> KB
        KB --> QD[("StatefulSet: qdrant (PVC)")]
        Orch --> Scouts["Deployment: scouts (M4)"]
        Scouts --> Tools["Deployment: tool-layer (M5 ONLY egress pod)"]
        CronS["CronJobs: scout-* (M4)"] --> Tools
        CronI["CronJobs: kb-ingest (M6i)"] --> KB
        EvalJob["Job: eval-harness (M13)"] --> Orch
        All["All Pods"] -.-> Ops["Deployment: agenticops (M13 + Traces PVC)"]
    end
    Tools -->|Allowed Egress 443| Net["Internet (HN, GitHub, Reddit, YC)"]
    All -.-x|Default-Deny Egress| Net
```

---

## 9. CI/CD Pipeline (GitHub Actions + Jenkins)

```mermaid
flowchart LR
    subgraph GHA["GitHub Actions (Every PR to main)"]
        A1["Ruff Lint + Mypy"] --> A2["Unit + Verdict Engine Tests"]
        A2 --> A3["UI Component Tests (Vitest)"]
        A3 --> A4["Retrieval Quality Gate"]
        A4 --> A5["Docker Build + Trivy Scan"]
        A5 --> A6["K8s Manifest Validation"]
    end
    A6 -->|All Green + Peer Review| Merge["Merge to main"]
    Merge -->|SCM Poll / Nightly| J1["Jenkins: Build & Tag (Commit SHA)"]
    J1 --> J2["Push Images to Registry"]
    J2 --> J3["Deploy to K8s (idea-validator)"]
    J3 --> J4["Smoke Tests (/health, /ready, E2E)"]
    J4 -->|Nightly Trigger| J5["Run K8s Eval Job & Compare Baseline"]
    J5 -->|Regression Detected| Fail["Stop Promotion / kubectl rollout undo"]
```

---

## 10. GitHub Collaboration & Branch Protection Status (Verified Findings)
- **Repository:** `mazhar3077/idea-generator-agenticops` (`PRIVATE`, default branch `main`).
- **Collaborator Status (verified via `gh api`):** Invitation `#348837920` (`write` permission) was sent to `Adnan3974`, but is **still pending** (`Adnan3974` has not accepted yet).
- **Branch Protection Status (verified via `gh api`):** `GET /branches/main/protection` and `GET /rulesets` returned **`HTTP 403`: `"Upgrade to GitHub Pro or make this repository public to enable this feature."`** Branch protection is therefore **NOT active** on the private Free-tier repository yet.
- **Compliant Alternatives:**
  1. Enable **GitHub Pro via GitHub Student Developer Pack** (`education.github.com`) to enforce full branch protection on the private repo; OR
  2. Switch repository visibility to **`public`** (with zero committed secrets) when ready/authorized—required at submission anyway so markers can access it—which enables GitHub Free branch protection + rulesets (`require PR`, `require 1 peer approval`, `require status checks`, `block force-push/deletion`).
  3. Until Pro or Public is enabled, enforce PR-only merges + `pr-checks.yml` + local `pre-push` hook protecting `main`.
