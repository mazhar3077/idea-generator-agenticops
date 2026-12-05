# Architecture & Technology Selection — Idea Generator with GO / NO-GO

**Course:** CS4032 Software Construction and Development  
**Namespace:** `idea-validator`  
**Repository Target:** `idea-generator-agenticops`

---

## 1. Technology Selection & Rationale

| Layer / Module | Selected Technology | Rationale |
|---|---|---|
| **M1 Web UI** | React 18 + TypeScript + Vite + Tailwind CSS + Nginx (non-root) | Fast, responsive product UI with clean design system, Vitest component testing, and runtime-injected `window.__ENV__.API_BASE_URL` (no hardcoded `localhost`). |
| **M1/M2 API Gateway & Data Layer** | Python 3.12 + FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL 16 + Redis 7 | Strict layered architecture (`routes/` -> `services/` -> `repositories/`), async SSE (`/runs/{id}/events`), JWT auth, SlowAPI/Redis rate limiting, Pydantic validation, version-aware Redis cache keys. |
| **Shared Schemas** | Pydantic v2 + exported JSON Schemas (`schemas/`) | Single source of truth for all inter-service JSON payloads (`IdeaCard`, `StudentProfile`, `EvidenceItem`, `DimensionScore`, `VerdictResult`, `TraceRecord`). |
| **M3 Orchestrator** | Python 3.12 + FastAPI + `asyncio` state machine | Explicit state machines for Discover and Validate, `asyncio.gather` parallel scoring, retry/timeout policies, budget enforcement, approval pause/resume, partial re-run, step tracing. |
| **M4 Scout Agents** | Python 3.12 + FastAPI (`httpx` to M5 only) | Official API collectors for Hacker News (Firebase API), GitHub (REST API), Reddit (public JSON/OAuth API), and YC OSS / Product Hunt; scheduled CronJobs + on-demand triggers. |
| **M5 Tool Layer** | Python 3.12 + FastAPI + `urllib.robotparser` + `beautifulsoup4` + Redis cache | Sole external-egress service in K8s; enforces domain allow-list, per-domain token-bucket rate limits, `robots.txt`, backoff retries, and prompt-injection sanitization. |
| **M6 Knowledge Base & M6i Ingestion** | Qdrant (Vector Store) + `rank_bm25` (Keyword) + `sentence-transformers` (`all-MiniLM-L6-v2` embeddings + `ms-marco-MiniLM-L-6-v2` cross-encoder reranker) + PostgreSQL metadata | True hybrid retrieval (dense vector + BM25 + Reciprocal Rank Fusion + cross-encoder reranking) with date/source/niche filtering and strict `card_id#chunk` citation tracking. Runs cleanly on CPU. |
| **M7 Niche & Trend Analyst** | Python 3.12 + FastAPI + `scikit-learn` (TF-IDF + KMeans/HDBSCAN clustering) | Deterministic clustering, monthly launch/mention time series, slope-based rising/flat/saturated detection, and gap extraction without fabricated statistics. |
| **M8 Ideation & M9 Validation Agents** | Python 3.12 + FastAPI microservices | Bounded debate loop (<= 3 rounds) for Ideator/Gap Analyst/Skeptic; 4 parallel scoring agents covering all 6 dimensions with computed KB features + M10 rubric judgment. |
| **M10 Scoring Model & M10t Fine-Tuning** | `Qwen/Qwen2.5-1.5B-Instruct` (1.5B open model) + LoRA/QLoRA (`peft` + `trl`) + `llama-cpp-python` / FastAPI server + Hosted LLM fallback | 1.5B parameters (within 1B–3B), Apache-2.0 ungated weights, quantizable to GGUF for CPU Kubernetes serving, strict schema validation with 1 retry and logged hosted fallback. |
| **M11 Verdict Engine** | Pure Python 3.12 + FastAPI (zero LLM calls) | 100% deterministic gates, weighted 0–100 scoring, confidence check, sensitivity (`BORDERLINE`), challenge penalty, and what-if optimization backed by K8s ConfigMap rules. |
| **M12 Critic & Guardrails** | Python 3.12 + FastAPI | Verifies every claim against real KB `evidence_id`s, strips/neutralizes untrusted prompt injections, validates inputs, enforces budget approvals. |
| **M13 AgenticOps** | Python 3.12 + FastAPI + JSONL trace volume + Postgres `traces_index` + Prometheus `/metrics` | Unified `run_id` tracing, offline deterministic trace replay, versioned prompt/rubric registry, K8s evaluation Job, ingestion drift reporting, live observability dashboard. |
| **M14 Platform** | Docker (multi-stage non-root), GitHub Actions, Jenkins, Kubernetes (`kind` / `k3d` with Calico CNI) | Calico CNI guarantees real NetworkPolicy enforcement (`default-deny-egress`, M5-only internet egress). |

---

## 2. Overall System Architecture

```mermaid
flowchart TB
    User["Student (Browser)"] -->|HTTP / SSE| Ingress["K8s Ingress"]
    Ingress --> UI["M1 Web UI (React + Vite)"]
    UI -->|REST / SSE| GW["M1 API Gateway (FastAPI)"]

    GW <-->|SQL / Cache| M2[("M2 Postgres + Redis")]
    GW --> Orch["M3 Orchestrator (State Machine)"]

    Orch --> Analyst["M7 Niche & Trend Analyst"]
    Orch --> Ideation["M8 Idea Generator Agents\n(Ideator, Gap Analyst, Skeptic)"]
    Orch --> Validators["M9 Validation Agents\n(4 Parallel Scorers -> 6 Dims)"]
    Orch --> Verdict["M11 Verdict Engine\n(Deterministic, No LLM)"]
    Orch --> Critic["M12 Critic & Guardrails"]

    Validators --> Scorer["M10 Scoring Model\n(Fine-tuned 1.5B + Hosted Fallback)"]
    Ideation --> Critic
    Validators --> KB["M6 Knowledge Base (RAG)\nQdrant + BM25 + Reranker"]
    Analyst --> KB
    Orch -->|On-demand| Scouts["M4 Scout Agents"]
    Scouts -->|Only exit| Tools["M5 Tool Layer\n(Allow-list, robots.txt, Sanitizer)"]
    Tools -->|Internet Egress| Ext["External APIs\n(HN, GitHub, Reddit, YC)"]

    Ingestion["M6i Ingestion Jobs\n(CronJob / Job)"] --> Scouts
    Ingestion --> KB
    Finetune["M10t Offline Fine-Tuning\n(LoRA/QLoRA)"] -.->|Model Artifact| Scorer

    GW -.->|Traces / Metrics| Ops["M13 AgenticOps\n(Traces, Budgets, Eval, Drift, /metrics)"]
    Orch -.-> Ops
    Tools -.-> Ops
    Validators -.-> Ops
    Verdict -.-> Ops
    Critic -.-> Ops
```

---

## 3. Discover Workflow (M3 Supervisor)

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
    V1["1. Intake\nIdea + Profile;\nclarify if material\n(M1, M3)"] --> V2["2. Evidence\nSearch KB; scout on demand\nwith budget gate\n(M6, M4, M5)"]
    V2 --> V3["3. Parallel Scorers\n4 Scorers -> 6 Dimensions\nwith versioned rubrics\n(M9, M10)"]
    V2 --> V4["4. Computed Features\nSource counts, growth, clones\n(M6, M7)"]
    V3 --> V5["5. Deterministic Verdict\n4 Hard Gates -> Weighted Score\n-> Confidence\n(M11)"]
    V4 --> V5
    V5 --> V6["6. Challenge\nSkeptic objections &\nCritic claim check\n(M8, M12)"]
    V6 --> V7["7. Stability\nSensitivity (+/-20% wt, +/-1 score)\n& What-would-make-GO\n(M11)"]
    V7 --> V8["8. Card & Trace\nPersist version, emit card,\nrecord trace & cost\n(M1, M2, M13)"]
```

---

## 5. Module Responsibility Table

| Module | Directory | Responsibility | Key Endpoints |
|---|---|---|---|
| **M1 Web UI** | `services/ui` | 20 product screens, SSE live agent stream, Verdict Cards, runtime API config | `/`, `/health`, `/ready` |
| **M1/M2 Gateway & Data** | `services/gateway` | Auth, rate limits, input validation, Postgres repositories, versioned Redis cache | `/auth/*`, `/profile`, `/discover`, `/validate`, `/runs/*`, `/ideas/*`, `/compare`, `/metrics` |
| **M3 Orchestrator** | `services/orchestrator` | Discover/Validate state machines, parallel dispatch, retries, budgets, approvals | `POST /orchestrate/discover`, `POST /orchestrate/validate`, `POST /runs/{id}/approve`, `POST /runs/{id}/answer` |
| **M4 Scout Agents** | `services/scouts` | HN, GitHub, Reddit/YC collectors with rate limits & dedupe via M5 | `POST /scout/collect`, `/health`, `/ready` |
| **M5 Tool Layer** | `services/tool_layer` | Sole internet egress, allow-list, `robots.txt`, cache, prompt-injection sanitizer | `POST /fetch`, `/health`, `/ready` |
| **M6 Knowledge Base** | `services/knowledge_base` | Hybrid search (Qdrant + BM25 + Reranker), filters, freshness & coverage | `POST /search`, `POST /cards/upsert`, `GET /stats` |
| **M6i Ingestion Jobs** | `jobs/ingestion` | Fetch -> validate -> normalize -> dedupe -> chunk -> embed -> index -> snapshot | CLI / K8s Job & CronJob |
| **M7 Niche Analyst** | `services/niche_analyst` | Niche clustering, monthly time series, trend direction, market gaps | `POST /analyze`, `GET /niches`, `GET /gaps` |
| **M8 Ideation Agents** | `services/ideation` | Ideator, Gap Analyst, Skeptic debate loop (<= 3 rounds) | `POST /ideate`, `POST /skeptic/challenge` |
| **M9 Validation Agents** | `services/validators` | 4 parallel scoring agents producing 6 evidence-backed scores | `POST /score-all`, `/health`, `/ready` |
| **M10 Scoring Model** | `services/scoring_model` | Fine-tuned 1.5B LoRA model + schema validation + 1 retry + hosted fallback | `POST /score`, `/health`, `/ready` |
| **M10t Fine-Tuning** | `jobs/finetune` | Dataset builder (>=300, >=60 human-reviewed), LoRA trainer, 3-way evaluator | CLI / Colab/Kaggle scripts |
| **M11 Verdict Engine** | `services/verdict_engine` | Deterministic gates, weighted score, confidence, sensitivity, challenge, what-if | `POST /verdict`, `POST /whatif`, `POST /challenge` |
| **M12 Critic & Guardrails** | `services/critic` | Claim verification against KB evidence IDs, input/injection rails | `POST /check`, `POST /sanitize-check` |
| **M13 AgenticOps** | `services/agenticops` | Trace store & replay, budgets, prompt/rubric registry, drift reports, `/metrics` | `POST /trace`, `GET /runs/{id}/trace`, `GET /metrics`, `GET /drift` |
| **M14 Platform** | `.github/`, `Jenkinsfile`, `k8s/` | Protected `main`, PR checks, Jenkins pipeline, multi-stage non-root Docker + K8s | CI/CD & `idea-validator` namespace |

---

## 6. Database Relationship Diagram (M2 + M6 + M7)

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

---

## 7. Kubernetes Deployment & NetworkPolicy Architecture

```mermaid
flowchart TB
    subgraph Cluster["Kubernetes Namespace: idea-validator"]
        Ing["Ingress (Single Entry Point)"] --> UI["Deployment: ui"]
        Ing --> GW["Deployment: gateway (HPA)"]
        GW --> Orch["Deployment: orchestrator"]
        GW --> PG[("StatefulSet: postgres (PVC)")]
        GW --> RD[("StatefulSet: redis (PVC)")]
        Orch --> Agents["Deployments: ideation, validators, analyst, critic, verdict-engine"]
        Validators --> Model["Deployment: scoring-model (PVC)"]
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

## 8. CI/CD Pipeline (GitHub Actions + Jenkins)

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
