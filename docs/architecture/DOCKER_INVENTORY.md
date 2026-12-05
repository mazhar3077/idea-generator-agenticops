# Docker Image & Container Inventory (One Deployable Unit Per Module)

Every custom image uses:
- **Multi-stage build** (`builder` -> minimal runtime image)
- **Pinned base images and pinned dependency versions** (`requirements.txt` / `package-lock.json`)
- **Non-root execution** (`USER app` / non-root Nginx UID `101`)
- **`.dockerignore`** at repo root / build context
- **Commit-SHA tagging** (`<registry>/<image>:<git-sha7>`, never `latest` alone)
- **CI security scanning** via Trivy (`severity: CRITICAL`, `exit-code: 1`)

| # | Module | Image Name | Dockerfile Path | Base Image | Port | Execution Role |
|---|---|---|---|---|---|---|
| 1 | **M1 (UI)** | `idea-ui` | `services/ui/Dockerfile` | `node:22-alpine` -> `nginxinc/nginx-unprivileged:1.27-alpine` | `8080` | Web UI SPA + runtime `env.js` API URL injection |
| 2 | **M1 (Gateway)** | `idea-gateway` | `services/gateway/Dockerfile` | `python:3.12-slim` | `8000` | Public API gateway + M2 layered services/repositories + SSE |
| 3 | **M2 (Migrations)** | `idea-migrations` | `jobs/migrations/Dockerfile` | `python:3.12-slim` | — | Alembic schema migrations (`Job/db-migrate`) |
| 4 | **M3 (Orchestrator)** | `idea-orchestrator` | `services/orchestrator/Dockerfile` | `python:3.12-slim` | `8000` | Discover/Validate state machines, parallel dispatch, budgets |
| 5 | **M4 (Scouts)** | `idea-scouts` | `services/scouts/Dockerfile` | `python:3.12-slim` | `8000` | On-demand collector API + scheduled K8s CronJobs (HN, GitHub, Reddit/YC) |
| 6 | **M5 (Tool Layer)** | `idea-tool-layer` | `services/tool_layer/Dockerfile` | `python:3.12-slim` | `8000` | Sole external internet egress (`allow-list`, `robots.txt`, sanitizer, cache) |
| 7 | **M6 (Knowledge Base)** | `idea-knowledge-base` | `services/knowledge_base/Dockerfile` | `python:3.12-slim` | `8000` | Hybrid RAG (`Qdrant` + `rank_bm25` + RRF + `ms-marco-MiniLM-L-6-v2`) |
| 8 | **M6i (Ingestion)** | `idea-ingestion` | `jobs/ingestion/Dockerfile` | `python:3.12-slim` | — | Repeatable KB ingestion pipeline (`Job` / `CronJob`) |
| 9 | **M7 (Niche Analyst)** | `idea-niche-analyst` | `services/niche_analyst/Dockerfile` | `python:3.12-slim` | `8000` | Niche clustering, monthly time series, trend direction, gaps |
| 10 | **M8 (Ideation)** | `idea-ideation` | `services/ideation/Dockerfile` | `python:3.12-slim` | `8000` | Ideator, Gap Analyst, Skeptic debate loop (<= 3 rounds) |
| 11 | **M9 (Validators)** | `idea-validators` | `services/validators/Dockerfile` | `python:3.12-slim` | `8000` | 4 parallel scoring agents producing 6 rubric-versioned dimension scores |
| 12 | **M10 (Scoring Model)** | `idea-scoring-model` | `services/scoring_model/Dockerfile` | `python:3.12-slim` | `8000` | Fine-tuned 1.5B GGUF CPU inference (`POST /score`) + hosted fallback |
| 13 | **M10t (Fine-Tuning)** | `idea-finetune` | `jobs/finetune/Dockerfile` | `python:3.12-slim` | — | Dataset builder/validator/evaluator (GPU training runs via Colab/Kaggle notebook) |
| 14 | **M11 (Verdict Engine)** | `idea-verdict-engine` | `services/verdict_engine/Dockerfile` | `python:3.12-slim` | `8000` | Pure deterministic gates, scoring, sensitivity, challenge, what-if |
| 15 | **M12 (Critic)** | `idea-critic` | `services/critic/Dockerfile` | `python:3.12-slim` | `8000` | Evidence claim verification, prompt-injection & input guardrails |
| 16 | **M13 (AgenticOps)** | `idea-agenticops` | `services/agenticops/Dockerfile` | `python:3.12-slim` | `8000` | JSONL trace store, replay, registry, drift reporting, `/metrics` |
| 17 | **M13 (Eval Harness)** | `idea-evaluation` | `jobs/evaluation/Dockerfile` | `python:3.12-slim` | — | Labelled evaluation harness (`Job/eval-harness` + Jenkins nightly) |

**Stateful Infrastructure Images (Pinned Versions):**
- `postgres:16.4-alpine` (M2 relational store + KB metadata)
- `redis:7.4-alpine` (M2 versioned verdict/retrieval cache + M5 fetch cache)
- `qdrant/qdrant:v1.12.1` (M6 vector store)
