# Evidence & Screenshot Index - CS4032 Semester Project

Every submission artifact and screenshot listed below must be **genuine** (captured from actual command output, CI runs, Kubernetes cluster state, or browser sessions). No fabricated outputs or edited screenshots are permitted.

---

## 1. GitHub & CI Evidence

| Evidence ID | Requirement | Target Path | How Obtained / Verified | Status |
|---|---|---|---|---|
| EV-GH-01 | Protected `main` + PR with required checks | `docs/screenshots/github_protected_branches.png`, `docs/screenshots/github_protected_main_pr.png`, `eval/results/platform_ci_evidence.json` | Public repository (`private: false`); `main` branch protection enabled (`enforce_admins: true`, `required_approving_review_count: 1`, required CI checks `lint-type-test`, `ui-tests`, `k8s-manifest-validate`, `kind-calico-deploy`); Issues `#4`–`#8`, `#11` linked; PR #9 (`Adnan3974` approved) & PR #10 (`Adnan3974` commits, `mazhar3077` approved) merged | VERIFIED (PNG + API) |
| EV-GH-02 | Intentional merge-conflict PR resolved | `docs/screenshots/github_merge_conflict_pr.png`, `eval/results/merge_conflict_evidence.txt` | Real PR #3 (`demo/conflict-resolution` -> `feat/phase6-infra-devops`, Closes `#6`) `CONFLICT (content)` on `DEPLOYMENT_NOTES.md`, resolved cleanly (`9ad92b5`) | VERIFIED (PR PNG + GIT LOG) |
| EV-GH-03 | Green GitHub Actions PR run | `docs/screenshots/github_actions_green.png`, `eval/results/platform_ci_evidence.json` | All 23 PR #2 checks green on `0fb841b` (`47579369542` `pr-checks` 21/21 jobs, `47579369568` `k8s-verify`, `47579369541` `jenkins-verify`) | VERIFIED (CI PNG + LOG) |
| EV-GH-04 | Failing GitHub Actions PR run | `docs/screenshots/github_actions_failing.png`, `eval/results/platform_ci_evidence.json` | Real Trivy CRITICAL CVE failure on PR #2 (run `47519817274` before CVE fix) + PR #1 `47507418608` | VERIFIED (CI PNG + LOG) |

---

## 2. Jenkins Delivery Pipeline Evidence

| Evidence ID | Requirement | Target Path | How Obtained / Verified | Status |
|---|---|---|---|---|
| EV-JK-01 | Green Jenkins pipeline run | `docs/screenshots/jenkins_stage_view.png`, `docs/screenshots/jenkins_green.png` | Run `47548067439`: Jenkins v2.580.3 executing repository `Jenkinsfile` (`EVAL_MIN_AGREEMENT=0.70`) -> Build `#1` `SUCCESS` (`8 min 34 sec`) | VERIFIED (REAL JENKINS UI PNG) |
| EV-JK-02 | Failing Jenkins pipeline run | `docs/screenshots/jenkins_failing.png`, `eval/results/jenkins_verification/jenkins_build2_fail_console.log` | Run `47548067439`: `EVAL_MIN_AGREEMENT=0.99` -> Build `#2` `FAILURE` (`7 min 11 sec`) failing at `Nightly Eval vs Baseline`, triggering `post { failure }` | VERIFIED (UI PNG + CONSOLE LOG) |

---

## 3. Kubernetes & Platform Evidence

| Evidence ID | Requirement | Target Path | How Obtained / Verified | Status |
|---|---|---|---|---|
| EV-K8S-01 | All pods running in `idea-validator` | `eval/results/k8s_verification/cluster_state.log` | Real `kind` v0.27.0 + Calico CNI run `47548067500`: StatefulSets, `db-migrate`, and 6 core pods Running/Ready | VERIFIED (CI LOG) |
| EV-K8S-02 | Rolling update & rollback (`rollout undo`) | `eval/results/k8s_verification/rollout_rollback.log` | Faulty image `ImagePullBackOff` kept `1/1 Running` (`maxUnavailable: 0`); `kubectl rollout undo` restored SHA `9f959f7` | VERIFIED (CI LOG) |
| EV-K8S-03 | NetworkPolicy enforcement test | `eval/results/k8s_verification/network_policy.log` | Calico CNI: `verdict-engine` external HTTPS timed out; internal `/health` 200; `tool-layer` external HTTPS 200 | VERIFIED (CI LOG) |
| EV-K8S-04 | Resource measurements (`kubectl top`) | `eval/results/k8s_verification/kubectl_top.log` | Run `47548067500` with official `metrics-server` (`--kubelet-insecure-tls`): node `254m` (12%) / `1912Mi` (24%) + all 8 pods measured | VERIFIED (CI LOG) |

---

## 4. Application UI Evidence (20 Screens & Core Flows)

| Evidence ID | Requirement | Target Path | How Obtained / Verified | Status |
|---|---|---|---|---|
| EV-UI-01 | Student Profile editor | `docs/screenshots/ui_profile.png` | Genuine Edge capture of live UI `/profile` with skills, hours/week, weeks, team size, compute, goal | VERIFIED |
| EV-UI-02 | Discover ranked results | `docs/screenshots/ui_discover_results.png` | Genuine Edge capture of live Discover workflow results ranked with verdicts over 1,735-card KB | VERIFIED |
| EV-UI-03 | Live agent activity (SSE) | `docs/screenshots/ui_live_agents.png` | Genuine Edge capture of live running agents, SSE events, tool calls, and token/USD spend | VERIFIED |
| EV-UI-04 | Complete Verdict Card | `docs/screenshots/ui_verdict_card.png` | Genuine Edge capture (`GO`, score `80.7`, `STABLE`, 4 gates, 6 scores + KB links, weights, versions) | VERIFIED |
| EV-UI-05 | Challenge flow | `docs/screenshots/ui_challenge.png` | Genuine Edge capture of live Challenge submission & M12 Critic verification | VERIFIED |
| EV-UI-06 | What-If Version 2 | `docs/screenshots/ui_whatif_v2.png` | Genuine Edge capture showing applied What-If creating `Version v2` (`NO-GO 64.8` -> `GO 72.3`) | VERIFIED |
| EV-UI-07 | `INSUFFICIENT EVIDENCE` card | `docs/screenshots/ui_insufficient_evidence.png` | Genuine Edge capture showing explicit missing sources/platforms explanation without guessing | VERIFIED |

---

## 5. RAG, Fine-Tuning & AgenticOps Evidence

| Evidence ID | Requirement | Target Path | How Obtained / Verified | Status |
|---|---|---|---|---|
| EV-OPS-01 | Hybrid retrieval result | `eval/results/retrieval_eval.json` | Real 22-query retrieval eval (`Recall@5=1.0`, `MRR=0.9545`, `NDCG@5=0.8164` on 1,735 cards) | VERIFIED (JSON) |
| EV-OPS-02 | Fine-tuning 3-way comparison | `eval/results/finetune_comparison.json`, `eval/results/train_experiments.json` | Complete 66-row 3-way test comparison: Base (`MAE=1.2758, Within-1=40.91%, Evid=48.48%`), Fine-Tuned (`MAE=0.7468, Within-1=69.70%, Evid=100.00%`), Hosted `gemini-3.5-flash-lite` Free Tier (`MAE=1.5846, Within-1=45.45%, Evid=100.00%, 969ms, $0`) | VERIFIED (ALL 3 MODELS EVALUATED) |
| EV-OPS-03 | Run Trace & Replay | `eval/results/sample_trace_replay.json` | Live `run_ea7469a137` JSONL trace + `replay_trace.py` (`deterministic_match: true`, `$0.0` replay cost) | VERIFIED (JSON) |
| EV-OPS-04 | AgenticOps Observability Dashboard | `docs/screenshots/ops_dashboard.png` | Genuine Edge capture of live `/observability` UI reading `/metrics` and `/drift` | VERIFIED |
| EV-OPS-05 | Ingestion Drift Report | `eval/results/drift_report.json` | Real post-ingestion drift report on 1,735 KB cards (freshness, niches, verdicts) & visible in `ops_dashboard.png` | VERIFIED |
| EV-OPS-06 | Verdict Tuning Confusion Matrices | `eval/results/verdict_tuning.json`, `eval/results/full_eval_report.json` | Real before/after confusion matrices (agreement `0.70`, false-GO `0.0`) & 4 behaviour checks | VERIFIED |
