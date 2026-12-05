# Architecture & Technology Selection — Idea Generator with GO / NO-GO

**Course:** CS4032 Software Construction and Development  
**Authoritative Specs:** `Semester_Project_Description.pdf`, `Semester_Project_Guide.pdf`  
**Kubernetes Namespace:** `idea-validator`  
**GitHub Repository:** `mazhar3077/idea-generator-agenticops` (Private)

---

## 1. Technology Selection & Rationale

| Layer / Module | Selected Technology | Rationale |
|---|---|---|
| **M1 Web UI** | React 18 + TypeScript + Vite + Tailwind CSS + Nginx (non-root) | Product-grade 20-screen SPA, Vitest + React Testing Library component tests, runtime `window.__ENV__.API_BASE_URL` injection (no hardcoded `localhost`). |
| **M1/M2 API Gateway & Data Layer** | Python 3.12 + FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL 16 + Redis 7 | Strict layered architecture (`routes/` -> `services/` -> `repositories/`), SSE progress (`/runs/{id}/events`), JWT auth, rate limiting, Pydantic validation, versioned Redis cache keys. |
| **Shared Contracts** | Pydantic v2 + JSON Schema (`schemas/`) | Single source of truth for all inter-module JSON payloads (`IdeaCard`, `StudentProfile`, `EvidenceItem`, `DimensionScore`, `VerdictResult`, `TraceRecord`). |
| **M3 Orchestrator** | Python 3.12 + FastAPI + `asyncio` state machines | Explicit state machines for Discover & Validate, `asyncio.gather` parallel execution, retries/timeouts, budget caps, approval checkpoints, partial re-run, step tracing. |
| **M4 Scout Agents & M6i Ingestion** | Python 3.12 + FastAPI + CLI batch runner (`httpx` via M5 only) | Official APIs (Hacker News Firebase, GitHub REST, Reddit/YC OSS/Product Hunt), per-source rate limits, backoff, deduplication, snapshots, K8s Job & CronJob. |
| **M5 Tool Layer** | Python 3.12 + FastAPI + `urllib.robotparser` + `beautifulsoup4` + Redis cache | Sole internet-egress pod in K8s (`NetworkPolicy`); enforces domain allow-list, rate limits, `robots.txt`, request caching, retries/timeouts, prompt-injection sanitization. |
| **M6 Knowledge Base (RAG)** | Qdrant + `rank_bm25` + `sentence-transformers` (`all-MiniLM-L6-v2` + `ms-marco-MiniLM-L-6-v2`) + PostgreSQL metadata | Exact hybrid retrieval pipeline: **Dense Vector Search (Qdrant) + BM25 Keyword Search -> Reciprocal Rank Fusion (RRF) -> Cross-Encoder Reranking**, with date/source/niche filters and `card_<id>#c<idx>` evidence citations. |
| **M7 Niche & Trend Analyst** | Python 3.12 + FastAPI + `scikit-learn` (TF-IDF + clustering) | Named niches, monthly launch/mention time series, rising/flat/saturated classification, and evidence-backed market gaps feeding M8 & M9. |
| **M8 Ideation & M9 Validation Agents** | Consolidated `agents` runtime (`services/ideation` + `services/validators`, FastAPI) | Matches Guide Figure 3 (`agents (scorers, generator)`), avoiding unnecessary pod overhead while keeping M8 and M9 cleanly separated in code. M8 runs <= 3 debate rounds; M9 runs **4 parallel scoring agents** covering all **6 dimensions**. |
| **M10 Scoring Model & M10t Fine-Tuning** | `Qwen/Qwen2.5-1.5B-Instruct` + LoRA/QLoRA (`peft` + `trl` on Colab/Kaggle GPU) + `llama-cpp-python` GGUF CPU server + Hosted LLM fallback | 1.5B open model (within 1B–3B), Apache-2.0 ungated weights. Trained offline on free external GPU (Colab/Kaggle), quantized to Q4_K_M GGUF for CPU inference in K8s behind `POST /score`. Invalid output retries once, then falls back to hosted model (logged). |
| **M11 Verdict Engine** | Pure Python 3.12 + FastAPI (zero LLM calls) | 100% deterministic implementation of all 4 hard gates, 6D weighted scoring, confidence gate, sensitivity (`BORDERLINE`), challenge penalties, and what-if versioning driven by K8s ConfigMaps. |
| **M12 Critic & Guardrails** | Python 3.12 + FastAPI | Verifies claims against real KB `evidence_id`s (`POST /check`), blocks/neutralizes prompt injections in untrusted fetched text, enforces input validation and approval gates. |
| **M13 AgenticOps** | Python 3.12 + FastAPI + JSONL trace volume + Postgres `traces_index` + Prometheus `/metrics` | Run-scoped tracing (`POST /trace`, `GET /runs/{id}/trace`), offline deterministic trace replay, budget tracking, prompt/rubric version registry, K8s eval Job, drift reports, live dashboard. |
| **M14 Platform** | Multi-stage non-root Docker, GitHub Actions, Jenkins, Kubernetes (`kind`/`k3d` + Calico CNI) | Calico CNI enforces real `NetworkPolicy` (`default-deny-egress`, M5-only internet egress); RollingUpdate (`maxUnavailable: 0`) + `kubectl rollout undo`. |

---

## 2. Overall System Architecture

```mermaid
flowchart TB
    User["Student (Browser)"] -->|HTTP / SSE| Ingress["K8s Ingress"]
    Ingress --> UI["M1 Web UI (React + Vite)"]
    UI -->|REST / SSE| GW["M1 API Gateway (FastAPI)"]

    GW <-->|SQL / Versioned Cache| M2[("M2 Postgres + Redis")]
    GW --> Orch["M3 Orchestrator (State Machine)"]

    Orch --> Analyst["M7 Niche & Trend Analyst"]
    Orch --> Ideation["M8 Idea Generator Agents\n(Ideator, Gap Analyst, Skeptic)"]
    Orch --> Validators["M9 Validation Agents\n(4 Parallel Scorers -> 6 Dims)"]
    Orch --> Verdict["M11 Verdict Engine\n(Deterministic, No LLM)"]
    Orch --> Critic["M12 Critic & Guardrails"]

    Validators --> Scorer["M10 Scoring Model\n(Fine-tuned 1.5B GGUF + Hosted Fallback)"]
    Ideation --> Critic
    Validators --> KB["M6 Knowledge Base (RAG)\nQdrant + BM25 + RRF + Reranker"]
    Analyst --> KB
    Orch -->|On-demand| Scouts["M4 Scout Agents"]
    Scouts -->|Only exit| Tools["M5 Tool Layer\n(Allow-list, robots.txt, Sanitizer)"]
    Tools -->|Internet Egress| Ext["External APIs\n(HN, GitHub, Reddit, YC)"]

    Ingestion["M6i Ingestion Jobs\n(CronJob / Job)"] --> Scouts
    Ingestion --> KB
    Finetune["M10t Offline Fine-Tuning\n(Colab/Kaggle QLoRA -> GGUF)"] -.->|Release Artifact| Scorer

    GW -.->|Traces / Metrics| Ops["M13 AgenticOps\n(Traces, Budgets, Eval, Drift, /metrics)"]
    Orch -.-> Ops
    Tools -.-> Ops
    Validators -.-> Ops
    Verdict -.-> Ops
    Critic -.-> Ops
```

---

## 3. Discover Workflow (M3 Supervisor, Max 3 Debate Rounds)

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

---

## 4. Validate Workflow (M3 Supervisor)

```mermaid
flowchart LR
    V1["1. Intake\nIdea + Profile;\nclarify only if material\n(M1, M3)"] --> V2["2. Evidence\nHybrid KB search; on-demand M4/M5\nscout with budget gate\n(M6, M4, M5)"]
    V2 --> V3["3. Parallel Scorers\n4 Scorers -> 6 Dimensions\nunder versioned rubrics\n(M9, M10)"]
    V2 --> V4["4. Computed Features\nSource counts, growth, clones\n(M6, M7)"]
    V3 --> V5["5. Deterministic Verdict\n4 Hard Gates -> Weighted Score\n-> Confidence\n(M11)"]
    V4 --> V5
    V5 --> V6["6. Challenge\nSkeptic objections &\nCritic claim check\n(M8, M12)"]
    V6 --> V7["7. Stability\nSensitivity (+/-20% wt, +/-1 score)\n& What-would-make-GO\n(M11)"]
    V7 --> V8["8. Card & Trace\nSave version, emit card,\nrecord trace & cost\n(M1, M2, M13)"]
```

---

## 5. Core Module Designs & Specifications

### 5.1 Four Parallel Scorers -> Six Scoring Dimensions (M9)
Preserves the exact 4-agent parallel execution (`asyncio.gather`) from Description Section 4 while outputting all 6 required `DimensionScore` objects (`0–5` score, `0–1` confidence, `evidence_ids`, `features`, `reason`, `rubric_version`, `model`):

| Parallel Agent (M9) | Output Dimension(s) | Rubric File(s) | Abstention Rule |
|---|---|---|---|
| **Agent 1: `demand_pain_scorer`** | `demand_pain` | `rubrics/demand_pain.yaml` | Abstains if no valid `evidence_id` supports pain/demand |
| **Agent 2: `market_competition_scorer`** | `competition`, `differentiation` | `rubrics/competition.yaml`, `rubrics/differentiation.yaml` | Abstains on either dimension lacking cited KB evidence |
| **Agent 3: `feasibility_learning_scorer`** | `feasibility`, `learning` | `rubrics/feasibility.yaml`, `rubrics/learning.yaml` | Evaluates student profile hours/skills/compute + CV learning value |
| **Agent 4: `risk_scorer`** | `risk` | `rubrics/risk.yaml` | Evaluates legal, privacy, safety, and platform-dependency risk |

### 5.2 Deterministic Verdict Engine Specification (M11 — No LLM)
All rules are stored in `config/verdict_config.yaml` and mounted via K8s `ConfigMap`:
1. **Hard Gates (checked first; first failure decides verdict):**
   - `evidence`: passes iff `unique_sources >= 3` AND `unique_platforms >= 2`; else `INSUFFICIENT_EVIDENCE` (states missing source/platform count).
   - `feasibility`: passes iff `estimated_effort_hours <= (hours_per_week * weeks_available * team_size)`; else `NO-GO` (states exact hours gap).
   - `risk`: passes iff no legal or safety blocker flag is raised; else `NO-GO` (names blocker).
   - `duplicate`: passes iff no identical core-feature / same-user clone exists, OR `differentiation >= 3.0`; else `NO-GO` (names existing product).
2. **Weighted Score (0–100):**
   - $\text{score} = \frac{1}{5} \sum_{i=1}^{6} w_i \cdot s_i$, where $\sum_{i=1}^{6} w_i = 100$ and $s_i \in [0, 5]$.
   - Starting goal presets:
     - `startup`: Demand 25, Competition 20, Differentiation 20, Feasibility 15, Risk 15, Learning 5
     - `portfolio`: Demand 15, Competition 15, Differentiation 15, Feasibility 25, Risk 10, Learning 20
     - `course_project`: Demand 10, Competition 10, Differentiation 15, Feasibility 35, Risk 10, Learning 20
3. **Confidence Check:**
   - $\text{confidence} = 0.7 \times \text{mean}(\text{conf}_1 \dots \text{conf}_6) + 0.3 \times \min(1, \frac{\text{sources}}{5})$
   - If $\text{confidence} < 0.5$: verdict = `INSUFFICIENT_EVIDENCE`.
4. **Thresholds & Floor (`T_go = 70`, `T_no = 50`, `floor = 1.5`):**
   - `score >= T_go` AND all **first 5 dimensions** (`demand_pain`, `competition`, `differentiation`, `feasibility`, `risk`) `>= floor` -> `GO`.
   - `score < T_no` -> `NO-GO`.
   - `T_no <= score < T_go` OR floor breach on any of the first 5 dimensions -> `PIVOT` (naming `weakest_dimension`).
5. **Sensitivity Analysis (`14` runs):**
   - Each of the 6 weights perturbed by `+20%` and `-20%` (`12` runs), redistributing freed/added weight proportionally across the remaining 5 weights so total stays `100`.
   - Least confident dimension score perturbed by `+1.0` and `-1.0` clamped to `[0, 5]` (`2` runs).
   - If any run flips the verdict -> `stability = "BORDERLINE"` (with flip explanations); else `stability = "STABLE"`.
6. **Challenge Adjustment:**
   - Each M12-accepted evidence-backed objection reduces matching dimension score by `0.5` (capped at max total reduction `1.0` per dimension, `>= 0.0`) and reduces its confidence by `0.1` (`>= 0.0`). Unsupported objections are discarded.
7. **What-Would-Make-GO & Versioning:**
   - Computes minimal meaningful change(s) yielding `GO`; applying a change re-runs affected scorers + M11 and creates a new `idea_version` (`v2`, etc.).

### 5.3 Hybrid Retrieval Pipeline (M6)
1. **Query Preprocessing & Filters:** Apply optional metadata filters (`published_at` date range, `source`, `niche_tags`).
2. **Parallel Stage-1 Recall:**
   - **Dense Vector Search** via Qdrant (`all-MiniLM-L6-v2`, 384-dim cosine similarity, top-50 chunks).
   - **Sparse Keyword Search** via `rank_bm25` over normalized card/chunk text (top-50 chunks).
3. **Reciprocal Rank Fusion (RRF):** Merge dense and BM25 rankings using $RRF(d) = \sum_{r} \frac{1}{60 + \text{rank}_r(d)}$ -> top-25 candidates.
4. **Cross-Encoder Reranking:** Score top-25 candidates with `cross-encoder/ms-marco-MiniLM-L-6-v2` -> return ranked `EvidenceItem` objects preserving `evidence_id` (`card_<id>#c<idx>`), `card_id`, `source`, `url`, `quote`, and `retrieved_at`.

### 5.4 Fine-Tuning Execution Plan (M10t / M10)
Because the local machine has 8 CPU cores and no NVIDIA GPU (`nvidia-smi` unavailable):
1. **Dataset Construction (`jobs/finetune/build_dataset.py`):** Build `>= 300` JSONL chat examples from collected KB cards across all 6 dimensions and score levels `0–5`, drafted with a hosted LLM, **split by idea (`80/20`)**, strictly disjoint from `eval/verdicts/labelled_ideas.jsonl`.
2. **Human Verification (`>= 60` examples):** Team members review and correct `>= 60` examples via `jobs/finetune/review_cli.py` (marking `human_checked: true`, `reviewer`, `reviewed_at`).
3. **External Free-GPU Training:** Run `jobs/finetune/colab_finetune.ipynb` / `train_lora.py` on **Google Colab (T4) or Kaggle (P100/T4)** using `Qwen/Qwen2.5-1.5B-Instruct` + LoRA/QLoRA (`peft`, `trl`), merge adapter, quantize to **GGUF Q4_K_M** (~1.0 GB), and publish weights as a GitHub Release asset (not committed to Git).
4. **Local & K8s CPU Serving (`services/scoring_model`):** Load GGUF model via `llama-cpp-python` on CPU behind `POST /score`, validate JSON output against schema, retry once on failure, and fall back to hosted LLM (logged to M13).

### 5.5 Frontend Screen Map (M1 — 20 Screens)
1. Landing (`/`) | 2. Register (`/register`) | 3. Login (`/login`) | 4. Onboarding (`/onboarding`) | 5. Profile Editor (`/profile`) | 6. Main Dashboard (`/dashboard`) | 7. Discover Workspace (`/discover`) | 8. Live Agent Activity (panel/stream) | 9. Generated Idea Results (`/discover/results/:runId`) | 10. Validate Workspace (`/validate`) | 11. Clarification Interface (`/runs/:id/clarify`) | 12. Verdict Card (`/ideas/:id`) | 13. Evidence Viewer (drawer/modal) | 14. Challenge Interface (drawer/tab) | 15. What-If Interface (panel/tab) | 16. Idea History (`/ideas`) | 17. Idea Comparison (`/compare`) | 18. Run History (`/runs`) | 19. Observability Dashboard (`/observability`) | 20. Settings (`/settings`).

---

## 6. Container Image Inventory & Module Mapping (12 Distinct Deployable Images)

To avoid unnecessary microservice bloat on a local laptop cluster while keeping every module identifiable, testable, and exceeding the 6-image minimum:

| # | Container Image | Module(s) Covered | Key Endpoints / Entrypoint |
|---|---|---|---|
| 1 | `ui` | M1 Web UI | Nginx non-root (`/`), `/health`, `/ready` |
| 2 | `gateway` | M1 API Gateway + M2 Repositories/Migrations | `/auth/*`, `/profile`, `/discover`, `/validate`, `/runs/*`, `/ideas/*`, `/compare`, `/metrics`, `/health`, `/ready` |
| 3 | `orchestrator` | M3 Orchestrator | `POST /orchestrate/discover`, `POST /orchestrate/validate`, `/runs/{id}/{answer,approve}`, `/health`, `/ready` |
| 4 | `scouts` | M4 Scout Agents + M6i Ingestion Jobs | `POST /scout/collect`, CLI batch ingestion (`CronJob`/`Job`), `/health`, `/ready` |
| 5 | `tool-layer` | M5 Tool Layer (sole internet egress) | `POST /fetch`, `/health`, `/ready` |
| 6 | `knowledge-base` | M6 Knowledge Base (RAG) | `POST /search`, `POST /cards/upsert`, `GET /stats`, `/health`, `/ready` |
| 7 | `niche-analyst` | M7 Niche & Trend Analyst | `POST /analyze`, `GET /niches`, `GET /gaps`, `/health`, `/ready` |
| 8 | `agents` | M8 Ideation + M9 Validation Agents | `POST /ideate`, `POST /skeptic/challenge`, `POST /score-all`, `/health`, `/ready` |
| 9 | `scoring-model` | M10 Scoring Model Server | `POST /score`, `/health`, `/ready` |
| 10 | `verdict-engine` | M11 Deterministic Verdict Engine | `POST /verdict`, `POST /whatif`, `POST /challenge`, `/health`, `/ready` |
| 11 | `critic` | M12 Critic & Guardrails | `POST /check`, `POST /sanitize-check`, `/health`, `/ready` |
| 12 | `agenticops` | M13 AgenticOps + Eval Harness Job | `POST /trace`, `GET /runs/{id}/trace`, `GET /metrics`, `GET /drift`, eval CLI, `/health`, `/ready` |

*(Plus stateful infrastructure images: `postgres:16-alpine`, `redis:7-alpine`, `qdrant/qdrant`.)*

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
    subgraph Cluster["Kubernetes Namespace: idea-validator"]
        Ing["Ingress (Single Entry Point)"] --> UI["Deployment: ui"]
        Ing --> GW["Deployment: gateway (HPA)"]
        GW --> Orch["Deployment: orchestrator"]
        GW --> PG[("StatefulSet: postgres (PVC)")]
        GW --> RD[("StatefulSet: redis (PVC)")]
        Orch --> Agents["Deployments: agents (M8+M9), niche-analyst, critic, verdict-engine"]
        Agents --> Model["Deployment: scoring-model (GGUF PVC)"]
        Agents --> KB["Deployment: knowledge-base"]
        KB --> QD[("StatefulSet: qdrant (PVC)")]
        Orch --> Scouts["Deployment: scouts"]
        Scouts --> Tools["Deployment: tool-layer (ONLY egress pod)"]
        Cron["CronJobs: scouts + ingestion"] --> Scouts
        Cron --> KB
        EvalJob["Job: evaluation-harness"] --> Orch
        All["All Pods"] -.-> Ops["Deployment: agenticops (Traces PVC + /metrics)"]
    end
    Tools -->|Allowed Egress 443| Net["Internet (HN, GitHub, Reddit, YC)"]
    Agents -.-x|Default-Deny Egress| Net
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
    A6 -->|All Green + Peer Review| Merge["Merge to protected main"]
    Merge -->|SCM Poll / Nightly| J1["Jenkins: Build & Tag (Commit SHA)"]
    J1 --> J2["Push Images to Registry"]
    J2 --> J3["Deploy to K8s (idea-validator)"]
    J3 --> J4["Smoke Tests (/health, /ready, E2E)"]
    J4 -->|Nightly Trigger| J5["Run K8s Eval Job & Compare Baseline"]
    J5 -->|Regression Detected| Fail["Stop Promotion / kubectl rollout undo"]
```
