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
| EV-OPS-02 | Fine-tuning 3-way comparison | `eval/results/finetune_comparison.json` | Real output table (Base vs Fine-tuned vs Hosted); currently records honest GPU/API blocker | BLOCKED (COLAB RUN PENDING) |
| EV-OPS-03 | Run Trace & Replay | `eval/results/sample_trace_replay.json` | Live `run_ea7469a137` JSONL trace + `replay_trace.py` (`deterministic_match: true`, `$0.0` replay cost) | VERIFIED (JSON) |
| EV-OPS-04 | AgenticOps Observability Dashboard | `docs/screenshots/ops_dashboard.png` | Genuine Edge capture of live `/observability` UI reading `/metrics` and `/drift` | VERIFIED |
| EV-OPS-05 | Ingestion Drift Report | `eval/results/drift_report.json` | Real post-ingestion drift report on 1,735 KB cards (freshness, niches, verdicts) & visible in `ops_dashboard.png` | VERIFIED |
| EV-OPS-06 | Verdict Tuning Confusion Matrices | `eval/results/verdict_tuning.json`, `eval/results/full_eval_report.json` | Real before/after confusion matrices (agreement `0.70`, false-GO `0.0`) & 4 behaviour checks | VERIFIED |
