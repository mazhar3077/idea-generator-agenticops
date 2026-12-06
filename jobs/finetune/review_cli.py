"""Human review helpers: import CSV review sheet or run interactive terminal review CLI."""

from __future__ import annotations

import argparse
import csv
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def import_human_review_csv(
    csv_path: str | Path = "data/finetune/human_review_sheet.csv",
    data_dir: str | Path = "data/finetune",
) -> dict[str, Any]:
    """Import genuinely human-checked rows from CSV into reviewed.jsonl and split JSONLs."""
    cp = Path(csv_path)
    ddir = Path(data_dir)
    if not cp.exists():
        raise FileNotFoundError(f"Review CSV not found: {cp}")

    updates: dict[str, dict[str, Any]] = {}
    with cp.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            checked = str(row.get("human_checked", "")).strip().upper() in ("TRUE", "1", "YES")
            uncertain = str(row.get("uncertain", "")).strip().upper() in ("TRUE", "1", "YES")
            inspected = str(row.get("evidence_inspected", "TRUE")).strip().upper() in ("TRUE", "1", "YES", "")
            reviewer = str(row.get("reviewer_github", "")).strip()
            if checked and not uncertain and inspected and reviewer:
                updates[row["example_id"]] = {
                    "score": float(row["human_score"]),
                    "confidence": float(row["human_confidence"]),
                    "reason": str(row["human_reason"]).strip(),
                    "reviewer": reviewer,
                    "reviewed_at": str(row.get("reviewed_at") or "").strip(),
                    "review_decision": str(row.get("review_decision") or "").strip(),
                    "evidence_flag": str(row.get("evidence_flag") or "FALSE").strip().upper() == "TRUE",
                    "reasoning_flag": str(row.get("reasoning_flag") or "FALSE").strip().upper() == "TRUE",
                    "notes": str(row.get("notes") or "").strip(),
                }

    reviewed_records: list[dict[str, Any]] = []
    now = datetime.now(UTC).isoformat()
    for split in ("train", "val", "test"):
        spath = ddir / f"{split}.jsonl"
        if not spath.exists():
            continue
        new_lines: list[str] = []
        for line in spath.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            obj = json.loads(line)
            eid = obj["example_id"]
            if eid in updates:
                u = updates[eid]
                ans = json.loads(obj["messages"][2]["content"])
                if "original_proposed" not in obj:
                    obj["original_proposed"] = {
                        "score": ans.get("score"),
                        "confidence": ans.get("confidence"),
                        "reason": ans.get("reason"),
                        "evidence_ids": ans.get("evidence_ids"),
                        "abstained": ans.get("abstained", False),
                    }
                ans["score"] = u["score"]
                ans["confidence"] = u["confidence"]
                ans["reason"] = u["reason"]
                obj["messages"][2]["content"] = json.dumps(ans, ensure_ascii=False)
                obj["human_checked"] = True
                obj["reviewer"] = u["reviewer"]
                obj["reviewed_at"] = u["reviewed_at"] or now
                obj["review_decision"] = u["review_decision"] or (
                    "accepted" if float(ans["score"]) == float(obj["original_proposed"]["score"]) else "corrected"
                )
                obj["evidence_flag"] = u["evidence_flag"]
                obj["reasoning_flag"] = u["reasoning_flag"]
                if u["notes"]:
                    obj["reviewer_notes"] = u["notes"]
                reviewed_records.append(obj)
            new_lines.append(json.dumps(obj, ensure_ascii=False))
        spath.write_text("\n".join(new_lines) + "\n", encoding="utf-8")

    with (ddir / "reviewed.jsonl").open("w", encoding="utf-8") as f:
        for r in reviewed_records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    return {"imported_human_checked": len(reviewed_records), "reviewers": sorted({r["reviewer"] for r in reviewed_records})}


def run_interactive_cli(data_dir: str | Path = "data/finetune", reviewer: str = "") -> None:
    if not reviewer:
        reviewer = input("Enter your GitHub handle (e.g., mazhar3077 or Adnan3974): ").strip()
    if not reviewer:
        print("Reviewer handle is required.")
        return
    ddir = Path(data_dir)
    train_path = ddir / "train.jsonl"
    rows = [json.loads(line) for line in train_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    count = 0
    for obj in rows:
        if obj.get("human_checked"):
            continue
        ans = json.loads(obj["messages"][2]["content"])
        print("\n" + "=" * 60)
        print(f"{obj['example_id']} ({obj['dimension']})")
        print(obj["messages"][1]["content"][:350])
        print(f"Proposed -> score={ans['score']}, conf={ans['confidence']}, reason={ans['reason']}")
        raw_sc = input("Accept [Enter], type new score (0-5), or 'q' to save & quit: ").strip()
        if raw_sc.lower() == "q":
            break
        if raw_sc:
            ans["score"] = float(raw_sc)
            new_reason = input("Optional updated reason [Enter to keep]: ").strip()
            if new_reason:
                ans["reason"] = new_reason
        obj["messages"][2]["content"] = json.dumps(ans, ensure_ascii=False)
        obj["human_checked"] = True
        obj["reviewer"] = reviewer
        obj["reviewed_at"] = datetime.now(UTC).isoformat()
        count += 1

    train_path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    reviewed = [r for r in rows if r.get("human_checked")]
    (ddir / "reviewed.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in reviewed) + "\n", encoding="utf-8"
    )
    print(f"Saved {count} new reviews (total human_checked={len(reviewed)}).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Human review CLI / CSV importer for M10t.")
    parser.add_argument("--import-csv", action="store_true", help="Import human_review_sheet.csv")
    parser.add_argument("--reviewer", default="")
    args = parser.parse_args()
    if args.import_csv:
        print(json.dumps(import_human_review_csv(), indent=2))
    else:
        run_interactive_cli(reviewer=args.reviewer)


if __name__ == "__main__":
    main()
