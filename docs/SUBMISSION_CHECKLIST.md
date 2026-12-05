# Submission Readiness Checklist — CS4032 Semester Project

**Repository:** `mazhar3077/idea-generator-agenticops`  
**Authoritative Checklist:** `Semester_Project_Description.pdf` Section 6 & Master Prompt Section 17

---

## 1. Repository Deliverables

- [x] **GitHub Collaborator (`Adnan3974`):** Verified active collaborator (`write` role).
- [ ] **GitHub Repository Link & Branch Protection:** Private repo active (`mazhar3077/idea-generator-agenticops`); `main` branch protection blocked on Free private tier (`HTTP 403`) pending Student Pro; intentional merge-conflict PR (`EV-GH-02`) scheduled for final CI/platform phase.
- [ ] **README & Operations Guides:** `k8s/README.md` completed; root `README.md` final walkthrough scheduled for Phase 7.

## 2. Core System & Technical Gates

- [x] **One Deployable Unit Per Module (18 Custom Dockerfiles):** All M1–M13 + M6i + M10t + Migrations + Evaluation Dockerfiles created (`services/*/Dockerfile`, `jobs/*/Dockerfile`).
- [x] **M2 Data & Cache:** Postgres/SQLite 9-table ORM + Alembic migrations; Redis/memory cache keys include `idea_version`, `profile_version`, `rubric_version`, `engine_config_version`, `kb_collection_version`.
- [x] **M3–M5 Discovery & Tool Layer:** State machines (`Discover` <= 3 debate rounds, `Validate` with clarifying questions); >= 3 official sources via M5 only; prompt-injection sanitizer + `robots.txt` + allow-list + rate limits.
- [x] **M6 & M6i Knowledge Base:** 1,735 deduplicated cards from 3 sources (YC/HN/GitHub) persisted; hybrid search (`Qdrant` + `rank_bm25` -> `RRF` -> cross-encoder reranking); 22 retrieval eval queries passing quality gate (`Recall@5=1.0`, `MRR=0.9545`, `NDCG@5=0.8164`).
- [x] **M7–M9 Multi-Agent Pipeline:** Niche clustering & monthly trends (`M7`); Ideator/Gap/Skeptic/Critic (`M8`); 4 parallel scoring agents producing all 6 dimensions (`M9`) with strict `evidence_id` citation & abstention.
- [ ] **M10 & M10t Scoring Model:** 396 idea-split JSONL examples built & validated; M10 GGUF CPU service + retry + fallback tested; **>= 60 genuinely human-checked examples (`0` currently) and Colab QLoRA training/3-way eval run remain pending**.
- [x] **M11 Deterministic Verdict Engine:** Zero LLM calls; all 4 hard gates, weighted score, confidence gate, floor on first 5 dims, 14-run sensitivity, challenge penalty, what-if `v2`, ConfigMap-driven.
- [x] **M12 & M13 Guardrails & AgenticOps:** Claim verification, injection resistance, per-run budgets, JSONL trace store + offline deterministic replay (`eval/results/sample_trace_replay.json`), versioned prompt/rubric registry, full evaluation harness (`eval/results/full_eval_report.json`), verdict tuning before/after confusion matrices (`eval/results/verdict_tuning.json`, agreement `0.70`, false-GO `0.0`), post-ingestion drift report, `/metrics` + live Observability dashboard (`docs/screenshots/ops_dashboard.png`).
- [ ] **M14 Platform & Final Docs:** GitHub Actions (`47527935129` 21/21 green, `47519817274` Trivy fail), `Jenkinsfile` + platform scripts, and real `kind`+Calico Kubernetes deployment (`47527935229`: Postgres/Redis/db-migrate/6 core pods/NetworkPolicy/`rollout undo`) verified; live Jenkins UI (`no Docker/Java 17+`), `kubectl top` (`no metrics-server`), intentional merge-conflict PR, and Phase 7 docs/PDF report remain pending.

## 3. Documentation, Report & Evidence Deliverables

- [ ] **Architecture & Traceability:** `docs/architecture/ARCHITECTURE.md`, `DOCKER_INVENTORY.md`, `K8S_INVENTORY.md`, `docs/REQUIREMENTS_TRACEABILITY.md` (all statuses updated with verified evidence).
- [ ] **Design Decision Records (>= 3):** `docs/decisions/001-*.md`, `002-*.md`, `003-*.md` following Guide Section 11.1 template with real observed numbers.
- [ ] **AI Usage Log:** `docs/AI_USAGE_LOG.md` accurately recording AI usage, edits, and rationale.
- [ ] **Contribution Table:** `docs/CONTRIBUTIONS.md` with actual member names, roll numbers, hours, signatures, matching Git history (`git shortlog`).
- [ ] **Final Report PDF (`<= 10 pages` excluding screenshots):** `docs/reports/final_report.pdf` covering all 12 required sections from Prompt Section 14 / Description Section 6.2.
- [ ] **Screenshot Collection:** All 20+ genuine screenshots in `docs/screenshots/` indexed in `docs/EVIDENCE_INDEX.md` with one-line captions.
