# ADR-003: QLoRA 1.5B Scoring Model with Schema Retry and Fallback (M10 / M10t)

- **Title:** Use Qwen2.5-1.5B-Instruct with QLoRA and deterministic/hosted fallback for M10
- **Status:** Accepted and Verified on Colab T4 (`human_checked_count: 70`)
- **Context:** Calling a hosted LLM for every scoring request increases per-verdict API cost and risks schema drift, while local CPU hardware lacks CUDA VRAM for large models.
- **Options:**
  1. Hosted LLM API only
  2. Full fine-tuning of a >= 7B model
  3. QLoRA fine-tuning of `Qwen/Qwen2.5-1.5B-Instruct` (`r=16, alpha=32` vs `r=32, lr=1e-4` validation-loss sweep, plus optional `--include-3b` benchmark for `Qwen/Qwen2.5-3B-Instruct`) served in a CPU container (`services/scoring_model/`) with schema retry and hosted/deterministic fallback
- **Decision:** Versioned KB-grounded `ft@v2` QLoRA pipeline (`jobs/finetune/`) on 396 deduplicated idea-split JSONL examples (`train=276, val=54, test=66` across 66 distinct ideas, archetype label leakage removed, real M6 hybrid retrieval + `ValidatorsService.score_all(...)` features) paired with M10 retry and fallback (`services/scoring_model/`).
- **Why:** Keeps scoring low-cost and schema-validated while ensuring M1-M13 continue operating even when local GPU weights or hosted API keys are unavailable. Colab Tesla T4 (`14.56 GB`) sweep selected `exp_1p5b_r16_lr2e4` (`val_loss = 0.8105` vs `0.8871` for `r=32`). On 66 held-out test rows (`eval/results/finetune_comparison.json`), fine-tuning reduced MAE from `1.2758` to `0.7468`, lifted within-1-pt accuracy from `40.91%` to `69.70%`, and raised valid KB evidence citations from `48.48%` to `100.00%` (`95.45%` JSON validity, `$0.00`/score).
- **Cost:** Trained on free Google Colab T4 GPU (`469.05s` for winning run, `492.32s` for `r=32`). `70` rows across `12` ideas (`66/66` test + `4` val) were human-reviewed (`mazhar3077: 35`, `Adnan3974: 35`) via `review_web.py`. Hosted comparison (`gemini-3.5-flash-lite` on Google AI Studio Free Tier, `66/66` rows, `969 ms`, `$0.00`/score) completed with `MAE = 1.5846`, `Within-1 = 45.45%`, `JSON = 98.48%`, `Evid = 100.00%`.
- **AI use:** Dataset builder (`ft@v1` -> `ft@v2` audit), fast review console (`review_web.py`), resumable T4 sweep notebook, and M10 service were drafted with AI assistance; idea-level split isolation (`0` leakage, `0` duplicates) was verified via `jobs/finetune/validate_dataset.py` and real T4 training/eval artifacts are saved in `eval/results/train_experiments.json` and `eval/results/finetune_comparison.json`.
