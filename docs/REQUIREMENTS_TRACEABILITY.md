# Requirements Traceability Matrix — Idea Generator with GO / NO-GO

**Course:** CS4032 Software Construction and Development  
**Authoritative Specifications:** `Semester_Project_Description.pdf`, `Semester_Project_Guide.pdf`  
**Status Legend:** `NOT STARTED` | `IN PROGRESS` | `BLOCKED` | `IMPLEMENTED` | `TESTED` | `VERIFIED`

> Note: A requirement is marked `VERIFIED` only when execution evidence (passing tests, command logs, or screenshots) exists after final implementation.

---

## 1. User Capabilities (U1–U10)

| Req ID | Original Requirement | Relevant Module(s) | Planned Implementation File / Directory | Planned Test Coverage | Status | Evidence |
|---|---|---|---|---|---|---|
| U1 | Sign up, log in, and save/edit a student profile (skills, hours, weeks, team size, compute, goal, interests, niche); profile changes later recommendations | M1, M2 | `services/ui/src/App.tsx`, `services/gateway/src/main.py`, `services/profile_cache/src/{models,repositories}.py` | `tests/integration/test_phase1_e2e.py` | TESTED | Verified via `test_full_phase1_user_journey` |
| U2 | Ask for ideas in a niche or in general (Discover); returns ranked list of ideas, each with verdict and short reason | M1, M3, M6, M7, M8, M9, M11 | `services/ui/src/App.tsx`, `services/gateway/src/main.py`, `services/orchestrator/src/engine.py`, `services/ideation/`, `services/niche_analyst/` | `tests/integration/test_phase2_3_pipeline.py` | TESTED | Live Discover over M6 KB -> M7 Niche Analyst -> M8 Debate -> M9 -> M11 verified |
| U3 | Watch the agents work live (running agent, tool calls, and spend in real time) | M1, M3, M13 | `services/ui/src/App.tsx`, `services/gateway/src/main.py` (`/runs/{id}/events` SSE), `services/orchestrator/src/engine.py` | `services/gateway/src/main.py` SSE stream | IMPLEMENTED | SSE endpoint + UI EventSource implemented; live browser E2E pending |
| U4 | Approve or decline an expensive deep search; system states cost and waits before going over budget | M1, M3, M12, M13 | `services/ui/src/App.tsx`, `services/gateway/src/main.py` (`/runs/{id}/approve`), `services/orchestrator/src/engine.py` | `tests/integration/test_phase1_e2e.py` | TESTED | Approval pause/resume verified in `test_full_phase1_user_journey` |
| U5 | Submit own idea (Validate) and answer only clarifying questions that materially change the result, then receive verdict card | M1, M3, M6, M9, M10, M11 | `services/ui/src/App.tsx`, `services/gateway/src/main.py` (`/runs/{id}/answer`), `services/orchestrator/src/engine.py` | `tests/integration/test_phase1_e2e.py` | TESTED | Clarification pause/resume verified in `test_full_phase1_user_journey` |
| U6 | Read a verdict card showing verdict, score, confidence, stability, 4 gates, 6 scores with evidence links, weights, weakest dimension, what-would-make-GO, versions | M1, M11 | `services/ui/src/components/VerdictCard.tsx`, `services/verdict_engine/src/engine.py` | `services/ui/src/components/__tests__/VerdictCard.test.tsx`, `tests/integration/test_phase1_e2e.py` | TESTED | VerdictCard Vitest + backend E2E pass |
| U7 | Ask "what would make this GO?"; concrete changes proposed and applying one re-runs affected stages giving version 2 | M1, M2, M3, M9, M11 | `services/ui/src/components/VerdictCard.tsx`, `services/gateway/src/main.py` (`/ideas/{id}/whatif`), `services/verdict_engine/src/whatif.py` | `tests/unit/test_verdict_engine.py`, `tests/integration/test_phase1_e2e.py` | TESTED | Version 2 creation verified in `test_full_phase1_user_journey` |
| U8 | Press "Challenge" on a claim; critic re-checks against evidence and defends or removes it (adjusting score/confidence) | M1, M8, M11, M12 | `services/ui/src/components/VerdictCard.tsx`, `services/gateway/src/main.py` (`/ideas/{id}/challenge`), `services/critic/src/guardrails.py`, `services/verdict_engine/src/challenge.py` | `tests/unit/test_verdict_engine.py`, `tests/integration/test_phase2_3_pipeline.py` | TESTED | Dedicated M12 Critic claim check + M11 challenge adjustment tested against live KB |
| U9 | Compare ideas and see history; list past ideas and versions and compare two ideas on all six dimensions | M1, M2 | `services/ui/src/App.tsx`, `services/gateway/src/main.py` (`/ideas`, `/ideas/{id}/versions`, `/compare`) | `tests/integration/test_phase1_e2e.py` | TESTED | List/versions/compare verified in `test_full_phase1_user_journey` |
| U10 | See why a verdict is `INSUFFICIENT EVIDENCE`; card states what was missing and does not guess | M1, M9, M11 | `services/ui/src/components/VerdictCard.tsx`, `services/verdict_engine/src/gates.py` | `tests/unit/test_verdict_engine.py`, `services/ui/src/components/__tests__/VerdictCard.test.tsx`, `tests/integration/test_phase1_e2e.py` | TESTED | Verified in unit, UI component, and E2E tests |

---

## 2. System Modules (M1–M14, M6i, M10t)

| Req ID | Original Requirement | Relevant Module(s) | Planned Implementation File / Directory | Planned Test Coverage | Status | Evidence |
|---|---|---|---|---|---|---|
| M1 | Web UI and API Gateway: sole entry point, configurable runtime API URL, auth, rate limits, input validation, SSE progress, all 16 public endpoints, `/health`, `/ready` | M1 | `services/ui/` (`services/ui/Dockerfile`), `services/gateway/` (`services/gateway/Dockerfile`) | `services/ui` Vitest tests, `tests/contract/test_schemas_and_api.py`, `tests/integration/test_phase1_e2e.py` | TESTED | Phase 1 Gateway + UI tests pass; remaining UI views & Playwright E2E in Phase 2/7 |
| M2 | Profile, Session and Cache: Postgres/SQLite (9 app tables), Redis/memory cache keys with versioned keys, layered repositories, Alembic migrations | M2 | `services/profile_cache/` (`services/profile_cache/Dockerfile`), `jobs/migrations/` (`jobs/migrations/Dockerfile`) | `tests/unit/test_cache_keys.py`, `alembic upgrade head`, `tests/integration/test_phase1_e2e.py` | TESTED | Alembic migration + cache key tests + E2E persistence pass |
| M3 | Orchestrator: Discover & Validate state machines, parallel 4-agent dispatch, clarification/approval checkpoints, step tracing | M3 | `services/orchestrator/` (`services/orchestrator/Dockerfile`) | `tests/integration/test_phase1_e2e.py`, `tests/integration/test_phase2_3_pipeline.py` | TESTED | Wired end-to-end to M4–M13 (HTTP microservice URLs + local in-process mode) |
| M4 | Scout Agents: collect from >= 3 permitted official APIs (HN Firebase/Algolia, GitHub REST, YC OSS, Reddit), per-source rate limits, backoff retries, caching, CronJob + on-demand, source attribution, deduplication, internet only via M5 | M4 | `services/scouts/` (`services/scouts/Dockerfile`), `k8s/cronjobs/scout-hn.yaml` | `tests/unit/test_scouts.py`, `tests/behaviour/test_empty_source.py`, `tests/contract/test_service_contracts.py` | TESTED | Live collection verified across HN, GitHub, YC via M5; unit & empty-source tests pass |
| M5 | Tool Layer: single controlled internet exit, domain allow-list, connectors, rate limits, `robots.txt` check, request cache, retry/timeout, HTML/prompt-injection sanitizer, error logging, NetworkPolicy egress only from M5 (`POST /fetch`) | M5 | `services/tool_layer/` (`services/tool_layer/Dockerfile`), `k8s/network-policies/` | `tests/unit/test_tool_layer_sanitizer.py`, `tests/behaviour/test_poisoned_page.py`, `tests/behaviour/test_tool_timeout.py` | TESTED | Allow-list, SSRF guard, `robots.txt`, cache, timeout, and HTML injection sanitizer pass |
| M6 | Knowledge Base (RAG): searchable idea cards & evidence chunks, hybrid search (Qdrant vector + BM25 -> RRF -> cross-encoder reranking), date/source/niche filters, card/chunk citations, freshness & coverage tracking, >= 20 hand-written retrieval eval queries (`POST /search`) | M6 | `services/knowledge_base/` (`services/knowledge_base/Dockerfile`), `k8s/statefulsets/qdrant.yaml`, `eval/retrieval/` | `tests/unit/test_retrieval_and_ingestion.py`, `eval/retrieval/test_retrieval_quality.py` | TESTED | 1,735 cards / 4,769 chunks indexed; 22-query eval passes (Recall@5=1.0, MRR=0.9545, NDCG@5=0.8164) |
| M6i | Ingestion Jobs: fetch, validate, normalize, dedupe, convert to cards, chunk, embed, store metadata, index vectors, stats, snapshots, >= 1,500 cards from >= 3 sources, K8s Job & CronJob | M6i | `jobs/ingestion/` (`jobs/ingestion/Dockerfile`), `k8s/jobs/kb-initial-ingest.yaml`, `k8s/cronjobs/kb-scheduled-ingest.yaml` | `tests/unit/test_retrieval_and_ingestion.py`, `eval/results/ingestion_stats.json` | TESTED | Live ingestion collected 1,735 unique cards (747 YC, 743 HN, 245 GitHub); idempotent upsert verified |
| M7 | Niche and Trend Analyst: cluster cards into named niches, monthly time series, trend direction (rising/flat/saturated), market gaps & opportunities feeding M8 and M9 | M7 | `services/niche_analyst/` (`services/niche_analyst/Dockerfile`) | `tests/unit/test_niche_debate_validators_ops.py`, `tests/contract/test_service_contracts.py` | TESTED | TF-IDF + KMeans clustering, monthly slopes, and gap extraction tested |
| M8 | Idea Generator Agents: Ideator, Gap Analyst, Skeptic, Critic debate loop (<= 3 rounds), evidence-backed objections drop weak ideas, survivors cite gap evidence | M8 | `services/ideation/` (`services/ideation/Dockerfile` — dedicated deployable unit) | `tests/unit/test_niche_debate_validators_ops.py`, `tests/integration/test_phase2_3_pipeline.py` | TESTED | Bounded debate <=3 rounds drops weak clones and returns evidence-backed survivors |
| M9 | Validation Agents: 4 parallel scoring agents covering all 6 dimensions (0–5 score, 0–1 confidence, evidence IDs, computed features, explanation, rubric/model version), abstain on insufficient evidence, structured JSON schema validation | M9 | `services/validators/` (`services/validators/Dockerfile` — dedicated deployable unit) | `tests/unit/test_niche_debate_validators_ops.py`, `tests/behaviour/test_invalid_scorer_json.py` | TESTED | 4 parallel `asyncio.gather` agents, abstention, retry, and logged fallback pass |
| M10 | Scoring Model: open 1B–3B model (`Qwen2.5-1.5B-Instruct`) fine-tuned with LoRA/QLoRA in separate CPU GGUF container (`POST /score`, `/health`, `/ready`), structured JSON, evidence-aware, schema validation, 1 retry then fallback to hosted model with logging | M10 | `services/scoring_model/` (`services/scoring_model/Dockerfile`), `k8s/deployments/scoring-model.yaml` | `tests/unit/test_finetune_and_scoring_model.py` | TESTED | CPU GGUF + retry + hosted/deterministic fallback verified; GGUF weights pending Colab run |
| M10t | Fine-Tuning Pipeline: >= 300 examples across 6 dimensions & all score levels, >= 60 genuinely human-checked, JSONL chat format, split by idea (not row), never train on eval set, Colab/Kaggle QLoRA training + comparison table (base vs fine-tuned vs hosted) + failure case | M10t | `jobs/finetune/` (`jobs/finetune/Dockerfile` + `colab_finetune.ipynb`), `data/finetune/`, `models/README.md` | `tests/unit/test_finetune_and_scoring_model.py`, `jobs/finetune/validate_dataset.py`, `jobs/finetune/eval_models.py` | IN PROGRESS | 396 idea-split examples built & validated; `0` human-checked so far (`human_review_sheet.csv` ready); Colab QLoRA pending GPU run |
| M11 | Deterministic Verdict Engine: plain code (no LLM, `POST /verdict`, `POST /whatif`, `POST /challenge`), 4 hard gates, 6-dim weighted score (`sum(w*s)/5`), configurable thresholds/weights/floors in K8s ConfigMap, confidence formula, sensitivity (`BORDERLINE`), challenge adjustments, what-if & versioning | M11 | `services/verdict_engine/` (`services/verdict_engine/Dockerfile`), `config/verdict_config.yaml`, `k8s/configmaps/` | `tests/unit/test_verdict_engine.py`, `tests/contract/test_schemas_and_api.py`, `tests/integration/test_phase1_e2e.py` | TESTED | All 9 M11 unit tests + HTTP contract + worked example 5.4 pass |
| M12 | Critic and Guardrails: claim verification against evidence IDs (`POST /check`), prompt injection defense (untrusted fetched text is data), input validation rail, budget approval gate, unsupported claim rejection, guardrail logging | M12 | `services/critic/` (`services/critic/Dockerfile`) | `tests/unit/test_niche_debate_validators_ops.py`, `tests/behaviour/test_poisoned_page.py`, `tests/integration/test_phase2_3_pipeline.py` | TESTED | Claim verification, prompt-injection defense, and unsupported claim rejection pass |
| M13 | AgenticOps: JSONL + DB tracing under `run_id` (`POST /trace`, `GET /runs/{id}/trace`), deterministic trace replay, budget caps, versioned prompt & rubric registry, evaluation harness (K8s Job & Jenkins), drift reports, Prometheus/JSON `/metrics` + dashboard | M13 | `services/agenticops/` (`services/agenticops/Dockerfile`), `jobs/evaluation/` (`jobs/evaluation/Dockerfile`), `rubrics/`, `prompts/`, `scripts/agenticops/` | `tests/unit/test_niche_debate_validators_ops.py`, `tests/integration/test_phase2_3_pipeline.py` | TESTED | JSONL trace, deterministic replay CLI, budgets, registry, drift report, and `/metrics` pass |
| M14 | Platform: GitHub repo with protected `main`, PRs + required checks, intentional merge conflict PR, GitHub Actions, Jenkinsfile, multi-stage non-root Docker images (18 custom module Dockerfiles >= 6 required, SHA-tagged), full Kubernetes deployment (`idea-validator`) with Calico NetworkPolicy, probes, `kubectl top` limits, rollout & rollback | M14 | `.github/workflows/`, `Jenkinsfile`, `docker/`, `k8s/`, `scripts/platform/` | CI workflow checks, `scripts/platform/smoke_test.sh`, `scripts/platform/test_network_policy.sh`, rollout/rollback verification | IN PROGRESS | PR #2 `pr-checks` (21/21 jobs, 18 Trivy-clean images) & `k8s-verify` (`kind`+Calico deploy, NetworkPolicy, `rollout undo`) passed; live Jenkins UI & `kubectl top` metrics-server & partner PR reviews pending |

---

## 3. Discover Workflow (Steps 1–8, Figure 2)

| Req ID | Original Requirement | Relevant Module(s) | Planned Implementation File / Directory | Planned Test Coverage | Status | Evidence |
|---|---|---|---|---|---|---|
| DISC-1 | Step 1 Request: Student sends profile and optional niche wish | M1, M2, M3 | `services/gateway/src/routes/workflows.py`, `services/orchestrator/src/discover.py` | `tests/integration/test_discover_flow.py` | NOT STARTED | — |
| DISC-2 | Step 2 Niches: Pick fitting niches and trends from KB | M7, M6 | `services/niche_analyst/src/analyzer.py`, `services/knowledge_base/src/search.py` | `tests/integration/test_analyst_kb.py` | NOT STARTED | — |
| DISC-3 | Step 3 Ideator: Propose structured idea cards citing gap evidence | M8 | `services/ideation/src/ideator.py` | `tests/unit/test_debate_loop.py` | NOT STARTED | — |
| DISC-4 | Step 4 Gap Analyst: Add user complaints, missing features, supporting evidence | M8, M6 | `services/ideation/src/gap_analyst.py` | `tests/unit/test_debate_loop.py` | NOT STARTED | — |
| DISC-5 | Step 5 Skeptic: Argue against each idea using retrieved evidence | M8 | `services/ideation/src/skeptic.py` | `tests/unit/test_debate_loop.py` | NOT STARTED | — |
| DISC-6 | Step 6 Critic: Keep only evidence-backed objections; drop defeated ideas; max 3 debate rounds | M12, M8 | `services/critic/src/checker.py`, `services/ideation/src/debate.py` | `tests/unit/test_debate_loop.py` | NOT STARTED | — |
| DISC-7 | Step 7 Validate: Surviving ideas pass through Validate workflow (4 scorers + M11 verdict) | M9, M10, M11 | `services/orchestrator/src/discover.py` -> `validate.py` | `tests/integration/test_discover_flow.py` | NOT STARTED | — |
| DISC-8 | Step 8 Result: Return ranked ideas with full verdict cards, traces, and cost | M1, M13 | `services/ui/src/pages/Discover.tsx`, `services/agenticops/` | `tests/e2e/test_discover_e2e.py` | NOT STARTED | — |

---

## 4. Validate Workflow (Steps 1–8, Figure 3)

| Req ID | Original Requirement | Relevant Module(s) | Planned Implementation File / Directory | Planned Test Coverage | Status | Evidence |
|---|---|---|---|---|---|---|
| VAL-1 | Step 1 Intake: Collect idea + profile; ask only clarifying questions that can materially change result | M1, M3 | `services/orchestrator/src/validate.py`, `services/orchestrator/src/clarify.py` | `tests/unit/test_clarify.py`, `tests/integration/test_validate_flow.py` | NOT STARTED | — |
| VAL-2 | Step 2 Evidence: Retrieve KB cards; trigger on-demand M4/M5 scouting if evidence insufficient (with budget gate) | M6, M4, M5, M3 | `services/orchestrator/src/validate.py`, `services/knowledge_base/`, `services/scouts/` | `tests/integration/test_validate_flow.py` | NOT STARTED | — |
| VAL-3 | Step 3 Scorers: Run 4 scorers in parallel, each with versioned rubric and M10 model | M9, M10 | `services/orchestrator/src/validate.py`, `services/validators/`, `services/scoring_model/` | `tests/integration/test_parallel_scorers.py` | NOT STARTED | — |
| VAL-4 | Step 4 Features: Compute deterministic quantitative features from KB and Niche Analyst | M6, M7, M9 | `services/validators/src/features.py`, `services/knowledge_base/`, `services/niche_analyst/` | `tests/unit/test_computed_features.py` | NOT STARTED | — |
| VAL-5 | Step 5 Verdict: Deterministic M11 gates, weights, thresholds, confidence | M11 | `services/verdict_engine/src/engine.py` | `tests/unit/test_verdict_engine.py` | NOT STARTED | — |
| VAL-6 | Step 6 Challenge: Skeptic/Critic claim verification and evidence-backed challenge adjustment | M8, M12, M11 | `services/critic/src/checker.py`, `services/verdict_engine/src/challenge.py` | `tests/unit/test_challenge.py` | NOT STARTED | — |
| VAL-7 | Step 7 Stability: Sensitivity (+/-20% weights, +/-1 least confident score) and what-would-make-GO | M11 | `services/verdict_engine/src/sensitivity.py`, `services/verdict_engine/src/whatif.py` | `tests/unit/test_sensitivity_whatif.py` | NOT STARTED | — |
| VAL-8 | Step 8 Card: Save versioned idea/verdict, emit verdict card, record trace & cost | M1, M2, M13 | `services/gateway/src/repositories/`, `services/agenticops/` | `tests/e2e/test_validate_e2e.py` | NOT STARTED | — |

---

## 5. Six-Dimensional Scoring

| Req ID | Original Requirement | Relevant Module(s) | Planned Implementation File / Directory | Planned Test Coverage | Status | Evidence |
|---|---|---|---|---|---|---|
| DIM-1 | Demand and Pain (0–5, confidence 0–1, evidence_ids, features, reason, rubric/model version) — **Agent 1 (`demand_pain_scorer`)** | M9, M10 | `rubrics/demand_pain.yaml`, `services/validators/src/agents/demand_pain_scorer.py` | `tests/unit/test_validators_schema.py` | NOT STARTED | — |
| DIM-2 | Competition (0–5, higher = fewer/weaker competitors) — **Agent 2 (`market_competition_scorer`)** | M9, M10 | `rubrics/competition.yaml`, `services/validators/src/agents/market_competition_scorer.py` | `tests/unit/test_validators_schema.py` | NOT STARTED | — |
| DIM-3 | Differentiation (0–5, clear unaddressed gap) — **Agent 2 (`market_competition_scorer`)** | M9, M10 | `rubrics/differentiation.yaml`, `services/validators/src/agents/market_competition_scorer.py` | `tests/unit/test_validators_schema.py` | NOT STARTED | — |
| DIM-4 | Feasibility for this student (0–5, fits hours, skills, compute) — **Agent 3 (`feasibility_learning_scorer`)** | M9, M10 | `rubrics/feasibility.yaml`, `services/validators/src/agents/feasibility_learning_scorer.py` | `tests/unit/test_validators_schema.py` | NOT STARTED | — |
| DIM-5 | Risk (0–5, higher = lower legal/privacy/safety/platform risk) — **Agent 4 (`risk_scorer`)** | M9, M10 | `rubrics/risk.yaml`, `services/validators/src/agents/risk_scorer.py` | `tests/unit/test_validators_schema.py` | NOT STARTED | — |
| DIM-6 | Learning and Portfolio Value (0–5, skills & CV value for student) — **Agent 3 (`feasibility_learning_scorer`)** | M9, M10 | `rubrics/learning.yaml`, `services/validators/src/agents/feasibility_learning_scorer.py` | `tests/unit/test_validators_schema.py`, `tests/integration/test_parallel_scorers.py` | NOT STARTED | — |
| DIM-7 | Abstention rule: Scorer abstains if unable to cite valid evidence IDs | M9, M12 | `services/validators/src/agents/base.py`, `services/critic/src/checker.py` | `tests/unit/test_abstention.py` | NOT STARTED | — |

---

## 6. Hard Gates and Verdict Engine (M11)

| Req ID | Original Requirement | Relevant Module(s) | Planned Implementation File / Directory | Planned Test Coverage | Status | Evidence |
|---|---|---|---|---|---|---|
| VER-1 | Evidence gate: >= 3 independent sources on >= 2 platforms, else `INSUFFICIENT EVIDENCE` | M11 | `services/verdict_engine/src/gates.py` | `tests/unit/test_verdict_engine.py` | TESTED | Verified in `test_evidence_hard_gate_insufficient` |
| VER-2 | Feasibility gate: Estimated build effort <= `available_hours` (`hours_per_week * weeks_available * (1 + alpha * (team_size - 1))`, configurable `alpha=0.75` default, `1.0` when `team_size=1`), else `NO-GO` stating exact `hours_gap` | M11 | `services/verdict_engine/src/gates.py`, `config/verdict_config.yaml` | `tests/unit/test_verdict_engine.py` | TESTED | Verified in `test_feasibility_hard_gate_individual_and_team` |
| VER-3 | Risk gate: No legal or safety blocker, else `NO-GO` naming blocker | M11 | `services/verdict_engine/src/gates.py` | `tests/unit/test_verdict_engine.py` | TESTED | Verified in `test_risk_and_duplicate_hard_gates` |
| VER-4 | Duplicate gate: No existing product with same core features for same user unless Differentiation >= 3, else `NO-GO` naming product | M11 | `services/verdict_engine/src/gates.py` | `tests/unit/test_verdict_engine.py` | TESTED | Verified in `test_risk_and_duplicate_hard_gates` |
| VER-5 | Weighted score `sum(w_i * s_i) / 5` (0–100) using goal presets (Startup 25/20/20/15/15/5, Portfolio 15/15/15/25/10/20, Course 10/10/15/35/10/20) summing to 100 | M11 | `services/verdict_engine/src/scoring.py`, `config/verdict_config.yaml` | `tests/unit/test_verdict_engine.py` | TESTED | Verified in `test_worked_example_from_description_section_5_4` & `test_weight_normalization` |
| VER-6 | Configurable thresholds (`T_go=70`, `T_no=50`, `floor=1.5` on first 5 dimensions only; `score < T_no` -> `NO-GO`; `T_no <= score < T_go` or floor breach -> `PIVOT` naming weakest dimension) in ConfigMap; tunable via eval set | M11 | `services/verdict_engine/src/engine.py`, `k8s/configmaps/verdict-config.yaml` | `tests/unit/test_verdict_engine.py` | TESTED | Verified in `test_thresholds_and_first_five_floor_scope` |
| VER-7 | Confidence check: `0.7 * mean_dim_conf + 0.3 * min(1, sources / 5)`; `< 0.5` -> `INSUFFICIENT EVIDENCE` | M11 | `services/verdict_engine/src/engine.py` | `tests/unit/test_verdict_engine.py` | TESTED | Verified in `test_confidence_gate_abstains_below_half` |
| VER-8 | Sensitivity analysis (`14` runs): +/- 20% per weight (`12` runs, redistributed proportionally) and +/- 1 on least confident score (`2` runs) -> `BORDERLINE` if verdict flips | M11 | `services/verdict_engine/src/sensitivity.py` | `tests/unit/test_verdict_engine.py` | TESTED | Verified in `test_worked_example_from_description_section_5_4` |
| VER-9 | Challenge rule: Accepted evidence-backed objection lowers matching dimension by 0.5 (max 1.0) and confidence by 0.1; unsupported discarded | M11, M12 | `services/verdict_engine/src/challenge.py` | `tests/unit/test_verdict_engine.py` | TESTED | Verified in `test_challenge_penalties_and_unsupported_discard` |
| VER-10 | What-would-make-GO + version 2 re-run + strict determinism (no LLM in M11) | M11, M2 | `services/verdict_engine/src/whatif.py` | `tests/unit/test_verdict_engine.py`, `tests/integration/test_phase1_e2e.py` | TESTED | Verified in unit + E2E tests |

---

## 7. Knowledge Base and Ingestion (M4, M5, M6, M6i, M7)

| Req ID | Original Requirement | Relevant Module(s) | Planned Implementation File / Directory | Planned Test Coverage | Status | Evidence |
|---|---|---|---|---|---|---|
| KB-1 | >= 3 permitted official sources (Hacker News Firebase API, GitHub REST API, Reddit / YC OSS / Product Hunt) via M5 only | M4, M5 | `services/tool_layer/src/connectors/`, `services/scouts/src/` | `tests/unit/test_scouts.py`, `tests/integration/test_scouts_via_m5.py` | NOT STARTED | — |
| KB-2 | M5 allow-list, per-domain rate limit, `robots.txt` check, cache, backoff retries, injection sanitizer | M5 | `services/tool_layer/src/` | `tests/unit/test_tool_layer_sanitizer.py` | NOT STARTED | — |
| KB-3 | >= 1,500 deduplicated idea cards across >= 3 sources with local snapshot persistence & stats (added/updated/skipped/dropped) | M6i | `jobs/ingestion/src/pipeline.py`, `data/snapshots/` | `tests/unit/test_ingestion_dedupe.py`, `tests/integration/test_ingestion_repeatability.py` | NOT STARTED | — |
| KB-4 | Hybrid retrieval (dense vector + BM25 keyword + RRF + reranker) with date/source/niche filters and preserved `evidence_id` (`card_id#chunk`) | M6 | `services/knowledge_base/src/` | `tests/unit/test_retrieval.py`, `tests/integration/test_kb_vector_store.py` | NOT STARTED | — |
| KB-5 | Retrieval quality evaluation on >= 20 hand-written queries (Recall@5, MRR, NDCG) | M6 | `eval/retrieval/queries.jsonl`, `eval/retrieval/evaluate.py` | `eval/retrieval/test_retrieval_quality.py` | NOT STARTED | — |
| KB-6 | Niche clustering, monthly time series, trend direction (rising/flat/saturated), market gaps | M7 | `services/niche_analyst/src/` | `tests/unit/test_niche_trends.py` | NOT STARTED | — |

---

## 8. Fine-Tuning (M10, M10t)

| Req ID | Original Requirement | Relevant Module(s) | Planned Implementation File / Directory | Planned Test Coverage | Status | Evidence |
|---|---|---|---|---|---|---|
| FT-1 | >= 300 JSONL chat-format examples from collected KB covering all 6 dimensions and 0–5 levels; split by idea (not row); disjoint from eval set | M10t | `jobs/finetune/build_dataset.py`, `data/finetune/{train,val,test}.jsonl` | `tests/unit/test_finetune_and_scoring_model.py`, `jobs/finetune/validate_dataset.py` | TESTED | Built & validated **396** examples (`train=276`, `val=54`, `test=66` across 66 ideas; 0 leakage; dims 6/6; levels 0–5) |
| FT-2 | >= 60 examples genuinely checked and corrected by humans (marked `human_checked: true`) | M10t | `jobs/finetune/review_cli.py`, `data/finetune/human_review_sheet.csv`, `data/finetune/reviewed.jsonl` | `jobs/finetune/validate_dataset.py` | BLOCKED (awaiting human review) | 72-row CSV review sheet + CLI ready; **`human_checked_count: 0`** until reviewed by Mazhar & Adnan |
| FT-3 | LoRA/QLoRA training on 1B–3B open model (`Qwen2.5-1.5B-Instruct`) with recorded hyperparameters, merged/quantized weights via release/registry | M10t, M10 | `jobs/finetune/train_lora.py`, `jobs/finetune/config.yaml`, `jobs/finetune/colab_finetune.ipynb` | Training run logs & checkpoints | BLOCKED (no local GPU) | Colab T4 notebook & config ready; requires free Colab/Kaggle GPU execution |
| FT-4 | Model serving container (`POST /score`, `/health`, `/ready`), schema validation, 1 retry, fallback to hosted model + logging | M10 | `services/scoring_model/`, `k8s/deployments/scoring-model.yaml` | `tests/unit/test_finetune_and_scoring_model.py` | TESTED | Retry, schema validation, hosted/deterministic fallback, and M9->M10->M11 hard-gate invariance tested |
| FT-5 | Comparison table (Base vs Fine-Tuned vs Hosted): MAE, % within 1 pt, valid JSON rate, real evidence ID %, latency, cost/score + 1 failure case analysis | M10t | `jobs/finetune/eval_models.py`, `eval/results/finetune_comparison.json` | Real evaluation run output | BLOCKED (awaiting GPU/API run) | Evaluator harness tested; `finetune_comparison.json` records honest `BLOCKED_NO_LOCAL_GPU` / `BLOCKED_NO_API_KEY` |

---

## 9. AgenticOps (M13, M12)

| Req ID | Original Requirement | Relevant Module(s) | Planned Implementation File / Directory | Planned Test Coverage | Status | Evidence |
|---|---|---|---|---|---|---|
| OPS-1 | JSONL + DB trace records for every step under `run_id` with all required fields; trace retrieval API & deterministic trace replay CLI | M13 | `services/agenticops/src/`, `scripts/agenticops/replay_trace.py` | `tests/unit/test_niche_debate_validators_ops.py`, `tests/integration/test_phase2_3_pipeline.py` | VERIFIED | JSONL trace & live replay (`run_ea7469a137`, 5 steps, match=true, cost=$0.00) in `eval/results/sample_trace_replay.json` |
| OPS-2 | Configurable per-run budgets (tokens, pages, steps, cost USD) enforced in M3 & M5 with stop/approval | M3, M5, M13 | `services/agenticops/src/budgets.py`, `config/budgets.yaml` | `tests/unit/test_niche_debate_validators_ops.py`, `jobs/evaluation/src/run_eval.py` | VERIFIED | Budget allowance, approval pause, and cap stop tested in unit, E2E, and eval harness |
| OPS-3 | Versioned prompt & rubric registry; verdicts store versions; changes trigger re-evaluation | M13, M9, M11 | `rubrics/`, `prompts/`, `services/agenticops/src/registry.py` | `tests/unit/test_phase5_eval_and_tuning.py` | VERIFIED | Registry bundle `r1-63f0eb` verified; cache key invalidation & re-eval trigger tested |
| OPS-4 | Evaluation harness (verdict agreement, confusion matrix, tool use, citations, budgets, injection resistance) as K8s Job & Jenkins stage | M13 | `jobs/evaluation/src/run_eval.py`, `k8s/jobs/eval-harness.yaml` | `tests/unit/test_phase5_eval_and_tuning.py`, `eval/results/full_eval_report.json` | VERIFIED | Evaluated 20 labelled cases (agreement=0.70, false-GO=0.0, all 4 behaviour checks pass) |
| OPS-5 | Drift reports after ingestion (freshness, niche coverage, verdict distribution shift) | M13, M6i | `services/agenticops/src/drift.py`, `scripts/agenticops/drift_report.py` | `tests/unit/test_niche_debate_validators_ops.py`, `eval/results/drift_report.json` | VERIFIED | Drift report executed on 1,735 KB cards + live `/drift` rendered in `ops_dashboard.png` |
| OPS-6 | `/metrics` endpoint + Observability Dashboard (cost/verdict, latency/agent, cache hit rate, fallback rate, approvals, blocked injections) | M13, M1 | `services/agenticops/src/metrics.py`, `services/ui/src/App.tsx` | `tests/integration/test_phase2_3_pipeline.py`, `docs/screenshots/ops_dashboard.png` | VERIFIED | Live `/metrics` (JSON & Prometheus) and Observability UI captured in `ops_dashboard.png` |

---

## 10. GitHub Actions and Jenkins (M14)

| Req ID | Original Requirement | Relevant Module(s) | Planned Implementation File / Directory | Planned Test Coverage | Status | Evidence |
|---|---|---|---|---|---|---|
| CI-1 | GitHub repository (`idea-generator-agenticops`), protected `main`, PR workflow, peer review, conventional commits, 1 intentional merge conflict resolved via PR | M14 | `.github/`, git history | GitHub branch protection & PR history | BLOCKED / IN PROGRESS | Private repo active; `Adnan3974` accepted invite (`write` permission verified via `gh api`); feature-branch + PR workflow active; branch protection returns `HTTP 403` on GitHub Free private repo (pending Student Developer Pack Pro) |
| CI-2 | GitHub Actions on PR: ruff lint, mypy types, unit & verdict tests, UI component tests, retrieval quality gate, Docker builds, Trivy scan, k8s manifest validation | M14 | `.github/workflows/pr-checks.yml`, `.github/workflows/k8s-verify.yml` | PR check runs (green + failing evidence) | VERIFIED | PR #2 failing Trivy CVE run `47519817274` (before CVE patch) and green run `47527935129` (21/21 jobs, all 18 Docker builds + Trivy CRITICAL=0 + kubeconform + pytest + mypy + ruff + UI) |
| CI-3 | Jenkins pipeline: checkout, commit-SHA build & tag, push, deploy to test cluster, smoke test, nightly eval vs baseline, stop on fail, rollback support, SCM polling | M14 | `Jenkinsfile`, `scripts/platform/{push_images,smoke_test,check_eval}.sh` | Jenkins green & failing runs | IMPLEMENTED (LOCAL UI BLOCKED) | `Jenkinsfile` & scripts validated by `tests/unit/test_phase6_platform_manifests.py`, `smoke_test.sh` ran live on `kind`; local Jenkins server blocked (no Docker Desktop / Java 17+ on Windows) |

---

## 11. Kubernetes and NetworkPolicy (M14)

| Req ID | Original Requirement | Relevant Module(s) | Planned Implementation File / Directory | Planned Test Coverage | Status | Evidence |
|---|---|---|---|---|---|---|
| K8S-1 | Multi-stage non-root pinned Dockerfiles for each module (18 custom Dockerfiles >= 6 required; 1 deployable unit per module), `.dockerignore`, SHA tags | M14 | `services/*/Dockerfile`, `jobs/*/Dockerfile`, `.dockerignore`, `docs/architecture/DOCKER_INVENTORY.md` | `docker build` & Trivy scan | VERIFIED | All 18 multi-stage non-root pinned Dockerfiles built & passed Trivy CRITICAL scan in run `47527935129` |
| K8S-2 | Namespace `idea-validator`: Deployments, Services, StatefulSets/PVCs (Postgres, Redis, Qdrant, models, traces, snapshots), ConfigMaps, Secrets, Ingress, HPA, CronJobs, Jobs | M14 | `k8s/`, `docs/architecture/K8S_INVENTORY.md`, `k8s/README.md` | `kubeconform`, live cluster `kubectl get all -n idea-validator` | VERIFIED | `kubeconform -strict` passed; core stack (`postgres-0`, `redis-0`, `db-migrate`, `gateway`, `verdict-engine`, `profile-cache`, `tool-layer`, `scouts`, `ui`, `gateway-hpa`, `idea-ingress`) verified live in `eval/results/k8s_verification/cluster_state.log` |
| K8S-3 | Every service exposes `/health` and `/ready`; requests/limits set from `kubectl top` measurements | M1-M14 | `services/*/src/main.py`, `k8s/deployments/*.yaml` | Probe checks & `kubectl top pods -n idea-validator` | TESTED (PARTIAL) | `/health` & `/ready` probes verified live in `smoke_test.log`; `kubectl top` unavailable in bare `kind` without `metrics-server` (limits set on all manifests) |
| K8S-4 | Default-deny egress NetworkPolicy; DNS + internal service traffic + internet egress ONLY for M5; verified via live pod test | M5, M14 | `k8s/network-policies/`, `scripts/platform/test_network_policy.sh` | Non-M5 external curl fails; M5 external curl succeeds | VERIFIED | `network_policy.log` (Calico CNI): `verdict-engine` internal `gateway/health` 200, external HTTPS blocked (`URLError timed out`), `tool-layer` external HTTPS 200 |
| K8S-5 | Rolling update (`maxUnavailable: 0`), `kubectl rollout status`, bad release + `kubectl rollout undo` recovery | M14 | `k8s/deployments/`, `scripts/platform/demo_rollout_rollback.sh` | Rollout/rollback logs | VERIFIED | `rollout_rollback.log`: `bad-release-tag` `ImagePullBackOff` kept `1/1 Running` replica; `kubectl rollout undo` restored `idea-verdict-engine:609e2c4` |

---

## 12. Evaluation and Reporting

| Req ID | Original Requirement | Relevant Module(s) | Planned Implementation File / Directory | Planned Test Coverage | Status | Evidence |
|---|---|---|---|---|---|---|
| EVAL-1 | Labelled evaluation dataset (clear GO, NO-GO, borderline, thin-evidence) with independent member labels; never used for fine-tuning | M11, M13 | `eval/verdicts/labelled_ideas.jsonl` | `tests/unit/test_phase5_eval_and_tuning.py`, `jobs/evaluation/src/run_eval.py` | TESTED (PARTIAL) | 20 disjoint cases covering GO/PIVOT/NO-GO/INSUFFICIENT_EVIDENCE (`labeler: benchmark_author`; partner double-check pending) |
| EVAL-2 | Verdict tuning: before/after confusion matrix, agreement, false-GO rate tracked separately; tuned values saved in ConfigMap | M11, M13 | `eval/results/verdict_tuning.json`, `k8s/configmaps/verdict-config.yaml` | `jobs/evaluation/src/tune_verdict.py` | VERIFIED | Evaluated 90 threshold candidates with 5-fold CV; baseline (70/50/1.5) retained (agreement=0.70, false-GO=0.0) |
| EVAL-3 | Comprehensive test suite: unit, integration, contract, behaviour (invalid JSON, tool timeout, empty source, poisoned page), E2E | All | `tests/{unit,integration,contract,behaviour}/` | `pytest`, `vitest` | VERIFIED | 40 pytest checks + 2 UI Vitest component tests + Playwright live UI walkthrough pass |

---

## 13. Submission Requirements & Evidence Plan

| Req ID | Original Requirement | Relevant Module(s) | Planned Implementation File / Directory | Verification & Evidence Plan | Status | Evidence |
|---|---|---|---|---|---|---|
| SUB-1 | Root `README.md` and `k8s/README.md` with exact executable setup, run, test, K8s, CI/CD, and demo instructions | Docs | `README.md`, `k8s/README.md` | Fresh setup walkthrough & command verification | NOT STARTED | — |
| SUB-2 | Architecture docs (diagrams for system, Discover, Validate, DB ER, K8s, CI/CD, module table, Docker & K8s inventories) | Docs | `docs/architecture/{ARCHITECTURE,DOCKER_INVENTORY,K8S_INVENTORY}.md` | Reviewed against Guide/Description specs | IMPLEMENTED | Architecture & inventories reviewed against PDFs |
| SUB-3 | >= 3 Design Decision Records following Guide Section 11.1 template with real metrics | Docs | `docs/decisions/001-hybrid-rag.md`, `002-deterministic-verdict.md`, `003-qlora-scoring-model.md` | Verified against actual project measurements | NOT STARTED | — |
| SUB-4 | `docs/AI_USAGE_LOG.md` & `docs/CONTRIBUTIONS.md` (with 2-member table matching Git history & signatures) | Docs | `docs/AI_USAGE_LOG.md`, `docs/CONTRIBUTIONS.md` | Verified against `git shortlog` and partner details | NOT STARTED | — |
| SUB-5 | Final Report PDF (<= 10 pages excluding screenshots) covering all 12 required sections | Docs | `docs/reports/final_report.pdf` (generated from `docs/reports/build_report.py`) | PDF page count `<= 10` verified with `pypdf`/ReportLab | NOT STARTED | — |
| SUB-6 | Screenshot evidence — GitHub & CI: protected `main` + PR required checks, intentional merge-conflict PR, green & failing GitHub Actions runs | M14 | `docs/screenshots/github_*.png`, `docs/EVIDENCE_INDEX.md` | Real GitHub UI captures mapped in `EVIDENCE_INDEX.md` | NOT STARTED | — |
| SUB-7 | Screenshot evidence — Jenkins: green & failing Jenkins pipeline runs | M14 | `docs/screenshots/jenkins_*.png`, `docs/EVIDENCE_INDEX.md` | Real Jenkins Blue Ocean/Stage View captures | NOT STARTED | — |
| SUB-8 | Screenshot evidence — Kubernetes: all pods running, rollout & `rollout undo` rollback, NetworkPolicy test (`non-M5` fail / `M5` pass), `kubectl top` measurements | M14 | `docs/screenshots/k8s_*.png`, `docs/EVIDENCE_INDEX.md` | Real terminal/cluster captures mapped in `EVIDENCE_INDEX.md` | NOT STARTED | — |
| SUB-9 | Screenshot evidence - Application UI: profile, Discover results, live agent activity, verdict card, challenge, what-if version 2, `INSUFFICIENT EVIDENCE` | M1 | `docs/screenshots/ui_*.png`, `docs/EVIDENCE_INDEX.md` | Genuine Edge browser captures of live UI + Gateway | VERIFIED | All 7 UI flow screenshots captured in `docs/screenshots/ui_*.png` |
| SUB-10 | Screenshot evidence - RAG & AgenticOps: retrieval result, fine-tuning 3-way comparison, trace record, dashboard, drift report | M6, M10t, M13 | `docs/screenshots/ops_*.png`, `eval/results/`, `docs/EVIDENCE_INDEX.md` | Genuine dashboard capture + real CLI JSON results | IN PROGRESS | `ops_dashboard.png`, `retrieval_eval.json`, `drift_report.json`, `sample_trace_replay.json` captured; `ops_finetune_comparison.png` blocked pending Colab GPU |
| SUB-11 | Complete GitHub repository access for markers (`mazhar3077/idea-generator-agenticops` + `.env.example`, rubrics, eval sets, scripts) & submission checklist | M14 | `docs/SUBMISSION_CHECKLIST.md`, repo root | Verified repo URL, tag, and marker access instructions | IN PROGRESS | Private repo created; checklist created; marker access pending final visibility/Pro |
