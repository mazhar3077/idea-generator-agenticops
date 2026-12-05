"""M10t QLoRA fine-tuning script for Qwen2.5-1.5B-Instruct (designed for Colab/Kaggle T4 GPU)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import yaml


def load_train_config(path: str | Path = "jobs/finetune/config.yaml") -> dict[str, Any]:
    return dict(yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {})


def run_qlora_training(
    config_path: str | Path = "jobs/finetune/config.yaml",
    data_dir: str | Path = "data/finetune",
) -> dict[str, Any]:
    cfg = load_train_config(config_path)
    import torch

    if not torch.cuda.is_available():
        raise RuntimeError(
            "CUDA GPU not available on this host. Run jobs/finetune/colab_finetune.ipynb on Google Colab (T4) or Kaggle GPU."
        )

    from datasets import load_dataset
    from peft import LoraConfig, prepare_model_for_kbit_training
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
    from trl import SFTConfig, SFTTrainer

    model_name = cfg["model_name"]
    q_cfg = cfg["qlora"]
    t_cfg = cfg["training"]
    ddir = Path(data_dir)

    bnb_config = BitsAndBytesConfig(
        load_in_4bit=bool(q_cfg["load_in_4bit"]),
        bnb_4bit_quant_type=q_cfg["bnb_4bit_quant_type"],
        bnb_4bit_use_double_quant=bool(q_cfg["bnb_4bit_use_double_quant"]),
        bnb_4bit_compute_dtype=torch.float16,
    )

    tokenizer = AutoTokenizer.from_pretrained(model_name, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    model = AutoModelForCausalLM.from_pretrained(
        model_name,
        quantization_config=bnb_config,
        device_map="auto",
        trust_remote_code=True,
    )
    model = prepare_model_for_kbit_training(model)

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
        text = tokenizer.apply_chat_template(
            example["messages"], tokenize=False, add_generation_prompt=False
        )
        return {"text": text}

    train_ds = dataset["train"].map(format_chat)
    val_ds = dataset["validation"].map(format_chat)

    sft_args = SFTConfig(
        output_dir=t_cfg["output_dir"],
        num_train_epochs=int(t_cfg["num_train_epochs"]),
        per_device_train_batch_size=int(t_cfg["per_device_train_batch_size"]),
        gradient_accumulation_steps=int(t_cfg["gradient_accumulation_steps"]),
        learning_rate=float(t_cfg["learning_rate"]),
        lr_scheduler_type=t_cfg["lr_scheduler_type"],
        warmup_ratio=float(t_cfg["warmup_ratio"]),
        save_strategy=t_cfg["save_strategy"],
        eval_strategy="epoch",
        logging_steps=int(t_cfg["logging_steps"]),
        seed=int(cfg.get("seed", 42)),
        fp16=True,
        max_seq_length=int(t_cfg["max_seq_length"]),
        dataset_text_field="text",
    )

    trainer = SFTTrainer(
        model=model,
        args=sft_args,
        train_dataset=train_ds,
        eval_dataset=val_ds,
        peft_config=lora_config,
        processing_class=tokenizer,
    )
    train_res = trainer.train()
    trainer.save_model(t_cfg["output_dir"])
    tokenizer.save_pretrained(t_cfg["output_dir"])

    metrics = {
        "model_name": model_name,
        "train_loss": float(train_res.training_loss),
        "output_dir": t_cfg["output_dir"],
        "seed": cfg.get("seed", 42),
    }
    Path(t_cfg["output_dir"]).mkdir(parents=True, exist_ok=True)
    (Path(t_cfg["output_dir"]) / "train_metrics.json").write_text(
        json.dumps(metrics, indent=2), encoding="utf-8"
    )
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Run QLoRA fine-tuning for M10t.")
    parser.add_argument("--config", default="jobs/finetune/config.yaml")
    parser.add_argument("--data-dir", default="data/finetune")
    args = parser.parse_args()
    res = run_qlora_training(args.config, args.data_dir)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
