"""M13 Tracing: JSONL trace writer/reader under run_id and deterministic trace replay."""

from __future__ import annotations

import json
import os
from pathlib import Path

from schemas import TraceRecord


def get_traces_dir() -> Path:
    path = Path(os.getenv("TRACES_DIR", "data/traces"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def append_trace_record(record: TraceRecord, traces_dir: Path | None = None) -> Path:
    tdir = traces_dir or get_traces_dir()
    tdir.mkdir(parents=True, exist_ok=True)
    fpath = tdir / f"{record.run_id}.jsonl"
    with fpath.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record.model_dump()) + "\n")
    return fpath


def read_trace_records(run_id: str, traces_dir: Path | None = None) -> list[TraceRecord]:
    tdir = traces_dir or get_traces_dir()
    fpath = tdir / f"{run_id}.jsonl"
    if not fpath.exists():
        return []
    out: list[TraceRecord] = []
    for line in fpath.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        out.append(TraceRecord(**json.loads(line)))
    return sorted(out, key=lambda r: r.step_id)


def list_trace_files(traces_dir: Path | None = None) -> list[Path]:
    tdir = traces_dir or get_traces_dir()
    return sorted(tdir.glob("*.jsonl"))
