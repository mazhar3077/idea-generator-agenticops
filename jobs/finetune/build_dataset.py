"""Build >= 300 idea-split JSONL chat examples across all 6 dimensions and 0-5 score levels."""

from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path
from typing import Any

from schemas import DIMENSION_NAMES, DimensionName, IdeaCard
from services.agenticops.src.registry import load_registry_snapshot
from services.validators.src.features import load_rubric

DATASET_VERSION = "ft@v1"


def _load_kb_cards(snapshot_path: str | Path) -> list[IdeaCard]:
    p = Path(snapshot_path)
    if not p.exists():
        raise FileNotFoundError(f"KB snapshot not found: {p}")
    cards: list[IdeaCard] = []
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.strip():
            cards.append(IdeaCard(**json.loads(line)))
    return cards


def _load_excluded_idea_titles(eval_path: str | Path) -> set[str]:
    p = Path(eval_path)
    if not p.exists():
        return set()
    titles: set[str] = set()
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            if "title" in row:
                titles.add(str(row["title"]).strip().lower())
    return titles


def _score_anchor_text(rubric: dict[str, Any], score: float) -> str:
    anchors = rubric.get("anchors") or {}
    bucket = max(0, min(5, round(score)))
    return str(anchors.get(bucket, anchors.get(str(bucket), "Rubric-grounded assessment.")))


def _make_example(
    idea_id: str,
    title: str,
    description: str,
    dim: DimensionName,
    target_score: float,
    confidence: float,
    ev_cards: list[IdeaCard],
    split: str,
    abstained: bool,
    rubric_ver: str,
    rubric: dict[str, Any],
) -> dict[str, Any]:
    ev_ids = [] if abstained else [f"{c.id}#c0" for c in ev_cards]
    ev_context = (
        "No KB evidence retrieved."
        if abstained
        else "\n".join(
            f"- [{c.id}#c0] ({c.source}) {c.name}: {c.summary[:160]}" for c in ev_cards
        )
    )
    anchor_desc = _score_anchor_text(rubric, target_score)
    reason = (
        "Abstained: zero valid KB evidence IDs available."
        if abstained
        else f"{anchor_desc} Grounded in {', '.join(ev_ids)}."
    )
    sys_msg = (
        f"You are a rubric-grounded startup/project scorer for dimension '{dim}' ({rubric_ver}). "
        "Return ONLY valid JSON with keys: score (0-5), confidence (0-1), evidence_ids (list), reason (str), abstained (bool). "
        "Cite only provided evidence_ids; abstain if evidence is missing for demand_pain/competition/differentiation."
    )
    user_msg = (
        f"Idea: {title}\n"
        f"Description: {description}\n"
        f"Dimension: {dim}\n"
        f"Evidence:\n{ev_context}"
    )
    assistant_json = json.dumps(
        {
            "score": round(target_score, 2),
            "confidence": round(confidence, 2),
            "evidence_ids": ev_ids,
            "reason": reason,
            "abstained": abstained,
        },
        ensure_ascii=False,
    )
    return {
        "example_id": f"ft_{idea_id}_{dim}",
        "idea_id": idea_id,
        "split": split,
        "dimension": dim,
        "dataset_version": DATASET_VERSION,
        "rubric_version": rubric_ver,
        "provenance": {
            "card_ids": [c.id for c in ev_cards] if not abstained else [],
            "sources": sorted({c.source for c in ev_cards}) if not abstained else [],
        },
        "human_checked": False,
        "reviewer": None,
        "reviewed_at": None,
        "messages": [
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": user_msg},
            {"role": "assistant", "content": assistant_json},
        ],
    }


def build_finetune_dataset(
    snapshot_path: str | Path = "data/snapshots/kb_cards.jsonl",
    out_dir: str | Path = "data/finetune",
    eval_ideas_path: str | Path = "eval/verdicts/labelled_ideas.jsonl",
    num_ideas: int = 66,
    seed: int = 42,
) -> dict[str, Any]:
    """Generate >= 300 idea-split JSONL chat examples + 72-row human review CSV."""
    rng = random.Random(seed)
    cards = _load_kb_cards(snapshot_path)
    excluded_titles = _load_excluded_idea_titles(eval_ideas_path)
    reg = load_registry_snapshot()

    by_source: dict[str, list[IdeaCard]] = {}
    for c in cards:
        by_source.setdefault(c.source, []).append(c)
    sources = sorted(by_source.keys())

    # 6 verdict archetypes cycling to guarantee coverage of all 0-5 score levels & GO/PIVOT/NO-GO/INSUFFICIENT_EVIDENCE
    archetypes = [
        ("GO_strong", {"demand_pain": 4.6, "competition": 4.1, "differentiation": 4.4, "feasibility": 4.7, "risk": 4.5, "learning": 4.3}, 0.86, False),
        ("GO_borderline", {"demand_pain": 3.8, "competition": 3.4, "differentiation": 3.6, "feasibility": 3.7, "risk": 3.9, "learning": 3.8}, 0.78, False),
        ("PIVOT_floor", {"demand_pain": 4.2, "competition": 3.6, "differentiation": 1.2, "feasibility": 4.3, "risk": 4.0, "learning": 3.5}, 0.74, False),
        ("NO_GO_scope", {"demand_pain": 3.5, "competition": 2.2, "differentiation": 2.4, "feasibility": 0.9, "risk": 3.8, "learning": 3.2}, 0.80, False),
        ("NO_GO_risk_clone", {"demand_pain": 2.1, "competition": 1.0, "differentiation": 0.6, "feasibility": 2.5, "risk": 0.5, "learning": 2.0}, 0.82, False),
        ("INSUFFICIENT_abstain", {"demand_pain": 0.0, "competition": 0.0, "differentiation": 0.0, "feasibility": 3.6, "risk": 3.8, "learning": 3.4}, 0.35, True),
    ]

    idea_specs: list[tuple[str, str, str, tuple[str, dict[str, float], float, bool], list[IdeaCard]]] = []
    idx = 0
    cursor = 0
    while len(idea_specs) < num_ideas and cursor < len(cards) * 2:
        base_card = cards[cursor % len(cards)]
        cursor += 7
        title = f"Student Tool inspired by {base_card.name}"[:120]
        if title.lower() in excluded_titles:
            continue
        arch = archetypes[idx % len(archetypes)]
        # Pick 3 cards across available sources for multi-platform provenance
        ev_bundle: list[IdeaCard] = [base_card]
        for s in sources:
            if s != base_card.source and by_source[s]:
                ev_bundle.append(rng.choice(by_source[s]))
        idea_id = f"ft_idea_{idx:03d}"
        desc = f"{arch[0].replace('_', ' ')} candidate addressing {base_card.summary[:160]}"
        idea_specs.append((idea_id, title, desc, arch, ev_bundle[:3]))
        idx += 1

    # Idea-level deterministic split (70% train / 15% val / 15% test)
    indices = list(range(len(idea_specs)))
    rng.shuffle(indices)
    n_train = int(len(indices) * 0.70)
    n_val = int(len(indices) * 0.15)
    split_map: dict[int, str] = {}
    for pos, i in enumerate(indices):
        if pos < n_train:
            split_map[i] = "train"
        elif pos < n_train + n_val:
            split_map[i] = "val"
        else:
            split_map[i] = "test"

    rubrics = {d: load_rubric(d) for d in DIMENSION_NAMES}
    all_rows: list[dict[str, Any]] = []
    by_split: dict[str, list[dict[str, Any]]] = {"train": [], "val": [], "test": []}

    for i, (idea_id, title, desc, arch, ev_bundle) in enumerate(idea_specs):
        split = split_map[i]
        _, dim_scores, base_conf, abstain_ev = arch
        for dim in DIMENSION_NAMES:
            abstained = abstain_ev and dim in ("demand_pain", "competition", "differentiation")
            sc = 0.0 if abstained else dim_scores[dim]
            conf = 0.0 if abstained else base_conf
            rub_ver = f"{dim}@v{reg.rubrics.get(dim, 1)}"
            row = _make_example(
                idea_id=idea_id,
                title=title,
                description=desc,
                dim=dim,
                target_score=sc,
                confidence=conf,
                ev_cards=ev_bundle,
                split=split,
                abstained=abstained,
                rubric_ver=rub_ver,
                rubric=rubrics[dim],
            )
            all_rows.append(row)
            by_split[split].append(row)

    out_p = Path(out_dir)
    out_p.mkdir(parents=True, exist_ok=True)
    for name, rows in [("all", all_rows), ("train", by_split["train"]), ("val", by_split["val"]), ("test", by_split["test"])]:
        with (out_p / f"{name}.jsonl").open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # Export 72 diverse examples (12 ideas x 6 dims, balanced across archetypes) for easy human review
    review_rows = all_rows[:72]
    review_csv = out_p / "human_review_sheet.csv"
    with review_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "example_id",
            "idea_id",
            "dimension",
            "idea_and_evidence_preview",
            "proposed_score",
            "proposed_confidence",
            "proposed_reason",
            "human_score",
            "human_confidence",
            "human_reason",
            "human_checked",
            "reviewer_github",
            "notes",
        ])
        for r in review_rows:
            ans = json.loads(r["messages"][2]["content"])
            preview = r["messages"][1]["content"].replace("\n", " | ")[:260]
            writer.writerow([
                r["example_id"],
                r["idea_id"],
                r["dimension"],
                preview,
                ans["score"],
                ans["confidence"],
                ans["reason"],
                ans["score"],
                ans["confidence"],
                ans["reason"],
                "FALSE",
                "",
                "",
            ])

    manifest = {
        "dataset_version": DATASET_VERSION,
        "total_examples": len(all_rows),
        "total_ideas": len(idea_specs),
        "splits": {k: len(v) for k, v in by_split.items()},
        "ideas_per_split": {
            "train": n_train,
            "val": n_val,
            "test": len(indices) - n_train - n_val,
        },
        "human_review_sheet_rows": len(review_rows),
        "human_checked_count": 0,
    }
    (out_p / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Build M10t fine-tuning dataset from KB snapshot.")
    parser.add_argument("--snapshot", default="data/snapshots/kb_cards.jsonl")
    parser.add_argument("--out-dir", default="data/finetune")
    parser.add_argument("--num-ideas", type=int, default=66)
    args = parser.parse_args()
    res = build_finetune_dataset(snapshot_path=args.snapshot, out_dir=args.out_dir, num_ideas=args.num_ideas)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
