# ADR-002: Deterministic Verdict Engine Separate from LLM Scoring (M11)

- **Title:** Separate LLM scoring (M9/M10) from deterministic verdict computation (M11)
- **Status:** Accepted
- **Context:** Letting an LLM output final `GO`, `PIVOT`, `NO-GO`, or `INSUFFICIENT_EVIDENCE` decisions directly causes non-deterministic flips, missed feasibility or risk gates, and ungrounded guesses when evidence is thin.
- **Options:**
  1. Single end-to-end LLM prompt producing both scores and verdict
  2. Pure heuristics without LLM-assisted dimension scoring
  3. Evidence-grounded 6-dimension scoring (M9/M10) passed into a deterministic Python verdict engine (M11) with ConfigMap-backed rules
- **Decision:** Deterministic M11 Verdict Engine (`services/verdict_engine/`) enforcing 4 hard gates, profile-specific weights, floor `1.5` on the first 5 dimensions, confidence formula (`0.7 * mean_conf + 0.3 * min(1, sources / 5)`), 14-run sensitivity check (`BORDERLINE`), challenge penalties, and what-if `v2` creation.
- **Why:** Guarantees repeatable verdicts, matches the worked example (`70.5 GO, BORDERLINE` -> `73.5 GO`), and achieved `agreement = 0.70` with `false_go_count = 0` on the 20-case labelled evaluation set (`eval/results/full_eval_report.json`).
- **Cost:** Requires maintaining versioned rubrics (`r1-63f0eb`), `k8s/configmaps/verdict-config.yaml`, and unit tests for every gate and threshold boundary.
- **AI use:** Drafted with AI assistance; formulas, worked example, and confusion-matrix metrics were verified via `pytest` and `jobs/evaluation/src/run_eval.py`.
