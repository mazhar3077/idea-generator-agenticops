# M10 / M10t Scoring Model & Fine-Tuning Documentation

## 1. Selected Open Model
- **Base Model:** `Qwen/Qwen2.5-1.5B-Instruct` (1.5B parameters, Apache-2.0)
- **Justification:** Fits the 1B–3B requirement, follows structured JSON rubric instructions reliably, trains in 4-bit QLoRA (`bitsandbytes` + `peft` + `trl`) on a single free Google Colab T4 (16 GB VRAM) or Kaggle GPU, and quantizes to ~1.0 GB `Q4_K_M` GGUF for CPU inference via `llama-cpp-python` (`services/scoring_model/`).
- **Large Weights Policy:** `.gguf`, `.safetensors`, `.bin`, and `.pt` files are excluded from Git via `.gitignore` and distributed via release artifacts or mounted PVCs.

## 2. Dataset (`ft@v1` — `data/finetune/`)
- **Total Examples:** 396 JSONL chat examples across 66 distinct ideas (6 dimensions per idea)
- **Idea-Level Split (Zero Leakage):**
  - `train.jsonl`: 276 examples (46 ideas)
  - `val.jsonl`: 54 examples (9 ideas)
  - `test.jsonl`: 66 examples (11 ideas)
- **Coverage:** All 6 dimensions (`demand_pain`, `competition`, `differentiation`, `feasibility`, `risk`, `learning`), score levels `0–5`, and verdict archetypes (`GO`, `PIVOT`, `NO-GO`, `INSUFFICIENT_EVIDENCE` abstention).
- **Human Review (`>= 60` Required):**
  - `data/finetune/human_review_sheet.csv` provides 72 pre-formatted rows (12 ideas × 6 dimensions).
  - Reviewers (`mazhar3077`, `Adnan3974`) inspect/adjust `human_score`, `human_confidence`, `human_reason`, set `human_checked = TRUE` and `reviewer_github`, then run:
    ```bash
    python -m jobs.finetune.review_cli --import-csv
    python -m jobs.finetune.validate_dataset
    ```
  - Current `human_checked_count`: **0** (pending genuine human review).

## 3. Training & Evaluation
- **Config:** [jobs/finetune/config.yaml](file:///c:/Users/HP/Desktop/SCD_project/jobs/finetune/config.yaml) (`r=16`, `alpha=32`, `lr=2e-4`, `epochs=3`, `seed=42`)
- **Colab / Kaggle Notebook:** [jobs/finetune/colab_finetune.ipynb](file:///c:/Users/HP/Desktop/SCD_project/jobs/finetune/colab_finetune.ipynb)
- **3-Way Evaluation:** `python -m jobs.finetune.eval_models` → [eval/results/finetune_comparison.json](file:///c:/Users/HP/Desktop/SCD_project/eval/results/finetune_comparison.json)
- **Fallback Guarantee:** When GGUF weights or GPU/API keys are unavailable, `services/scoring_model` falls back cleanly to hosted API (if configured) or deterministic rubric scoring so `M1–M13` never breaks, and `M11` remains the sole deterministic source of final verdicts.
