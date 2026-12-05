# Evidence & Screenshot Index — CS4032 Semester Project

Every submission artifact and screenshot listed below must be **genuine** (captured from actual command output, CI runs, Kubernetes cluster state, or browser sessions). No fabricated outputs or edited screenshots are permitted.

---

## 1. GitHub & CI Evidence

| Evidence ID | Requirement | Target Path | How Obtained / Verified | Status |
|---|---|---|---|---|
| EV-GH-01 | Protected `main` + PR with required checks | `docs/screenshots/github_branch_protection_pr.png` | GitHub Settings -> Branch protection / Ruleset (requires Pro or Public repo) + open PR showing required status checks | NOT STARTED |
| EV-GH-02 | Intentional merge-conflict PR resolved | `docs/screenshots/github_merge_conflict_pr.png` | Two branches editing the same file lines, conflict resolved cleanly in PR and merged | NOT STARTED |
| EV-GH-03 | Green GitHub Actions PR run | `docs/screenshots/github_actions_green.png` | All `pr-checks.yml` jobs green on PR | NOT STARTED |
| EV-GH-04 | Failing GitHub Actions PR run | `docs/screenshots/github_actions_failing.png` | Intentional failing check (e.g., lint/test/retrieval gate) caught on PR before fix | NOT STARTED |

---

## 2. Jenkins Delivery Pipeline Evidence

| Evidence ID | Requirement | Target Path | How Obtained / Verified | Status |
|---|---|---|---|---|
| EV-JK-01 | Green Jenkins pipeline run | `docs/screenshots/jenkins_green.png` | Jenkins Stage View showing Checkout -> Build/SHA Tag -> Push -> Deploy -> Smoke -> Eval green | NOT STARTED |
| EV-JK-02 | Failing Jenkins pipeline run | `docs/screenshots/jenkins_failing.png` | Jenkins run halted on failed smoke test / eval regression (`Pipeline failed, nothing promoted`) | NOT STARTED |

---

## 3. Kubernetes & Platform Evidence

| Evidence ID | Requirement | Target Path | How Obtained / Verified | Status |
|---|---|---|---|---|
| EV-K8S-01 | All pods running in `idea-validator` | `docs/screenshots/k8s_all_pods.png` | `kubectl get pods,svc,pvc -n idea-validator` showing all module pods `Running` & `Ready` | NOT STARTED |
| EV-K8S-02 | Rolling update & rollback (`rollout undo`) | `docs/screenshots/k8s_rollout_rollback.png` | `kubectl rollout status`, bad release failing readiness, `kubectl rollout undo`, restored healthy revision | NOT STARTED |
| EV-K8S-03 | NetworkPolicy enforcement test | `docs/screenshots/k8s_network_policy.png` | Non-M5 pod blocked reaching external HTTPS (`curl` timeout/fail) AND M5 `tool-layer` pod succeeding | NOT STARTED |
| EV-K8S-04 | Resource measurements (`kubectl top`) | `docs/screenshots/k8s_kubectl_top.png` | `kubectl top pods -n idea-validator` matching Config/Deployment `requests` & `limits` | NOT STARTED |

---

## 4. Application UI Evidence (20 Screens & Core Flows)

| Evidence ID | Requirement | Target Path | How Obtained / Verified | Status |
|---|---|---|---|---|
| EV-UI-01 | Student Profile editor | `docs/screenshots/ui_profile.png` | Browser capture of `/profile` showing skills, hours/week, weeks, team size, compute, goal | NOT STARTED |
| EV-UI-02 | Discover ranked results | `docs/screenshots/ui_discover_results.png` | Browser capture of `/discover/results/:runId` with ranked ideas and verdicts | NOT STARTED |
| EV-UI-03 | Live agent activity (SSE) | `docs/screenshots/ui_live_agents.png` | Browser capture of live running agent, tool calls, and token/USD spend stream | NOT STARTED |
| EV-UI-04 | Complete Verdict Card | `docs/screenshots/ui_verdict_card.png` | Browser capture of verdict, score, confidence, stability, 4 gates, 6 scores + evidence links, weights, versions | NOT STARTED |
| EV-UI-05 | Challenge flow | `docs/screenshots/ui_challenge.png` | Browser capture of Challenge submission & Critic evidence check result | NOT STARTED |
| EV-UI-06 | What-If Version 2 | `docs/screenshots/ui_whatif_v2.png` | Browser capture showing applied change creating `Version 2` with updated verdict | NOT STARTED |
| EV-UI-07 | `INSUFFICIENT EVIDENCE` card | `docs/screenshots/ui_insufficient_evidence.png` | Browser capture showing explicit missing sources/platforms explanation without guessing | NOT STARTED |

---

## 5. RAG, Fine-Tuning & AgenticOps Evidence

| Evidence ID | Requirement | Target Path | How Obtained / Verified | Status |
|---|---|---|---|---|
| EV-OPS-01 | Hybrid retrieval result | `docs/screenshots/ops_retrieval_result.png` | Retrieval query output showing `evidence_id` (`card_id#chunk`), source URL, quote, and RRF+rerank score + `eval/results/retrieval_eval.json` | DATA VERIFIED / SCREENSHOT PENDING |
| EV-OPS-02 | Fine-tuning 3-way comparison | `docs/screenshots/ops_finetune_comparison.png` | Real output table (Base vs Fine-tuned vs Hosted: MAE, % within 1 pt, valid JSON %, real evidence ID %, latency, cost) + `eval/results/finetune_comparison.json` | BLOCKED (COLAB RUN PENDING) |
| EV-OPS-03 | Run Trace & Replay | `docs/screenshots/ops_trace.png` | `GET /runs/{id}/trace` / JSONL trace + `replay_trace.py` verification | CODE VERIFIED / SCREENSHOT PENDING |
| EV-OPS-04 | AgenticOps Observability Dashboard | `docs/screenshots/ops_dashboard.png` | Live `/observability` UI backed by `/metrics` (cost/verdict, latency/agent, cache hit rate, fallbacks, approvals, blocked injections) | CODE VERIFIED / SCREENSHOT PENDING |
| EV-OPS-05 | Ingestion Drift Report | `docs/screenshots/ops_drift_report.png` | Post-ingestion drift report output (`eval/results/drift_report.json` / CLI output) | DATA VERIFIED / SCREENSHOT PENDING |
| EV-OPS-06 | Verdict Tuning Confusion Matrices | `eval/results/verdict_tuning.json` | Before-and-after tuning confusion matrices, agreement, and separate false-GO rate | NOT STARTED |
