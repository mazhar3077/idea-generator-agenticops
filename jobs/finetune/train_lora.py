"""M10t T4-optimized resumable QLoRA fine-tuning script with validation-only selection & sweep."""

from __future__ import annotations

import argparse
import gc
import inspect
import json
import random
import shutil
from pathlib import Path
from typing import Any

import numpy as np
import yaml


def load_train_config(path: str | Path = "jobs/finetune/config.yaml") -> dict[str, Any]:
    return dict(yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {})


def _find_latest_checkpoint(output_dir: Path) -> str | None:
    if not output_dir.exists():
        return None
    ckpts = sorted(
        (p for p in output_dir.iterdir() if p.is_dir() and p.name.startswith("checkpoint-")),
        key=lambda p: int(p.name.split("-")[-1]) if p.name.split("-")[-1].isdigit() else -1,
    )
    return str(ckpts[-1]) if ckpts else None


def run_qlora_training(
    config_path: str | Path = "jobs/finetune/config.yaml",
    data_dir: str | Path = "data/finetune",
    experiment_override: dict[str, Any] | None = None,
    output_root: str | Path | None = None,
) -> dict[str, Any]:
    cfg = load_train_config(config_path)
    import torch

    if not torch.cuda.is_available():
        raise RuntimeError(
            "CUDA GPU not available on this host. Run jobs/finetune/colab_finetune.ipynb on Google Colab (T4 16GB)."
        )

    seed = int(cfg.get("seed", 42))
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)

    import bitsandbytes
    import peft
    import transformers
    import trl
    from datasets import load_dataset
    from peft import LoraConfig, prepare_model_for_kbit_training
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        BitsAndBytesConfig,
        EarlyStoppingCallback,
    )
    from trl import SFTConfig, SFTTrainer

    q_cfg = dict(cfg["qlora"])
    t_cfg = dict(cfg["training"])
    if experiment_override:
        for k in ("model_name",):
            if k in experiment_override:
                cfg[k] = experiment_override[k]
        for k in ("lora_r", "lora_alpha", "lora_dropout"):
            if k in experiment_override:
                q_cfg[k] = experiment_override[k]
        for k in ("learning_rate", "per_device_train_batch_size", "gradient_accumulation_steps", "num_train_epochs"):
            if k in experiment_override:
                t_cfg[k] = experiment_override[k]

    model_name = str(cfg["model_name"])
    exp_name = str((experiment_override or {}).get("name", "default"))
    out_dir = (Path(output_root) / exp_name) if output_root else Path(t_cfg["output_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    best_adapter_dir = out_dir / "best_adapter"
    metrics_file = out_dir / "train_metrics.json"
    if metrics_file.exists() and (best_adapter_dir / "adapter_config.json").exists():
        return dict(json.loads(metrics_file.read_text(encoding="utf-8")))

    ddir = Path(data_dir)

    gpu_props = torch.cuda.get_device_properties(0)
    gpu_info = {"name": gpu_props.name, "vram_gb": round(gpu_props.total_memory / (1024**3), 2)}

    bnb_config = BitsAndBytesConfig(
        load_in_4bit=bool(q_cfg["load_in_4bit"]),
        bnb_4bit_quant_type=q_cfg["bnb_4bit_quant_type"],
        bnb_4bit_use_double_quant=bool(q_cfg["bnb_4bit_use_double_quant"]),
        bnb_4bit_compute_dtype=torch.float16,
    )

    tokenizer = AutoTokenizer.from_pretrained(model_name, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"

    model = AutoModelForCausalLM.from_pretrained(
        model_name,
        quantization_config=bnb_config,
        torch_dtype=torch.float16,
        device_map="auto",
        trust_remote_code=True,
    )
    model.config.use_cache = False
    model = prepare_model_for_kbit_training(
        model,
        use_gradient_checkpointing=bool(t_cfg.get("gradient_checkpointing", True)),
    )
    for param in model.parameters():
        if param.dtype == torch.bfloat16:
            param.data = param.data.to(torch.float32 if param.requires_grad else torch.float16)

    lora_config = LoraConfig(
        r=int(q_cfg["lora_r"]),
        lora_alpha=int(q_cfg["lora_alpha"]),
        lora_dropout=float(q_cfg["lora_dropout"]),
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=list(q_cfg["target_modules"]),
    )

    dataset = load_dataset(
        "json",
        data_files={"train": str(ddir / "train.jsonl"), "validation": str(ddir / "val.jsonl")},
    )

    def format_chat(example: dict[str, Any]) -> dict[str, str]:
        text = tokenizer.apply_chat_template(example["messages"], tokenize=False, add_generation_prompt=False)
        return {"text": text}

    train_ds = dataset["train"].map(format_chat)
    val_ds = dataset["validation"].map(format_chat)

    sft_params = inspect.signature(SFTConfig.__init__).parameters
    sft_kwargs: dict[str, Any] = {
        "output_dir": str(out_dir),
        "num_train_epochs": int(t_cfg["num_train_epochs"]),
        "per_device_train_batch_size": int(t_cfg["per_device_train_batch_size"]),
        "per_device_eval_batch_size": int(t_cfg.get("per_device_eval_batch_size", 4)),
        "gradient_accumulation_steps": int(t_cfg["gradient_accumulation_steps"]),
        "gradient_checkpointing": bool(t_cfg.get("gradient_checkpointing", True)),
        "optim": str(t_cfg.get("optim", "paged_adamw_8bit")),
        "learning_rate": float(t_cfg["learning_rate"]),
        "lr_scheduler_type": str(t_cfg["lr_scheduler_type"]),
        "eval_strategy": str(t_cfg.get("eval_strategy", "steps")),
        "eval_steps": int(t_cfg.get("eval_steps", 10)),
        "save_strategy": str(t_cfg.get("save_strategy", "steps")),
        "save_steps": int(t_cfg.get("save_steps", 10)),
        "save_total_limit": int(t_cfg.get("save_total_limit", 2)),
        "load_best_model_at_end": bool(t_cfg.get("load_best_model_at_end", True)),
        "metric_for_best_model": str(t_cfg.get("metric_for_best_model", "eval_loss")),
        "greater_is_better": False,
        "logging_steps": int(t_cfg.get("logging_steps", 5)),
        "seed": seed,
        "fp16": True,
        "bf16": False,
        "report_to": "none",
    }
    if "warmup_ratio" in sft_params:
        sft_kwargs["warmup_ratio"] = float(t_cfg["warmup_ratio"])
    if "max_seq_length" in sft_params:
        sft_kwargs["max_seq_length"] = int(t_cfg["max_seq_length"])
    elif "max_length" in sft_params:
        sft_kwargs["max_length"] = int(t_cfg["max_seq_length"])
    if "dataset_text_field" in sft_params:
        sft_kwargs["dataset_text_field"] = "text"

    sft_args = SFTConfig(**sft_kwargs)

    patience = int(t_cfg.get("early_stopping_patience", 3))
    trainer_params = inspect.signature(SFTTrainer.__init__).parameters
    trainer_kwargs: dict[str, Any] = {
        "model": model,
        "args": sft_args,
        "train_dataset": train_ds,
        "eval_dataset": val_ds,
        "peft_config": lora_config,
        "callbacks": [EarlyStoppingCallback(early_stopping_patience=patience)],
    }
    if "processing_class" in trainer_params:
        trainer_kwargs["processing_class"] = tokenizer
    else:
        trainer_kwargs["tokenizer"] = tokenizer
    if "dataset_text_field" in trainer_params and "dataset_text_field" not in sft_kwargs:
        trainer_kwargs["dataset_text_field"] = "text"

    trainer = SFTTrainer(**trainer_kwargs)
    for param in trainer.model.parameters():
        if param.dtype == torch.bfloat16:
            param.data = param.data.to(torch.float32 if param.requires_grad else torch.float16)

    resume_ckpt = _find_latest_checkpoint(out_dir)
    train_res = trainer.train(resume_from_checkpoint=resume_ckpt)
    val_metrics = trainer.evaluate()

    trainer.save_model(str(best_adapter_dir))
    tokenizer.save_pretrained(str(best_adapter_dir))

    metrics = {
        "experiment": exp_name,
        "model_name": model_name,
        "lora_r": int(q_cfg["lora_r"]),
        "lora_alpha": int(q_cfg["lora_alpha"]),
        "learning_rate": float(t_cfg["learning_rate"]),
        "train_loss": round(float(train_res.training_loss), 4),
        "val_loss": round(float(val_metrics.get("eval_loss", 999.0)), 4),
        "train_runtime_sec": round(float(train_res.metrics.get("train_runtime", 0.0)), 2),
        "resumed_from": resume_ckpt,
        "adapter_dir": str(best_adapter_dir),
        "gpu": gpu_info,
        "seed": seed,
        "package_versions": {
            "torch": torch.__version__,
            "transformers": transformers.__version__,
            "peft": peft.__version__,
            "trl": trl.__version__,
            "bitsandbytes": bitsandbytes.__version__,
        },
    }
    metrics_file.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    del trainer, model
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    return metrics


def run_experiment_sweep(
    config_path: str | Path = "jobs/finetune/config.yaml",
    data_dir: str | Path = "data/finetune",
    output_root: str | Path = "models/experiments",
    include_3b: bool = False,
) -> dict[str, Any]:
    """Run controlled experiments on train/val splits and pick winner strictly by lowest val_loss."""
    cfg = load_train_config(config_path)
    experiments = list(cfg.get("experiments") or [])
    if not experiments:
        res = run_qlora_training(config_path=config_path, data_dir=data_dir)
        return {"best": res, "runs": [res]}

    runs: list[dict[str, Any]] = []
    for exp in experiments:
        if exp.get("optional_3b") and not include_3b:
            continue
        metrics = run_qlora_training(
            config_path=config_path,
            data_dir=data_dir,
            experiment_override=exp,
            output_root=output_root,
        )
        runs.append(metrics)

    best = min(runs, key=lambda r: float(r.get("val_loss", 999.0)))
    canonical_adapter = Path(cfg["training"]["output_dir"])
    if canonical_adapter.exists():
        shutil.rmtree(canonical_adapter)
    shutil.copytree(best["adapter_dir"], canonical_adapter)

    summary = {"selected_by": "lowest_val_loss", "best": best, "runs": runs}
    out_summary = Path(output_root) / "train_experiments.json"
    out_summary.parent.mkdir(parents=True, exist_ok=True)
    out_summary.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Run T4-optimized resumable QLoRA fine-tuning for M10t.")
    parser.add_argument("--config", default="jobs/finetune/config.yaml")
    parser.add_argument("--data-dir", default="data/finetune")
    parser.add_argument("--sweep", action="store_true", help="Run controlled experiments and select best val_loss")
    parser.add_argument("--include-3b", action="store_true", help="Also benchmark optional Qwen2.5-3B-Instruct")
    parser.add_argument("--output-root", default="models/experiments")
    args = parser.parse_args()
    if args.sweep:
        res = run_experiment_sweep(args.config, args.data_dir, args.output_root, args.include_3b)
    else:
        res = run_qlora_training(args.config, args.data_dir)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
