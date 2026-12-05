# ADR-003: QLoRA 1.5B Scoring Model with Schema Retry and Fallback (M10 / M10t)

- **Title:** Use Qwen2.5-1.5B-Instruct with QLoRA and deterministic/hosted fallback for M10
- **Status:** Accepted (Colab GPU training and human review pending)
- **Context:** Calling a hosted LLM for every scoring request increases per-verdict API cost and risks schema drift, while local CPU hardware lacks CUDA VRAM for large models.
- **Options:**
  1. Hosted LLM API only
  2. Full fine-tuning of a >= 7B model
  3. QLoRA fine-tuning of `Qwen/Qwen2.5-1.5B-Instruct` (`r=16, alpha=32`) served in a CPU container (`services/scoring_model/`) with schema retry and hosted/deterministic fallback
- **Decision:** QLoRA fine-tuning pipeline (`jobs/finetune/`) on 396 idea-split JSONL examples (`train=276, val=54, test=66` across 66 distinct ideas) paired with M10 retry and fallback (`services/scoring_model/`).
- **Why:** Keeps scoring low-cost and schema-validated while ensuring M1-M13 continue operating even when local GPU weights or hosted API keys are unavailable.
- **Cost:** Requires a free Google Colab T4 or Kaggle GPU run (`jobs/finetune/colab_finetune.ipynb`) and genuine human review of at least 60 rows (`data/finetune/human_review_sheet.csv`) to complete the 3-way evaluation table.
- **AI use:** Dataset builder, QLoRA notebook, and M10 service were drafted with AI assistance; idea-level split isolation was verified via `jobs/finetune/validate_dataset.py` and blockers are recorded honestly in `eval/results/finetune_comparison.json`.
