"""Configuration loader for M11 Verdict Engine."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml

from schemas import DIMENSION_NAMES, DimensionName, GoalType


@dataclass(frozen=True)
class VerdictConfig:
    engine_version: str
    config_version: str
    weights: dict[GoalType, dict[DimensionName, float]]
    t_go: float
    t_no: float
    floor: float
    confidence_threshold: float
    min_evidence_sources: int
    min_evidence_platforms: int
    duplicate_diff_override: float
    team_coordination_factor: float
    penalty_per_objection: float
    max_penalty_per_dimension: float
    confidence_penalty_per_objection: float
    weight_perturbation_pct: float
    score_perturbation_points: float


def normalize_weights(raw: dict[DimensionName, float]) -> dict[DimensionName, float]:
    """Normalize weights so they are non-negative and sum strictly to 100.0."""
    for dim in DIMENSION_NAMES:
        if raw.get(dim, 0.0) < 0.0:
            raise ValueError(f"Weight for {dim} cannot be negative")
    total = sum(float(raw[dim]) for dim in DIMENSION_NAMES)
    if total <= 0.0:
        raise ValueError("Total weights must be strictly positive")
    return {dim: round(float(raw[dim]) * 100.0 / total, 6) for dim in DIMENSION_NAMES}


def load_verdict_config(path: str | Path | None = None) -> VerdictConfig:
    raw_path: str | Path = (
        path if path is not None else os.getenv("VERDICT_CONFIG_PATH", "config/verdict_config.yaml")
    )
    cfg_path = Path(raw_path)
    with cfg_path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle)

    normalized_goals: dict[GoalType, dict[DimensionName, float]] = {}
    for goal in ("startup", "portfolio", "course_project"):
        normalized_goals[goal] = normalize_weights(data["weights"][goal])  # type: ignore[index]

    thresholds = data["thresholds"]
    feasibility = data["feasibility"]
    challenge = data["challenge"]
    sensitivity = data["sensitivity"]

    return VerdictConfig(
        engine_version=str(data.get("engine_version", "m11@v1")),
        config_version=str(data.get("config_version", "w1")),
        weights=normalized_goals,
        t_go=float(thresholds["T_go"]),
        t_no=float(thresholds["T_no"]),
        floor=float(thresholds["floor"]),
        confidence_threshold=float(thresholds["confidence_threshold"]),
        min_evidence_sources=int(thresholds["min_evidence_sources"]),
        min_evidence_platforms=int(thresholds["min_evidence_platforms"]),
        duplicate_diff_override=float(thresholds["duplicate_differentiation_override"]),
        team_coordination_factor=float(feasibility["team_coordination_factor"]),
        penalty_per_objection=float(challenge["penalty_per_objection"]),
        max_penalty_per_dimension=float(challenge["max_penalty_per_dimension"]),
        confidence_penalty_per_objection=float(challenge["confidence_penalty_per_objection"]),
        weight_perturbation_pct=float(sensitivity["weight_perturbation_pct"]),
        score_perturbation_points=float(sensitivity["score_perturbation_points"]),
    )
