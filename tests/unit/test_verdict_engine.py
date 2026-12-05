"""Comprehensive unit tests for M11 Deterministic Verdict Engine."""

from __future__ import annotations

from schemas import (
    ChallengeObjection,
    DimensionName,
    DimensionScore,
    StudentProfile,
    VerdictInput,
)
from services.verdict_engine.src.config import load_verdict_config, normalize_weights
from services.verdict_engine.src.engine import evaluate_challenge, evaluate_verdict
from services.verdict_engine.src.gates import compute_available_hours


def _make_profile(**overrides: object) -> StudentProfile:
    base = {
        "user_id": "u_1",
        "skills": ["python", "react"],
        "hours_per_week": 10.0,
        "weeks_available": 12,
        "team_size": 1,
        "compute": "laptop",
        "goal": "portfolio",
        "interests": ["devtools"],
    }
    base.update(overrides)
    return StudentProfile(**base)  # type: ignore[arg-type]


def _make_scores(
    values: dict[DimensionName, float] | None = None,
    confs: dict[DimensionName, float] | None = None,
) -> list[DimensionScore]:
    defaults: dict[DimensionName, float] = {
        "demand_pain": 4.0,
        "competition": 4.0,
        "differentiation": 4.0,
        "feasibility": 4.0,
        "risk": 4.0,
        "learning": 4.0,
    }
    if values:
        defaults.update(values)
    default_confs: dict[DimensionName, float] = {d: 0.8 for d in defaults}
    if confs:
        default_confs.update(confs)

    return [
        DimensionScore(
            dimension=dim,
            score=score,
            confidence=default_confs[dim],
            evidence_ids=[f"card_1#c{idx}"],
            features={"n_sources": 4},
            reason=f"Evidence-backed score for {dim}",
            rubric_version=f"{dim}@v1",
            model="deterministic-test",
        )
        for idx, (dim, score) in enumerate(defaults.items())
    ]


def _make_input(**overrides: object) -> VerdictInput:
    base = {
        "idea_id": "idea_1",
        "version": 1,
        "run_id": "run_1",
        "profile": _make_profile(),
        "scores": _make_scores(),
        "unique_sources": 4,
        "unique_platforms": 2,
        "estimated_effort_hours": 80.0,
        "risk_blocker": None,
        "duplicate_product": None,
    }
    base.update(overrides)
    return VerdictInput(**base)  # type: ignore[arg-type]


def test_worked_example_from_description_section_5_4() -> None:
    """Reproduces Description 5.4 worked example: 70.5 GO, BORDERLINE on -20% feasibility weight."""
    cfg = load_verdict_config()
    scores = _make_scores(
        {
            "demand_pain": 3.5,
            "competition": 2.0,
            "differentiation": 3.0,
            "feasibility": 4.0,
            "risk": 3.5,
            "learning": 4.5,
        }
    )
    payload = _make_input(
        profile=_make_profile(goal="portfolio"),
        scores=scores,
        estimated_effort_hours=80.0,
    )
    result = evaluate_verdict(payload, cfg)
    assert result.score == 70.5
    assert result.verdict == "GO"
    assert result.stability == "BORDERLINE"
    assert result.sensitivity.runs == 14
    assert any(
        "feasibility weight -20%" in f.perturbation and f.new_verdict == "PIVOT"
        for f in result.sensitivity.flips
    )
    assert any(
        s.dimension == "competition" and s.new_verdict == "GO"
        for s in result.what_would_make_go
    )


def test_evidence_hard_gate_insufficient() -> None:
    payload = _make_input(unique_sources=2, unique_platforms=2)
    res = evaluate_verdict(payload)
    assert res.verdict == "INSUFFICIENT_EVIDENCE"
    assert res.gates["evidence"] == "fail"
    assert res.missing_evidence

    payload_plat = _make_input(unique_sources=5, unique_platforms=1)
    res2 = evaluate_verdict(payload_plat)
    assert res2.verdict == "INSUFFICIENT_EVIDENCE"
    assert res2.gates["evidence"] == "fail"


def test_feasibility_hard_gate_individual_and_team() -> None:
    solo = _make_profile(hours_per_week=10, weeks_available=2, team_size=1)
    assert compute_available_hours(solo, 0.75) == 20.0

    # 2-person team at 10h/wk * 12w with alpha=0.75 -> 120 * 1.75 = 210.0h
    team = _make_profile(hours_per_week=10, weeks_available=12, team_size=2)
    assert compute_available_hours(team, 0.75) == 210.0

    res_fail = evaluate_verdict(_make_input(profile=solo, estimated_effort_hours=50.0))
    assert res_fail.verdict == "NO-GO"
    assert res_fail.gates["feasibility"] == "fail"
    assert "30.0h" in next(g.reason for g in res_fail.gate_details if g.gate == "feasibility")

    res_pass = evaluate_verdict(_make_input(profile=team, estimated_effort_hours=200.0))
    assert res_pass.gates["feasibility"] == "pass"


def test_risk_and_duplicate_hard_gates() -> None:
    res_risk = evaluate_verdict(_make_input(risk_blocker="Violates GDPR biometric consent"))
    assert res_risk.verdict == "NO-GO"
    assert res_risk.gates["risk"] == "fail"
    assert "GDPR" in res_risk.summary_reason

    # Duplicate fails when differentiation < 3.0
    dup_low = _make_input(
        duplicate_product="CloneApp",
        scores=_make_scores({"differentiation": 2.5}),
    )
    res_dup_fail = evaluate_verdict(dup_low)
    assert res_dup_fail.verdict == "NO-GO"
    assert res_dup_fail.gates["duplicate"] == "fail"
    assert "CloneApp" in res_dup_fail.summary_reason

    # Duplicate passes when differentiation >= 3.0
    dup_ok = _make_input(
        duplicate_product="CloneApp",
        scores=_make_scores({"differentiation": 3.0}),
    )
    res_dup_ok = evaluate_verdict(dup_ok)
    assert res_dup_ok.gates["duplicate"] == "pass"


def test_thresholds_and_first_five_floor_scope() -> None:
    # Score >= 70, but demand_pain < 1.5 -> PIVOT
    low_core = _make_scores(
        {
            "demand_pain": 1.0,
            "competition": 5.0,
            "differentiation": 5.0,
            "feasibility": 5.0,
            "risk": 5.0,
            "learning": 5.0,
        }
    )
    res_pivot = evaluate_verdict(
        _make_input(profile=_make_profile(goal="course_project"), scores=low_core)
    )
    assert res_pivot.score >= 70.0
    assert res_pivot.verdict == "PIVOT"
    assert res_pivot.weakest_dimension == "demand_pain"

    # Score >= 70, learning < 1.5 (6th dimension is NOT subject to floor) -> GO
    low_learning = _make_scores(
        {
            "demand_pain": 4.5,
            "competition": 4.5,
            "differentiation": 4.5,
            "feasibility": 4.5,
            "risk": 4.5,
            "learning": 1.0,
        }
    )
    res_go = evaluate_verdict(
        _make_input(profile=_make_profile(goal="startup"), scores=low_learning)
    )
    assert res_go.verdict == "GO"

    # Score < 50 -> NO-GO
    low_all = _make_scores(
        {
            d: 2.0
            for d in (
                "demand_pain",
                "competition",
                "differentiation",
                "feasibility",
                "risk",
                "learning",
            )
        }
    )
    res_nogo = evaluate_verdict(_make_input(scores=low_all))
    assert res_nogo.score == 40.0
    assert res_nogo.verdict == "NO-GO"


def test_confidence_gate_abstains_below_half() -> None:
    low_conf = _make_scores(
        confs={
            d: 0.3
            for d in (
                "demand_pain",
                "competition",
                "differentiation",
                "feasibility",
                "risk",
                "learning",
            )
        }
    )
    res = evaluate_verdict(_make_input(scores=low_conf, unique_sources=3))
    # 0.7 * 0.3 + 0.3 * 0.6 = 0.21 + 0.18 = 0.39 < 0.5
    assert res.confidence < 0.5
    assert res.verdict == "INSUFFICIENT_EVIDENCE"


def test_weight_normalization() -> None:
    norm = normalize_weights(
        {
            "demand_pain": 50,
            "competition": 50,
            "differentiation": 50,
            "feasibility": 50,
            "risk": 0,
            "learning": 0,
        }
    )
    assert round(sum(norm.values()), 5) == 100.0
    assert norm["demand_pain"] == 25.0


def test_challenge_penalties_and_unsupported_discard() -> None:
    payload = _make_input()
    objections = [
        ChallengeObjection(
            objection_id="o1",
            dimension="demand_pain",
            claim="HN thread says pain is seasonal",
            evidence_ids=["card_1#c0"],
            supported=True,
        ),
        ChallengeObjection(
            objection_id="o2",
            dimension="demand_pain",
            claim="Second valid objection",
            evidence_ids=["card_2#c0"],
            supported=True,
        ),
        ChallengeObjection(
            objection_id="o3",
            dimension="demand_pain",
            claim="Third valid objection hits -1.0 cap",
            evidence_ids=["card_3#c0"],
            supported=True,
        ),
        ChallengeObjection(
            objection_id="o4",
            dimension="risk",
            claim="Unsupported rumor",
            evidence_ids=[],
            supported=False,
        ),
    ]
    chal = evaluate_challenge(payload, objections)
    assert chal.accepted_count == 3
    assert chal.discarded_count == 1
    demand = next(s for s in chal.updated_verdict.scores if s.dimension == "demand_pain")
    risk = next(s for s in chal.updated_verdict.scores if s.dimension == "risk")
    assert demand.score == 3.0  # 4.0 - max_cap(1.0)
    assert demand.confidence == 0.5  # 0.8 - 3*0.1
    assert risk.score == 4.0  # unchanged


def test_determinism_same_input_same_output() -> None:
    payload = _make_input()
    r1 = evaluate_verdict(payload)
    r2 = evaluate_verdict(payload)
    assert r1.model_dump() == r2.model_dump()
