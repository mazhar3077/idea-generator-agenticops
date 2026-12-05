"""Parallel Scorer Agent 3 (M9): Feasibility & Learning/Portfolio Value."""

from __future__ import annotations

from typing import Any

from schemas import DimensionScore, StudentProfile
from services.validators.src.agents.base import RawScorerFn, call_model_with_retry_and_fallback
from services.validators.src.features import load_rubric


async def score_feasibility_learning(
    title: str,
    description: str,
    profile: StudentProfile,
    features: dict[str, Any],
    raw_scorer_fn: RawScorerFn | None = None,
) -> tuple[list[DimensionScore], bool, int]:
    feas_rub = load_rubric("feasibility")
    learn_rub = load_rubric("learning")
    feas_ver = f"feasibility@v{feas_rub.get('version', 1)}"
    learn_ver = f"learning@v{learn_rub.get('version', 1)}"

    ev_ids: list[str] = list(features.get("valid_evidence_ids") or [])
    est_hours = float(features.get("estimated_effort_hours", 80.0))
    avail_hours = float(features.get("available_hours", 80.0))
    ratio = float(features.get("effort_ratio", 1.0))
    skill_overlap = float(features.get("skill_overlap_ratio", 0.5))
    new_skills = int(features.get("new_skills_count", 1))
    compute_match = bool(features.get("compute_match", True))

    if ratio <= 0.65:
        feas_score = 4.6
    elif ratio <= 0.85:
        feas_score = 4.1
    elif ratio <= 1.0:
        feas_score = 3.3
    elif ratio <= 1.25:
        feas_score = 1.8
    else:
        feas_score = 0.8
    if not compute_match:
        feas_score = max(0.5, round(feas_score - 1.5, 2))

    learn_raw = 2.8 + 1.0 * skill_overlap + 0.35 * min(3, max(1, new_skills))
    if profile.goal in ("portfolio", "course_project"):
        learn_raw += 0.35
    learn_score = round(min(5.0, max(1.0, learn_raw)), 2)

    det_feas = DimensionScore(
        dimension="feasibility",
        score=feas_score,
        confidence=0.86,
        evidence_ids=ev_ids[:2],
        features={
            "estimated_effort_hours": est_hours,
            "available_hours": avail_hours,
            "effort_ratio": ratio,
            "skill_overlap_ratio": skill_overlap,
            "compute_match": compute_match,
        },
        reason=(
            f"Effort {est_hours:.0f}h vs {avail_hours:.0f}h student capacity "
            f"(ratio={ratio:.2f}, compute_match={compute_match})."
        ),
        rubric_version=feas_ver,
        model="m9-rubric-scorer",
    )
    det_learn = DimensionScore(
        dimension="learning",
        score=learn_score,
        confidence=0.82,
        evidence_ids=ev_ids[:2],
        features={"skill_overlap_ratio": skill_overlap, "new_skills_count": new_skills, "goal": profile.goal},
        reason=f"Goal={profile.goal}; aligns with student stack (overlap={skill_overlap:.2f}) while adding {new_skills} skill(s).",
        rubric_version=learn_ver,
        model="m9-rubric-scorer",
    )

    sc_feas, fb1, r1 = await call_model_with_retry_and_fallback(
        "feasibility",
        {"title": title, "description": description, "features": det_feas.features},
        det_feas,
        set(ev_ids),
        raw_scorer_fn=raw_scorer_fn,
    )
    sc_learn, fb2, r2 = await call_model_with_retry_and_fallback(
        "learning",
        {"title": title, "description": description, "features": det_learn.features},
        det_learn,
        set(ev_ids),
        raw_scorer_fn=raw_scorer_fn,
    )
    return [sc_feas, sc_learn], (fb1 or fb2), (r1 + r2)
