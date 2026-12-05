"""Post-ingestion Drift Report CLI (M13 OPS-5)."""

from __future__ import annotations

import argparse
import json

from services.agenticops.src.drift import compute_drift_report


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate post-ingestion KB and verdict drift report.")
    parser.add_argument("--snapshot", default="data/snapshots/kb_cards.jsonl")
    parser.add_argument("--out", default="eval/results/drift_report.json")
    args = parser.parse_args()
    rep = compute_drift_report(snapshot_path=args.snapshot, out_path=args.out)
    print(json.dumps(rep.model_dump(), indent=2))


if __name__ == "__main__":
    main()
