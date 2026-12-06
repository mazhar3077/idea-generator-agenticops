# Submission Readiness Checklist - CS4032 Semester Project

**Repository:** `mazhar3077/idea-generator-agenticops`  
**Authoritative Checklist:** `Semester_Project_Description.pdf` Section 6 & `Semester_Project_Guide.pdf`

---

## 1. Repository Deliverables

- [x] **GitHub Collaborator (`Adnan3974`):** Verified active collaborator (`write` role).
- [x] **GitHub Repository Link & Branch Protection:** Public repository active (`mazhar3077/idea-generator-agenticops`); `main` branch protected (`enforce_admins: true`, `required_approving_review_count: 1`, required checks: `lint-type-test`, `ui-tests`, `k8s-manifest-validate`, `kind-calico-deploy`); Issues `#4`–`#8` created and linked to PRs #1–#4 and partner PR.
- [x] **README & Operations Guides:** Root `README.md`, `k8s/README.md`, and `.env.example` complete.

## 2. Core System & Technical Gates

- [x] **One Deployable Unit Per Module (18 Custom Dockerfiles):** All M1–M13 + M6i + M10t + Migrations + Evaluation Dockerfiles created (`services/*/Dockerfile`, `jobs/*/Dockerfile`).
- [x] **M2 Data & Cache:** Postgres/SQLite 9-table ORM + Alembic migrations; Redis/memory cache keys include `idea_version`, `profile_version`, `rubric_version`, `engine_config_version`, `kb_collection_version`.
- [x] **M3–M5 Discovery & Tool Layer:** State machines (`Discover` <= 3 debate rounds, `Validate` with clarifying questions); >= 3 official sources via M5 only; prompt-injection sanitizer + `robots.txt` + allow-list + rate limits.
- [x] **M6 & M6i Knowledge Base:** 1,735 deduplicated cards from 3 sources (YC/HN/GitHub) persisted; hybrid search (`Qdrant` + `rank_bm25` -> `RRF` -> cross-encoder reranking); 22 retrieval eval queries passing quality gate (`Recall@5=1.0`, `MRR=0.9545`, `NDCG@5=0.8164`).
- [x] **M7–M9 Multi-Agent Pipeline:** Niche clustering & monthly trends (`M7`); Ideator/Gap/Skeptic/Critic (`M8`); 4 parallel scoring agents producing all 6 dimensions (`M9`) with strict `evidence_id` citation & abstention.
- [x] **M10 & M10t Scoring Model (All 3 Models + 70 Human Reviews Verified):** `ft@v2` KB-grounded dataset (396 idea-split rows, `0` anomalies), **`human_checked_count: 70`** (`mazhar3077: 35`, `Adnan3974: 35` across `66/66` test + `4` val rows), trained & evaluated on Colab T4 (`Base MAE 1.2758`, `Fine-Tuned MAE 0.7468 / Within-1 69.70% / Evid 100%`) plus Hosted `gemini-3.5-flash-lite` Free Tier (`MAE 1.5846 / Within-1 45.45% / JSON 98.48% / Evid 100% / 969ms / $0`); M10 GGUF CPU service + retry + fallback tested.
- [x] **M11 Deterministic Verdict Engine:** Zero LLM calls; all 4 hard gates, weighted score, confidence gate, floor on first 5 dims, 14-run sensitivity, challenge penalty, what-if `v2`, ConfigMap-driven.
- [x] **M12 & M13 Guardrails & AgenticOps:** Claim verification, injection resistance, per-run budgets, JSONL trace store + offline deterministic replay (`eval/results/sample_trace_replay.json`), versioned prompt/rubric registry, full evaluation harness (`eval/results/full_eval_report.json`), verdict tuning before/after confusion matrices (`eval/results/verdict_tuning.json`, agreement `0.70`, false-GO `0.0`), post-ingestion drift report, `/metrics` + live Observability dashboard (`docs/screenshots/ops_dashboard.png`).
- [x] **M14 Platform & CI/CD Evidence:** GitHub Actions (`47579369542` 21/21 green on `0fb841b`, `47519817274` Trivy fail), real Jenkins `v2.580.3` `Jenkinsfile` Stage View green `#1` & failing `#2` PNGs (`47548067439` / `47579369541`), PR #3 merge-conflict resolution (`9ad92b5`), real `kind`+Calico+`metrics-server` Kubernetes deployment (`47548067500` / `47579369568`), and merged PR #1 (`ad48a66`) & PR #2 (`498103e`) into `main` verified; `HTTP 403` branch protection & `Adnan3974` approval absent.

## 3. Documentation, Report & Evidence Deliverables

- [x] **Architecture & Traceability:** `docs/architecture/{ARCHITECTURE,DOCKER_INVENTORY,K8S_INVENTORY,DEPLOYMENT_NOTES}.md` and `docs/REQUIREMENTS_TRACEABILITY.md` updated with exact observed evidence and blockers.
- [x] **Design Decision Records (>= 3):** `docs/decisions/001-hybrid-rag.md`, `002-deterministic-verdict.md`, and `003-qlora-scoring-model.md` following Guide Section 11.1 template with real observed numbers.
- [x] **AI Usage Log:** `docs/AI_USAGE_LOG.md` updated across all phases through final delivery.
- [x] **Contribution Table:** `docs/CONTRIBUTIONS.md` updated with approximate hours (`~48h` / `~14h`), Adnan's `35/70` human dataset reviews & verification work, PR links, and member signatures (`MAZE` / `ADNAN`).
- [x] **Final Report PDF (`<= 10 pages` excluding screenshots):** `docs/reports/final_report.pdf` built via `docs/reports/build_report.py` (Times New Roman, black text, zero em dashes, embedded UI/Observability/Jenkins Stage View PNGs).
- [x] **Screenshot Collection:** 8 genuine live Edge UI & Observability PNGs + 3 genuine Jenkins `v2.580.3` Stage View / Build PNGs captured in `docs/screenshots/` and embedded in `final_report.pdf`; GitHub/CI/K8s/Jenkins logs preserved in `eval/results/`.
- [x] **Submission ZIP Archive:** `submission/24i-3077_24i-3129_SCD_Project.zip` + `submission/MANIFEST.md` + `submission/checksums.sha256` built & integrity-verified cleanly without secrets, `.git`, `.venv`, or `node_modules`.
