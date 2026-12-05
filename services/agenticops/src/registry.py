"""M13 Versioned prompt & rubric registry with change-detection."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict


class RegistrySnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompts: dict[str, int]
    rubrics: dict[str, int]
    verdict_config_version: str
    bundle_hash: str
    rubrics_bundle_version: str


def load_registry_snapshot(
    prompts_dir: str | Path = "prompts",
    rubrics_dir: str | Path = "rubrics",
    verdict_cfg_path: str | Path = "config/verdict_config.yaml",
) -> RegistrySnapshot:
    prompts: dict[str, int] = {}
    pdir = Path(prompts_dir)
    if pdir.exists():
        for pf in sorted(pdir.glob("*.yaml")):
            data: dict[str, Any] = yaml.safe_load(pf.read_text(encoding="utf-8")) or {}
            prompts[pf.stem] = int(data.get("version", 1))

    rubrics: dict[str, int] = {}
    rdir = Path(rubrics_dir)
    if rdir.exists():
        for rf in sorted(rdir.glob("*.yaml")):
            data = yaml.safe_load(rf.read_text(encoding="utf-8")) or {}
            rubrics[rf.stem] = int(data.get("version", 1))

    v_ver = "v1"
    vpath = Path(verdict_cfg_path)
    if vpath.exists():
        vdata = yaml.safe_load(vpath.read_text(encoding="utf-8")) or {}
        v_ver = str(vdata.get("config_version", "v1"))

    canonical = json.dumps({"prompts": prompts, "rubrics": rubrics, "verdict": v_ver}, sort_keys=True)
    digest = hashlib.sha256(canonical.encode()).hexdigest()[:12]
    max_rub = max(rubrics.values()) if rubrics else 1
    return RegistrySnapshot(
        prompts=prompts,
        rubrics=rubrics,
        verdict_config_version=v_ver,
        bundle_hash=digest,
        rubrics_bundle_version=f"r{max_rub}-{digest[:6]}",
    )


def has_registry_changed(previous_hash: str, current: RegistrySnapshot | None = None) -> bool:
    cur = current or load_registry_snapshot()
    return cur.bundle_hash != previous_hash
