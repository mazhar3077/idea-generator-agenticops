# Architecture & Technology Selection — Idea Generator with GO / NO-GO

**Course:** CS4032 Software Construction and Development  
**Authoritative Specs:** `Semester_Project_Description.pdf`, `Semester_Project_Guide.pdf`  
**Kubernetes Namespace:** `idea-validator`  
**GitHub Repository:** `mazhar3077/idea-generator-agenticops` (Private)

---

## 1. Architectural Principle: One Deployable Unit Per Module

Per `Semester_Project_Description.pdf` (Sections 1.2 & 4) and `Semester_Project_Guide.pdf` (Section 4.1), every module has a **strictly disjoint responsibility, source directory, deployment artifact, Kubernetes workload (where applicable), API contract, test suite, and evidence path**:

- **M1 (`services/ui/` + `services/gateway/`):** Web UI SPA + API Gateway (the sole external entrance).
- **M2 (`services/profile_cache/` + `jobs/migrations/`):** Profile, Session, and Cache (dedicated layered backend `routes/ -> services/ -> repositories/` + Alembic migrations + Postgres & Redis StatefulSets — completely separate from M1 `services/gateway/`).
- **M3–M13, M6i, M10t:** Each has its own dedicated `services/*/` or `jobs/*/` directory and Dockerfile.
- **M14 (Platform):** Infrastructure, CI/CD, and Kubernetes control-plane artifacts (`.github/workflows/`, `Jenkinsfile`, `k8s/`, `scripts/platform/`), not an application container.

---

## 2. Complete M1–M14 Module Mapping (Zero Overlap)

| Mod | Exact Responsibility | Source Directory | Dockerfile / Artifact | Kubernetes Workload | API / Execution Contract | Associated Tests | Evidence Paths |
|---|---|---|---|---|---|---|---|
| **M1** | **Web UI & API Gateway:** Sole user entrance; 20-screen React SPA with runtime `API_BASE_URL`; FastAPI gateway with auth, rate limits, input validation, SSE stream | `services/ui/`, `services/gateway/` | `services/ui/Dockerfile` (`idea-ui`), `services/gateway/Dockerfile` (`idea-gateway`) | `Deployment/ui`, `Deployment/gateway` (+ `HPA/gateway`) | 16 public endpoints (`/auth/*`, `/profile`, `/discover`, `/validate`, `/runs/*`, `/ideas/*`, `/compare`, `/metrics`), `/health`, `/ready` | `services/ui` Vitest tests, `tests/contract/test_gateway_api.py`, `tests/integration/test_gateway_orchestrator.py` | `docs/screenshots/ui_*.png` (`EV-UI-01..07`) |
| **M2** | **Profile, Session & Cache:** Users, profiles, ideas, versions, verdicts, scores, approvals, traces_index, conversations; versioned Redis caching; Alembic migrations | `services/profile_cache/`, `jobs/migrations/` | `services/profile_cache/Dockerfile` (`idea-profile-cache`), `jobs/migrations/Dockerfile` (`idea-migrations`), `postgres:16.4-alpine`, `redis:7.4-alpine` | `Deployment/profile-cache`, `Job/db-migrate`, `StatefulSet/postgres` (PVC), `StatefulSet/redis` (PVC) | Internal `/internal/{users,profiles,ideas,runs,cache}`, `/health`, `/ready` | `tests/unit/test_cache_keys.py`, `tests/integration/test_db_migrations.py`, `tests/integration/test_cache_invalidation.py` | `docs/screenshots/ui_profile.png` (`EV-UI-01`), `EV-K8S-01` |
| **M3** | **Orchestrator:** Discover & Validate state machines, parallel agent execution, retries, timeouts, budgets, approval checkpoints, partial re-run, step tracing | `services/orchestrator/` | `services/orchestrator/Dockerfile` (`idea-orchestrator`) | `Deployment/orchestrator` | `POST /orchestrate/{discover,validate}`, `POST /orchestrate/runs/{id}/{answer,approve,cancel}`, `/health`, `/ready` | `tests/unit/test_orchestrator_state_machine.py`, `tests/integration/test_orchestrator_agents.py`, `tests/behaviour/test_tool_timeout.py` | `docs/screenshots/ui_live_agents.png` (`EV-UI-03`), `EV-OPS-03` |
| **M4** | **Scout Agents:** Scheduled & on-demand collection from >= 3 official APIs (HN Firebase, GitHub REST, Reddit/YC) via M5 only; rate limits, backoff, dedupe | `services/scouts/` | `services/scouts/Dockerfile` (`idea-scouts`) | `Deployment/scouts`, `CronJob/scout-{hn,github,reddit}` | `POST /scout/collect`, `/health`, `/ready` | `tests/unit/test_scouts.py`, `tests/behaviour/test_empty_source.py`, `tests/integration/test_scouts_via_m5.py` | `EV-K8S-01`, `data/raw/` logs |
| **M5** | **Tool Layer:** Sole internet egress; domain allow-list, connectors, rate limits, `robots.txt`, cache, retries/timeouts, prompt-injection sanitizer | `services/tool_layer/` | `services/tool_layer/Dockerfile` (`idea-tool-layer`) | `Deployment/tool-layer` (sole pod allowed HTTPS egress in `NetworkPolicy`) | `POST /fetch`, `/health`, `/ready` | `tests/unit/test_tool_layer_sanitizer.py`, `tests/behaviour/test_poisoned_page.py`, `scripts/platform/test_network_policy.sh` | `docs/screenshots/k8s_network_policy.png` (`EV-K8S-03`) |
| **M6** | **Knowledge Base (RAG):** Searchable idea cards & chunks; hybrid search (`Qdrant` + `rank_bm25` -> `RRF` -> cross-encoder reranking); date/source/niche filters; freshness & coverage | `services/knowledge_base/` | `services/knowledge_base/Dockerfile` (`idea-knowledge-base`), `qdrant/qdrant:v1.12.1` | `Deployment/knowledge-base`, `StatefulSet/qdrant` (PVC) | `POST /search`, `POST /cards/upsert`, `GET /stats`, `/health`, `/ready` | `tests/unit/test_retrieval.py`, `tests/integration/test_kb_vector_store.py`, `eval/retrieval/test_retrieval_quality.py` | `docs/screenshots/ops_retrieval_result.png`, `eval/results/retrieval_eval.json` (`EV-OPS-01`) |
| **M6i** | **Ingestion Jobs:** Repeatable fetch -> validate -> normalize -> dedupe -> chunk -> embed -> index -> snapshot (>= 1,500 cards, >= 3 sources) | `jobs/ingestion/` | `jobs/ingestion/Dockerfile` (`idea-ingestion`) | `Job/kb-initial-ingest`, `CronJob/kb-scheduled-ingest`, `PVC/data-snapshots-pvc` | Batch CLI (`--source`, `--snapshot-dir`) | `tests/unit/test_ingestion_dedupe.py`, `tests/integration/test_ingestion_repeatability.py` | `eval/results/ingestion_stats.json`, `data/snapshots/` |
| **M7** | **Niche & Trend Analyst:** Cluster cards into named niches, monthly time series, trend direction (rising/flat/saturated), market gaps feeding M8 & M9 | `services/niche_analyst/` | `services/niche_analyst/Dockerfile` (`idea-niche-analyst`) | `Deployment/niche-analyst` | `POST /analyze`, `GET /niches`, `GET /gaps`, `/health`, `/ready` | `tests/unit/test_niche_trends.py`, `tests/integration/test_analyst_kb.py` | `eval/results/niche_trends.json` |
| **M8** | **Idea Generator Agents:** Ideator, Gap Analyst, Skeptic debate loop (<= 3 rounds), evidence-backed objections drop weak ideas | `services/ideation/` | `services/ideation/Dockerfile` (`idea-ideation`) | `Deployment/ideation` | `POST /ideate`, `POST /skeptic/challenge`, `/health`, `/ready` | `tests/unit/test_debate_loop.py`, `tests/integration/test_ideation_flow.py` | `docs/screenshots/ui_discover_results.png` (`EV-UI-02`) |
| **M9** | **Validation Agents:** 4 parallel scoring agents producing all 6 rubric-versioned `DimensionScore`s (`0–5` score, `0–1` conf, `evidence_ids`, computed features, abstention) | `services/validators/` | `services/validators/Dockerfile` (`idea-validators`) | `Deployment/validators` | `POST /score-all`, `/health`, `/ready` | `tests/unit/test_validators_schema.py`, `tests/integration/test_parallel_scorers.py`, `tests/behaviour/test_invalid_scorer_json.py`, `tests/unit/test_abstention.py` | `docs/screenshots/ui_verdict_card.png` (`EV-UI-04`) |
| **M10** | **Scoring Model:** Open 1B–3B model (`Qwen2.5-1.5B-Instruct` GGUF) serving structured rubric scoring on CPU, schema validation, 1 retry + logged hosted fallback | `services/scoring_model/` | `services/scoring_model/Dockerfile` (`idea-scoring-model`) | `Deployment/scoring-model`, `Job/model-import`, `PVC/model-weights-pvc` | `POST /score`, `/health`, `/ready` | `tests/unit/test_scoring_model_fallback.py`, `tests/contract/test_scoring_api.py` | `docs/screenshots/ops_finetune_comparison.png` (`EV-OPS-02`) |
| **M10t** | **Fine-Tuning Pipeline:** >= 300 idea-split JSONL chat examples (>= 60 human-checked), QLoRA training on Colab/Kaggle GPU, 3-way evaluation + failure case | `jobs/finetune/` | `jobs/finetune/Dockerfile` (`idea-finetune`) + `jobs/finetune/colab_finetune.ipynb` | None (offline external GPU training + local CLI eval; release asset weights) | CLI (`build_dataset.py`, `review_cli.py`, `validate_dataset.py`, `train_lora.py`, `eval_models.py`) | `tests/unit/test_dataset_builder.py`, `jobs/finetune/validate_dataset.py` | `eval/results/finetune_comparison.json`, `docs/screenshots/ops_finetune_comparison.png` (`EV-OPS-02`) |
| **M11** | **Verdict Engine:** Pure deterministic code (no LLM); 4 hard gates, 6D weighted score, confidence gate, sensitivity (`14` runs / `BORDERLINE`), challenge, what-if | `services/verdict_engine/` | `services/verdict_engine/Dockerfile` (`idea-verdict-engine`) | `Deployment/verdict-engine`, `ConfigMap/verdict-config` | `POST /verdict`, `POST /whatif`, `POST /challenge`, `/health`, `/ready` | `tests/unit/test_verdict_engine.py`, `tests/unit/test_verdict_gates.py`, `tests/unit/test_sensitivity_whatif.py`, `tests/unit/test_challenge.py` | `eval/results/verdict_tuning.json` (`EV-OPS-06`), `EV-UI-04..07` |
| **M12** | **Critic & Guardrails:** Claim verification against KB `evidence_id`s, prompt-injection defense, input validation rail, budget approval gate | `services/critic/` | `services/critic/Dockerfile` (`idea-critic`) | `Deployment/critic` | `POST /check`, `POST /sanitize`, `/health`, `/ready` | `tests/unit/test_guardrails.py`, `tests/behaviour/test_poisoned_page.py`, `tests/integration/test_claim_check.py` | `docs/screenshots/ui_challenge.png` (`EV-UI-05`), `EV-OPS-04` |
| **M13** | **AgenticOps:** JSONL + DB tracing (`run_id`), deterministic replay, budgets, prompt/rubric registry, K8s eval harness, drift reports, `/metrics` | `services/agenticops/`, `jobs/evaluation/` | `services/agenticops/Dockerfile` (`idea-agenticops`), `jobs/evaluation/Dockerfile` (`idea-evaluation`) | `Deployment/agenticops`, `PVC/traces-pvc`, `Job/eval-harness` | `POST /trace`, `GET /runs/{id}/trace`, `GET /metrics`, `GET /drift`, `/health`, `/ready` | `tests/unit/test_tracing_budgets.py`, `tests/integration/test_trace_replay.py`, `tests/unit/test_drift_report.py`, `tests/integration/test_metrics.py` | `docs/screenshots/ops_{trace,dashboard,drift_report}.png` (`EV-OPS-03..05`) |
| **M14** | **Platform:** GitHub PR workflow & protection, GitHub Actions, Jenkins delivery pipeline, Docker standards, K8s cluster, Calico NetworkPolicy, rollout & rollback | `.github/workflows/`, `Jenkinsfile`, `k8s/`, `scripts/platform/` | Platform & CI/CD definitions (no app container image) | `Namespace/idea-validator`, `Ingress/idea-ingress`, `NetworkPolicy/*`, `ConfigMap/*`, `Secret/*` | Validates `/health`, `/ready`, `/metrics` across M1–M13; CI/CD & K8s control plane | `pr-checks.yml`, `Jenkinsfile`, `scripts/platform/{smoke_test,test_network_policy,demo_rollout_rollback}.sh` | `docs/screenshots/{github_*,jenkins_*,k8s_*}.png` (`EV-GH-01..04`, `EV-JK-01..02`, `EV-K8S-01..04`) |

---

## 3. Overall System Architecture

```mermaid
flowchart TB
    User["Student (Browser)"] -->|HTTP / SSE| Ingress["K8s Ingress (M14)"]
    Ingress --> UI["M1 Web UI (Deployment: ui)"]
    UI -->|REST / SSE| GW["M1 API Gateway (Deployment: gateway)"]

    GW -->|SQL / Cache API| PC["M2 Profile, Session & Cache (Deployment: profile-cache)"]
    PC <--> PG[("M2 Postgres StatefulSet")]
    PC <--> RD[("M2 Redis StatefulSet")]
    GW --> Orch["M3 Orchestrator (Deployment: orchestrator)"]

    Orch --> Analyst["M7 Niche Analyst (Deployment: niche-analyst)"]
    Orch --> Ideation["M8 Ideation Agents (Deployment: ideation)"]
    Orch --> Validators["M9 Validation Agents (Deployment: validators)"]
    Orch --> Verdict["M11 Verdict Engine (Deployment: verdict-engine)"]
    Orch --> Critic["M12 Critic & Guardrails (Deployment: critic)"]

    Validators --> Scorer["M10 Scoring Model (Deployment: scoring-model)"]
    Ideation --> Critic
    Validators --> KB["M6 Knowledge Base (Deployment: knowledge-base)"]
    Ideation --> KB
    Analyst --> KB
    KB <--> QD[("M6 Qdrant StatefulSet")]
    Orch -->|On-demand| Scouts["M4 Scout Agents (Deployment: scouts)"]
    Scouts -->|Only exit| Tools["M5 Tool Layer (Deployment: tool-layer)"]
    Tools -->|Allowed HTTPS 443| Ext["External APIs (HN, GitHub, Reddit, YC)"]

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

### 5.2 M11 Deterministic Verdict Engine (Assignment Rules vs. Configurable Design Choices)
All weights, thresholds, floors, and feasibility parameters are externalized in `config/verdict_config.yaml` and mounted via `ConfigMap/verdict-config`.

1. **Hard-Gate Precedence (Assignment Rule — Evaluated First; First Failure Decides Verdict):**
   - **Gate 1 — `evidence` (Assignment Rule):** Passes iff `unique_sources >= 3` AND `unique_platforms >= 2`. Failure -> `INSUFFICIENT_EVIDENCE` (states exact missing sources/platforms).
   - **Gate 2 — `feasibility` (Assignment Rule + Configurable Design Formula):**
     - *Assignment requirement:* Estimated build effort must fit the student's available hours; otherwise verdict is `NO-GO` with the hours gap stated (`Description` Section 5.2), and a 200-hour team vs. 20-hour solo student must yield appropriately distinct outcomes (`Description` Section 2).
     - *UnSpecified by assignment (Configurable Design Decision):* `Guide` Section 2.1 collects `hours_per_week`, `weeks_available`, and `team_size` without specifying a team-scaling formula. We define `hours_per_week` explicitly in the UI and schema as **weekly hours per team member**, and compute available capacity as:
       $$
       \text{available\_hours} = \text{hours\_per\_week} \times \text{weeks\_available} \times \big(1 + \alpha \cdot (\text{team\_size} - 1)\big)
       $$
       where `team_coordination_factor` $\alpha \in [0.0, 1.0]$ is **configurable in `verdict-config`** (default $\alpha = 0.75$).
     - *Individual vs. team handling:* For `team_size == 1`, the multiplier is identically `1.0` (`available_hours = hours_per_week * weeks_available`, e.g., `10 * 2 = 20h`). For `team_size > 1`, $\alpha = 0.75$ models communication, code-review, and integration overhead (Brooks' Law) rather than assuming zero-overhead linear scaling ($\alpha = 1.0$ remains selectable via config without code edits).
     - *Pass/Fail & Gap Reporting:* Passes iff `estimated_effort_hours <= available_hours`. On failure, `hours_gap = round(estimated_effort_hours - available_hours, 1)`, verdict is `NO-GO`, and the gate detail states: `"Feasibility gate failed: estimated effort {estimated_effort_hours}h exceeds available capacity {available_hours}h by {hours_gap}h."`
   - **Gate 3 — `risk` (Assignment Rule):** Passes iff no legal or safety blocker flag is raised (`risk_blocker is None`). Failure -> `NO-GO`, naming the exact blocker.
   - **Gate 4 — `duplicate` (Assignment Rule):** Passes iff no existing KB product has the same core features for the same user, **unless** `differentiation >= 3.0`. Failure -> `NO-GO`, naming the existing product.
2. **Weight Normalization & Weighted Score (Assignment Rule):**
   - Goal presets (`startup`: `25/20/20/15/15/5`; `portfolio`: `15/15/15/25/10/20`; `course_project`: `10/10/15/35/10/20`) are validated and normalized so $\sum_{i=1}^6 w_i = 100.0$ ($w_i = 100 \cdot w_i^{\text{raw}} / \sum_j w_j^{\text{raw}}$).
   - Weighted score: $\text{score} = \frac{1}{5}\sum_{i=1}^{6} w_i \cdot s_i \in [0, 100]$.
3. **Confidence Calculation (Assignment Rule):**
   - $\text{confidence} = 0.7 \times \left(\frac{1}{6}\sum_{i=1}^{6} c_i\right) + 0.3 \times \min\left(1.0, \frac{\text{unique\_sources}}{5}\right)$
   - If $\text{confidence} < 0.5$: verdict = `INSUFFICIENT_EVIDENCE`.
4. **Thresholds & Floor (Assignment Rule — Starting Values Tunable in ConfigMap):**
   - Starting values: `T_go = 70.0`, `T_no = 50.0`, `floor = 1.5`.
   - Floor check applies **only to the first five dimensions** (`demand_pain`, `competition`, `differentiation`, `feasibility`, `risk`), excluding `learning`.
   - `score < T_no` -> `NO-GO`; `score >= T_go` AND $\min(s_1 \dots s_5) \ge \text{floor}$ -> `GO`; otherwise -> `PIVOT` (naming `weakest_dimension`).
5. **Challenge Adjustment (Assignment Rule):**
   - Each M12-accepted evidence-backed objection lowers the matching dimension score by `0.5` (max total reduction `1.0` per dimension, clamped $\ge 0.0$) and lowers its confidence by `0.1` (clamped $\ge 0.0$). Unsupported objections are discarded. Full verdict & sensitivity recompute afterward.
6. **Sensitivity Analysis (`14` Runs) & `BORDERLINE` Behavior (Assignment Rule):**
   - `12` weight perturbations (`+20%` and `-20%` on each weight $w_k$, redistributing $\Delta = w_k - w'_k$ proportionally across the remaining 5 weights so $\sum w' = 100.0$) + `2` score perturbations (`+1.0` and `-1.0` clamped to `[0, 5]` on the least confident dimension).
   - Re-evaluates the full deterministic verdict rule on all `14` runs; if any run changes the verdict -> `stability = "BORDERLINE"` with exact flip details; otherwise `"STABLE"`.
7. **What-Would-Make-This-GO & Versioning (Assignment Rule):**
   - Computes minimal meaningful change(s) reaching `GO` (preferring stable `GO` where possible); applying a change creates a new `idea_version`, re-runs affected stages, persists versioned rows in M2, and keys Redis cache by the new `idea_version`.

### 5.3 Hybrid Retrieval Pipeline (M6)
1. Metadata filter (`published_at`, `source`, `niche_tags`).
2. Parallel **Dense Vector Search** (`Qdrant`, `all-MiniLM-L6-v2`, top-50) + **Sparse Keyword Search** (`rank_bm25`, top-50).
3. **Reciprocal Rank Fusion (RRF)**: $\text{RRF}(d) = \sum_r \frac{1}{60 + \text{rank}_r(d)}$ -> top-25 candidates.
4. **Cross-Encoder Reranking** (`cross-encoder/ms-marco-MiniLM-L-6-v2`) -> ranked `EvidenceItem` records preserving `evidence_id` (`card_<id>#c<idx>`), `card_id`, `source`, `url`, `quote`, and `retrieved_at`.

### 5.4 Fine-Tuning Execution Plan (M10t / M10)
Local machine has 8 CPU cores and no NVIDIA GPU:
- **Dataset (`jobs/finetune/build_dataset.py`):** >= 300 JSONL chat examples across all 6 dimensions and 0–5 score levels, **split by idea (80/20)**, strictly disjoint from `eval/verdicts/labelled_ideas.jsonl`.
- **Human Review (`>= 60` examples):** Reviewed and corrected via `jobs/finetune/review_cli.py` (`human_checked: true`, `reviewer`, `reviewed_at`).
- **External Free GPU Training:** `jobs/finetune/colab_finetune.ipynb` / `train_lora.py` on **Google Colab (T4) or Kaggle (P100/T4)** using `Qwen/Qwen2.5-1.5B-Instruct` + QLoRA (`peft`, `trl`), merged & quantized to **GGUF Q4_K_M** (~1.0 GB), published as a release artifact (not committed to Git).
- **CPU Serving (`services/scoring_model`):** `llama-cpp-python` CPU server behind `POST /score` with schema validation, 1 retry, and logged hosted-LLM fallback.

### 5.5 Frontend Screen Map (M1 — 20 Screens)
1. Landing (`/`) | 2. Register (`/register`) | 3. Login (`/login`) | 4. Onboarding (`/onboarding`) | 5. Profile Editor (`/profile`) | 6. Main Dashboard (`/dashboard`) | 7. Discover Workspace (`/discover`) | 8. Live Agent Activity (stream panel) | 9. Generated Idea Results (`/discover/results/:runId`) | 10. Validate Workspace (`/validate`) | 11. Clarification Interface (`/runs/:id/clarify`) | 12. Verdict Card (`/ideas/:id`) | 13. Evidence Viewer (drawer) | 14. Challenge Interface (drawer/tab) | 15. What-If Interface (panel/tab) | 16. Idea History (`/ideas`) | 17. Idea Comparison (`/compare`) | 18. Run History (`/runs`) | 19. Observability Dashboard (`/observability`) | 20. Settings (`/settings`).

---

## 6. Database Relationship Diagram & Redis Cache Key Schema (M2 + M6 + M7)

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

**Redis Cache Key Schema (Owned by M2 `services/profile_cache`):**
- Verdict key: `verdict:{idea_id}:iv{idea_version}:pv{profile_version}:rv{rubric_version}:ev{engine_config_version}:kb{kb_collection_version}`
- Retrieval key: `retrieval:{sha256(query_and_filters)}:kb{kb_collection_version}`

---

## 7. Kubernetes Deployment & NetworkPolicy Architecture (M14)

```mermaid
flowchart TB
    subgraph Cluster["Kubernetes Namespace: idea-validator (Calico CNI)"]
        Ing["Ingress (Single Entry Point)"] --> UI["Deployment: ui (M1)"]
        Ing --> GW["Deployment: gateway (M1 + HPA)"]
        GW --> PC["Deployment: profile-cache (M2)"]
        PC --> PG[("StatefulSet: postgres (PVC)")]
        PC --> RD[("StatefulSet: redis (PVC)")]
        GW --> Orch["Deployment: orchestrator (M3)"]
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
    Tools -->|Allowed HTTPS 443| Net["Internet (HN, GitHub, Reddit, YC)"]
    All -.-x|Default-Deny Egress| Net
```

---

## 8. CI/CD Pipeline (M14 — GitHub Actions + Jenkins)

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

## 9. GitHub Collaboration & Branch Protection Status (Verified Findings)
- **Repository:** `mazhar3077/idea-generator-agenticops` (`PRIVATE`, default branch `main`). Visibility will **not** be changed without explicit user permission.
- **Collaborator Status (verified via `gh api`):** `Adnan3974` has accepted the repository invitation and is an **active collaborator** with `role_name: write` (`pull: true`, `push: true`, `triage: true`; zero pending invitations remain). Feature branches (`feat/...`) + PRs requesting genuine review from `Adnan3974` are used for collaboration.
- **Branch Protection Status (verified via `gh api`):** `GET /branches/main/protection` and `GET /rulesets` returned **`HTTP 403`: `"Upgrade to GitHub Pro or make this repository public to enable this feature."`** Native branch protection on `main` is **NOT active** on this private Free-tier repository.
- **Steps to Unlock Private-Repo Branch Protection via GitHub Student Developer Pack:**
  1. **Eligibility:** Enrolled in a degree- or diploma-granting institution (e.g., university/college, age >= 13) with a personal GitHub account (`mazhar3077`).
  2. **Prepare Account:** Enable Two-Factor Authentication (`Settings -> Password and authentication`), add and verify your university email (e.g., `@nu.edu.pk`) in `Settings -> Emails`, and ensure your GitHub billing/profile name matches your student ID.
  3. **Apply:** Visit `https://education.github.com/pack` -> **Sign up for Student Developer Pack** -> select **Student** -> select institution & verified academic email -> upload/capture dated proof of enrollment (student ID card or official enrollment/transcript document).
  4. **Configure Protection Once Approved:** Approval upgrades `mazhar3077` to **GitHub Pro**, unlocking branch protection on private repos (`Settings -> Branches -> Add branch protection rule` on `main`: require PR, require 1 review from `Adnan3974`, require GitHub Actions checks, block force-push & branch deletion).
  5. **Interim Safeguard:** Until Pro is active, follow a strict PR-only branch workflow with `pr-checks.yml` and keep branch protection marked `BLOCKED` in traceability until enabled and verified via a rejected direct push.
