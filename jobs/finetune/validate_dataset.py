"""Validate M10t JSONL fine-tuning dataset: schema, evidence IDs, idea-split isolation, human review count."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from schemas import DIMENSION_NAMES


def validate_finetune_dataset(
    data_dir: str | Path = "data/finetune",
    snapshot_path: str | Path = "data/snapshots/kb_cards.jsonl",
) -> dict[str, Any]:
    ddir = Path(data_dir)
    valid_cards: set[str] = set()
    snap = Path(snapshot_path)
    if snap.exists():
        for line in snap.read_text(encoding="utf-8").splitlines():
            if line.strip():
                valid_cards.add(json.loads(line)["id"])

    errors: list[str] = []
    seen_example_ids: set[str] = set()
    seen_prompts: set[str] = set()
    split_ideas: dict[str, set[str]] = {"train": set(), "val": set(), "test": set()}
    dims_seen: set[str] = set()
    score_levels_seen: set[int] = set()
    human_checked_count = 0
    total_rows = 0

    for split in ("train", "val", "test"):
        fpath = ddir / f"{split}.jsonl"
        if not fpath.exists():
            errors.append(f"Missing split file: {fpath}")
            continue
        for idx, line in enumerate(fpath.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            total_rows += 1
            row = json.loads(line)
            eid = str(row.get("example_id") or "")
            iid = str(row.get("idea_id") or "")
            dim = str(row.get("dimension") or "")
            if not eid or eid in seen_example_ids:
                errors.append(f"{split}:{idx} duplicate/missing example_id={eid}")
            seen_example_ids.add(eid)
            split_ideas[split].add(iid)
            if dim not in DIMENSION_NAMES:
                errors.append(f"{split}:{idx} invalid dimension={dim}")
            dims_seen.add(dim)

            msgs = row.get("messages") or []
            if [m.get("role") for m in msgs] != ["system", "user", "assistant"]:
                errors.append(f"{split}:{idx} invalid chat message roles")
                continue
            u_text = str(msgs[1].get("content", ""))
            if u_text in seen_prompts:
                errors.append(f"{split}:{idx} duplicate user prompt")
            seen_prompts.add(u_text)
            for leak in ("go_strong", "no_go_risk_clone", "pivot_floor", "insufficient_abstain"):
                if leak in u_text.lower().replace(" ", "_"):
                    errors.append(f"{split}:{idx} archetype label leakage in prompt: {leak}")

            try:
                ans = json.loads(msgs[2]["content"])
                sc = float(ans["score"])
                conf = float(ans["confidence"])
                if not (0.0 <= sc <= 5.0 and 0.0 <= conf <= 1.0):
                    errors.append(f"{split}:{idx} score/confidence out of range")
                score_levels_seen.add(round(sc))
                for ev_id in ans.get("evidence_ids") or []:
                    cid = str(ev_id).split("#")[0]
                    if valid_cards and cid not in valid_cards:
                        errors.append(f"{split}:{idx} unknown KB card_id={cid}")
            except Exception as exc:
                errors.append(f"{split}:{idx} invalid assistant JSON: {exc}")

            if row.get("human_checked") is True and row.get("reviewer"):
                human_checked_count += 1

    # Check zero idea-level leakage across splits
    if split_ideas["train"] & split_ideas["val"]:
        errors.append("Idea leakage between train and val")
    if split_ideas["train"] & split_ideas["test"]:
        errors.append("Idea leakage between train and test")
    if split_ideas["val"] & split_ideas["test"]:
        errors.append("Idea leakage between val and test")

    # Also check reviewed.jsonl if present
    reviewed_path = ddir / "reviewed.jsonl"
    if reviewed_path.exists():
        rev_rows = [json.loads(line) for line in reviewed_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        human_checked_count = max(
            human_checked_count,
            sum(1 for r in rev_rows if r.get("human_checked") is True and r.get("reviewer")),
        )

    return {
        "valid": len(errors) == 0,
        "total_examples": total_rows,
        "split_counts": {k: len(v) for k, v in split_ideas.items()},
        "dimensions_covered": sorted(dims_seen),
        "score_levels_covered": sorted(score_levels_seen),
        "human_checked_count": human_checked_count,
        "errors": errors[:20],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate M10t fine-tuning dataset.")
    parser.add_argument("--data-dir", default="data/finetune")
    parser.add_argument("--snapshot", default="data/snapshots/kb_cards.jsonl")
    args = parser.parse_args()
    res = validate_finetune_dataset(args.data_dir, args.snapshot)
    print(json.dumps(res, indent=2))
    if not res["valid"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
