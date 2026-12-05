# ADR-003: QLoRA 1.5B Scoring Model with Schema Retry and Fallback (M10 / M10t)

- **Title:** Use Qwen2.5-1.5B-Instruct with QLoRA and deterministic/hosted fallback for M10
- **Status:** Accepted (Colab GPU training and human review pending)
- **Context:** Calling a hosted LLM for every scoring request increases per-verdict API cost and risks schema drift, while local CPU hardware lacks CUDA VRAM for large models.
- **Options:**
  1. Hosted LLM API only
  2. Full fine-tuning of a >= 7B model
  3. QLoRA fine-tuning of `Qwen/Qwen2.5-1.5B-Instruct` (`r=16, alpha=32` vs `r=32, lr=1e-4` validation-loss sweep, plus optional `--include-3b` benchmark for `Qwen/Qwen2.5-3B-Instruct`) served in a CPU container (`services/scoring_model/`) with schema retry and hosted/deterministic fallback
- **Decision:** Versioned KB-grounded `ft@v2` QLoRA pipeline (`jobs/finetune/`) on 396 deduplicated idea-split JSONL examples (`train=276, val=54, test=66` across 66 distinct ideas, archetype label leakage removed, real M6 hybrid retrieval + `ValidatorsService.score_all(...)` features) paired with M10 retry and fallback (`services/scoring_model/`).
- **Why:** Keeps scoring low-cost and schema-validated while ensuring M1-M13 continue operating even when local GPU weights or hosted API keys are unavailable. Gradient checkpointing, `paged_adamw_8bit`, cosine LR warmup, `EarlyStoppingCallback`, and Google Drive checkpoint auto-resume make Colab T4 16GB runs restart-safe.
- **Cost:** Requires a free Google Colab T4 GPU run (`jobs/finetune/colab_finetune.ipynb`) and genuine human review of at least 60 rows (`python -m jobs.finetune.review_web --port 8765` or `data/finetune/human_review_sheet.csv`) to complete the 3-way evaluation table.
- **AI use:** Dataset builder (`ft@v1` -> `ft@v2` audit), fast review console (`review_web.py`), resumable T4 sweep notebook, and M10 service were drafted with AI assistance; idea-level split isolation (`0` leakage, `0` duplicates) was verified via `jobs/finetune/validate_dataset.py` and blockers are recorded honestly in `eval/results/finetune_comparison.json`.
