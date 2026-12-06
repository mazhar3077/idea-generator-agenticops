# Idea Generator with GO / NO-GO

**Course:** CS4032 Software Construction and Development (Fall 2026)  
**Team Members:**
- Syed Mazhar Nisar (24i-3077)
- Adnan Ali (24i-3129)

**Repository:** `https://github.com/mazhar3077/idea-generator-agenticops`

---

## 1. Overview and Main Features

Idea Generator with GO / NO-GO is an end-to-end multi-agent system that helps students discover and validate software project ideas against real market evidence.

- **Discover workflow:** Accepts a student profile (skills, hours/week, weeks available, team size, compute tier, goal) and optional niche wish, clusters market trends, runs a bounded Ideator / Gap Analyst / Skeptic / Critic debate loop (up to 3 rounds), and validates surviving ideas.
- **Validate workflow:** Evaluates a student-submitted idea, asks only clarifying questions that materially affect the outcome, retrieves KB evidence, runs 4 parallel scoring agents across 6 dimensions, and computes a deterministic verdict (`GO`, `PIVOT`, `NO-GO`, or `INSUFFICIENT_EVIDENCE`).
- **Deterministic M11 Verdict Engine:** Applies 4 hard gates (Evidence, Feasibility, Risk, Duplicate), profile-weighted scoring (`0-100`), floor checks (`1.5`), confidence gate (`< 0.5` abstains), 14-run sensitivity analysis (`BORDERLINE`), Challenge claim re-checking, and What-If `v2` versioning.
- **Hybrid RAG & Ingestion:** 1,735 deduplicated idea cards (4,769 chunks) from YC, Hacker News, and GitHub indexed with dense vectors + BM25 + Reciprocal Rank Fusion + cross-encoder reranking.
- **AgenticOps & Evaluation:** Per-run JSONL trace logging, deterministic offline trace replay, token/page/step/cost budgets, versioned prompt & rubric registry (`r1-63f0eb`), drift reports, `/metrics`, and an Observability dashboard.

---

## 2. Technology Stack

- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL 16, Redis 7, Qdrant
- **Frontend:** React 18, TypeScript, Vite, Vitest
- **RAG & ML:** `sentence-transformers`, `rank-bm25`, `qdrant-client`, `scikit-learn`, QLoRA (`Qwen/Qwen2.5-1.5B-Instruct`, PEFT/TRL)
- **Platform & DevOps:** Docker (18 multi-stage non-root images), GitHub Actions, Trivy, `kubeconform`, Jenkins (`Jenkinsfile`), Kubernetes (`kind` + Calico CNI)

---

## 3. System Modules (M1-M14)

| Module | Directory | Responsibility |
|---|---|---|
| M1 | `services/ui/`, `services/gateway/` | React 18 Web UI (port 8080) and FastAPI API Gateway (port 8000, sole public entry point) |
| M2 | `services/profile_cache/`, `jobs/migrations/` | Postgres ORM tables, Redis versioned cache keys, Alembic migrations |
| M3 | `services/orchestrator/` | Discover and Validate state machines, parallel dispatch, approval/clarification pauses |
| M4 | `services/scouts/` | Official API collectors (Hacker News, GitHub, YC) routed strictly through M5 |
| M5 | `services/tool_layer/` | Controlled internet egress, domain allow-list, `robots.txt`, rate limits, HTML/prompt sanitizer |
| M6 | `services/knowledge_base/` | Hybrid RAG search (dense + BM25 + RRF + cross-encoder reranking) |
| M6i | `jobs/ingestion/` | Deduplicated ingestion, chunking, embedding, snapshot export |
| M7 | `services/niche_analyst/` | Niche clustering, monthly time-series slopes, market gap extraction |
| M8 | `services/ideation/` | Ideator, Gap Analyst, and Skeptic bounded debate loop |
| M9 | `services/validators/` | 4 parallel scoring agents covering all 6 dimensions with `evidence_id` citations |
| M10 | `services/scoring_model/` | Fine-tuned 1.5B CPU scoring service with schema retry and hosted/deterministic fallback |
| M10t | `jobs/finetune/` | Idea-split JSONL dataset builder, validator, Colab QLoRA notebook, 3-way evaluator |
| M11 | `services/verdict_engine/` | Deterministic Python verdict engine (no LLM calls) |
| M12 | `services/critic/` | Claim verification against KB evidence and prompt-injection defense |
| M13 | `services/agenticops/` | Traces, replay, budgets, prompt/rubric registry, drift reports, `/metrics` |
| M14 | `.github/workflows/`, `Jenkinsfile`, `k8s/` | CI/CD pipelines, security scans, Kubernetes manifests, Calico NetworkPolicy |

---

## 4. Local Setup and Running

### Prerequisites
- Python 3.12+
- Node.js 22+
- Optional: Docker Desktop / `kubectl` / `kind` for container and cluster workflows

### Backend and Database Setup
```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate

pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements-dev.txt
cp .env.example .env
alembic -c jobs/migrations/alembic.ini upgrade head
uvicorn services.gateway.src.main:app --host 0.0.0.0 --port 8000
```

### Frontend Setup
```bash
cd services/ui
npm install
npm run dev
```

### Running via Docker Compose (Development)
```bash
docker compose up --build
```
- UI: `http://localhost:8080`
- Gateway API: `http://localhost:8000` (`/health`, `/ready`, `/metrics`)

---

## 5. Testing and Evaluation

```bash
# Lint and static type checks
ruff check schemas services tests jobs eval scripts
mypy schemas services/verdict_engine services/profile_cache services/orchestrator services/gateway services/tool_layer services/scouts services/knowledge_base services/niche_analyst services/ideation services/validators services/critic services/agenticops

# Backend unit, contract, behaviour, integration, and retrieval quality tests
pytest tests eval/retrieval/test_retrieval_quality.py -q

# Frontend tests and production build
cd services/ui && npm test && npm run build

# Full M13 evaluation harness and verdict tuning
python -m jobs.evaluation.src.run_eval --labelled eval/verdicts/labelled_ideas.jsonl --out eval/results/full_eval_report.json
python -m jobs.evaluation.src.tune_verdict
```

---

## 6. Fine-Tuning and Human Review Workflow (M10t)

```bash
# Validate dataset (396 examples, 66 distinct ideas, zero idea leakage)
python -m jobs.finetune.validate_dataset

# Human review of >= 60 examples (fast local browser UI, interactive CLI, or edit CSV)
python -m jobs.finetune.review_web --port 8765
python -m jobs.finetune.review_cli --interactive
# Or after editing data/finetune/human_review_sheet.csv:
python -m jobs.finetune.review_cli --import-csv data/finetune/human_review_sheet.csv

# GPU Training: run jobs/finetune/colab_finetune.ipynb on Google Colab (T4 GPU, auto-resumes via Drive)
# Controlled sweep (r=16 vs r=32, optional --include-3b benchmark) & 3-way evaluation:
python -m jobs.finetune.train_lora --sweep --device cuda
python -m jobs.finetune.eval_models --out eval/results/finetune_comparison.json
```

---

## 7. Kubernetes Deployment and CI/CD (M14)

- Full Kubernetes deployment instructions and Calico NetworkPolicy verification commands are in [k8s/README.md](k8s/README.md).
- GitHub Actions runs on every PR via `.github/workflows/pr-checks.yml` (lint, mypy, pytest, UI tests/build, `kubeconform -strict`, and 18 Docker builds + Trivy CRITICAL scans) and `.github/workflows/k8s-verify.yml` (`kind` + Calico CNI live deployment, `metrics-server` `kubectl top` readings, smoke tests, NetworkPolicy isolation, and `kubectl rollout undo`).
- Delivery pipeline definition is in `Jenkinsfile` (verified live on Jenkins `v2.580.3` with green Build #1 and failing eval-gate Build #2 Stage View screenshots in `.github/workflows/jenkins-verify.yml`), backed by `scripts/platform/{push_images,smoke_test,check_eval,test_network_policy,demo_rollout_rollback}.sh`.

---

## 8. Demo Workflow

1. Register/log in on the Web UI and save a Student Profile (`/profile`).
2. Run **Discover** or **Validate** with an idea and answer any clarifying question.
3. Inspect the **Verdict Card** (`GO`, `PIVOT`, `NO-GO`, or `INSUFFICIENT_EVIDENCE`), 6 dimension scores, evidence citations, 4 gates, and stability (`STABLE` / `BORDERLINE`).
4. Test **Challenge** on a claim and apply **What Would Make This GO?** to inspect Version 2.
5. Open `/observability` to inspect `/metrics`, run traces, and post-ingestion drift reports.

---

## 9. Known Limitations

- Private GitHub Free plan blocks branch protection rules via API (`HTTP 403`).
- `human_checked_count` in `data/finetune/manifest.json` / `audit_report.json` is honestly `0` (genuine human review of 60+ rows via `python -m jobs.finetune.review_web --port 8765` not yet performed).
- Hosted `gpt-4o-mini` row in `eval/results/finetune_comparison.json` records `BLOCKED_NO_API_KEY` (Base and Fine-Tuned ran on Colab T4). To complete the Hosted column (~`0.01 USD` estimated for 66 test prompts at OpenAI `gpt-4o-mini` rates), set `OPENAI_API_KEY` in environment and re-run `python -m jobs.finetune.eval_models --out eval/results/finetune_comparison.json`.
- PR #1 (`ad48a66`) and PR #2 (`498103e`, 23/23 CI checks green) were merged into `main` under `mazhar3077` without separate `Adnan3974` GitHub PR approval; `docs/CONTRIBUTIONS.md` signatures and instructor collaborator invites remain manual.
- Local Windows host lacks Docker Desktop, WSL2, and Java 17+, so Kubernetes (`kind` + Calico + `metrics-server`) and live Jenkins (`v2.580.3` Stage View) verification ran inside GitHub Actions Linux runners rather than on the local Windows machine.
