# Submission Readiness Checklist — CS4032 Semester Project

**Repository:** `mazhar3077/idea-generator-agenticops`  
**Authoritative Checklist:** `Semester_Project_Description.pdf` Section 6 & Master Prompt Section 17

---

## 1. Repository Deliverables

- [ ] **GitHub Repository Link:** Accessible to markers (authorized private access or `public` only with explicit user permission), containing all source code, Dockerfiles, `.github/workflows/`, `Jenkinsfile`, `k8s/`, `rubrics/`, `prompts/`, `config/`, `schemas/`, `jobs/finetune/`, `eval/`, and tests.
- [ ] **Protected `main` & Git Workflow:**
  - [ ] `Adnan3974` accepted collaborator invite (`write` permission) and verified active collaborator.
  - [ ] Branch protection / ruleset enabled on `main` (via GitHub Student Developer Pack Pro while private, or public only with explicit user permission) and verified by failed direct-push test.
  - [ ] Meaningful PRs with conventional commits and 2-member peer reviews.
  - [ ] 1 intentional merge conflict resolved via PR (`EV-GH-02`).
- [ ] **README & Operations Guides:**
  - [ ] Root `README.md` with exact executable commands for setup, local dev, DB migrations, ingestion, fine-tuning, testing, evaluation, Docker, K8s, Jenkins, and live demo.
  - [ ] `k8s/README.md` for bringing up the system on a fresh cluster with Calico NetworkPolicy.
  - [ ] `.env.example` with variable names only (zero committed secrets).

## 2. Core System & Technical Gates

- [ ] **One Deployable Unit Per Module (18 Custom Dockerfiles):** All M1–M13 + M6i + M10t + Migrations + Evaluation have independent multi-stage, non-root, SHA-tagged Dockerfiles (`docs/architecture/DOCKER_INVENTORY.md`).
- [ ] **M1 Web UI & Gateway:** All 20 screens functional, runtime `API_BASE_URL` configurable, JWT auth, rate limits, SSE live agent stream, all 16 public endpoints implemented & tested.
- [ ] **M2 Data & Cache:** Postgres schema + Alembic migrations; Redis cache keys include `idea_version`, `profile_version`, `rubric_version`, `engine_config_version`, `kb_collection_version`.
- [ ] **M3–M5 Discovery & Tool Layer:** State machines (`Discover` <= 3 debate rounds, `Validate` with clarifying questions); >= 3 official sources via M5 only; prompt-injection sanitizer + `robots.txt` + allow-list + rate limits.
- [ ] **M6 & M6i Knowledge Base:** >= 1,500 deduplicated cards from >= 3 sources with snapshots; hybrid search (`Qdrant` + `rank_bm25` -> `RRF` -> cross-encoder reranking); >= 20 hand-written retrieval eval queries passing quality gate.
- [ ] **M7–M9 Multi-Agent Pipeline:** Niche clustering & monthly trends (`M7`); Ideator/Gap/Skeptic/Critic (`M8`, separate container); 4 parallel scoring agents producing all 6 dimensions (`M9`, separate container) with strict `evidence_id` citation & abstention.
- [ ] **M10 & M10t Scoring Model:** >= 300 JSONL chat examples (split by idea, disjoint from verdict eval set), **>= 60 genuinely human-reviewed**, `Qwen2.5-1.5B-Instruct` QLoRA trained on Colab/Kaggle GPU, GGUF CPU container (`POST /score`) with 1 retry + logged hosted fallback, 3-way comparison table + failure case.
- [ ] **M11 Deterministic Verdict Engine:** Zero LLM calls; all 4 hard gates (`evidence`, `feasibility` with hours gap, `risk`, `duplicate`); weighted score; confidence `< 0.5` abstention; floor on first 5 dims; 14-run sensitivity (`BORDERLINE`); challenge penalty; what-if `v2`; ConfigMap-driven; comprehensive unit tests.
- [ ] **M12 & M13 Guardrails & AgenticOps:** Claim verification, injection resistance, per-run budgets & approval gate, JSONL trace store + offline deterministic replay, versioned prompt/rubric registry, evaluation harness Job, post-ingestion drift report, `/metrics` + live dashboard.
- [ ] **M14 Platform:** GitHub Actions green & failing runs, Jenkins green & failing runs, full K8s deployment in `idea-validator` namespace, Calico NetworkPolicy verified (`non-M5` blocked, `M5` allowed), `kubectl top` resource tuning, `RollingUpdate` + `kubectl rollout undo` verified.

## 3. Documentation, Report & Evidence Deliverables

- [ ] **Architecture & Traceability:** `docs/architecture/ARCHITECTURE.md`, `DOCKER_INVENTORY.md`, `K8S_INVENTORY.md`, `docs/REQUIREMENTS_TRACEABILITY.md` (all statuses updated with verified evidence).
- [ ] **Design Decision Records (>= 3):** `docs/decisions/001-*.md`, `002-*.md`, `003-*.md` following Guide Section 11.1 template with real observed numbers.
- [ ] **AI Usage Log:** `docs/AI_USAGE_LOG.md` accurately recording AI usage, edits, and rationale.
- [ ] **Contribution Table:** `docs/CONTRIBUTIONS.md` with actual member names, roll numbers, hours, signatures, matching Git history (`git shortlog`).
- [ ] **Final Report PDF (`<= 10 pages` excluding screenshots):** `docs/reports/final_report.pdf` covering all 12 required sections from Prompt Section 14 / Description Section 6.2.
- [ ] **Screenshot Collection:** All 20+ genuine screenshots in `docs/screenshots/` indexed in `docs/EVIDENCE_INDEX.md` with one-line captions.
