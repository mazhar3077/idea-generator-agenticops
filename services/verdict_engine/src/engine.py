"""Main deterministic Verdict Engine orchestrator (M11)."""

from __future__ import annotations

from schemas import (
    ChallengeObjection,
    ChallengeResult,
    DimensionName,
    DimensionScore,
    VerdictInput,
    VerdictResult,
    VersionInfo,
)
from services.verdict_engine.src.challenge import apply_challenge_objections
from services.verdict_engine.src.config import VerdictConfig, load_verdict_config
from services.verdict_engine.src.gates import evaluate_hard_gates
from services.verdict_engine.src.scoring import (
    compute_overall_confidence,
    compute_weighted_score,
    decide_verdict_from_metrics,
    find_weakest_dimension,
)
from services.verdict_engine.src.sensitivity import run_sensitivity_analysis
from services.verdict_engine.src.whatif import compute_what_would_make_go


def evaluate_verdict(
    payload: VerdictInput,
    config: VerdictConfig | None = None,
) -> VerdictResult:
    """Deterministically turn 6 dimension scores + profile + gates into a VerdictResult."""
    cfg = config or load_verdict_config()
    scores_map: dict[DimensionName, DimensionScore] = {s.dimension: s for s in payload.scores}
    weights = cfg.weights[payload.profile.goal]

    gate_results, gate_verdict, gate_reason, missing_evidence = evaluate_hard_gates(
        payload, scores_map, cfg
    )
    weighted_score = compute_weighted_score(scores_map, weights)
    confidence = compute_overall_confidence(scores_map, payload.unique_sources)

    if gate_verdict is not None:
        final_verdict = gate_verdict
        weakest = find_weakest_dimension(scores_map, cfg.floor)
        summary_reason = gate_reason
    else:
        final_verdict, weakest, summary_reason, conf_missing = decide_verdict_from_metrics(
            weighted_score, confidence, scores_map, cfg
        )
        missing_evidence.extend(conf_missing)

    stability, sensitivity = run_sensitivity_analysis(
        payload, scores_map, weights, final_verdict, cfg
    )
    what_if = compute_what_would_make_go(
        payload, scores_map, weights, gate_results, final_verdict, stability, cfg
    )

    return VerdictResult(
        idea_id=payload.idea_id,
        version=payload.version,
        run_id=payload.run_id,
        verdict=final_verdict,
        stability=stability,
        score=weighted_score,
        confidence=confidence,
        gates={g.gate: g.status for g in gate_results},
        gate_details=gate_results,
        weights=weights,
        thresholds={"T_go": cfg.t_go, "T_no": cfg.t_no, "floor": cfg.floor},
        scores=[scores_map[d] for d in weights],
        weakest_dimension=weakest,
        what_would_make_go=what_if,
        sensitivity=sensitivity,
        versions=VersionInfo(
            engine=cfg.engine_version,
            rubrics=payload.rubrics_bundle_version,
            profile_weights=cfg.config_version,
            kb_collection=payload.kb_collection_version,
        ),
        missing_evidence=missing_evidence,
        summary_reason=summary_reason,
    )


def evaluate_challenge(
    payload: VerdictInput,
    objections: list[ChallengeObjection],
    config: VerdictConfig | None = None,
) -> ChallengeResult:
    """Apply M12-verified objections and recompute deterministic verdict."""
    cfg = config or load_verdict_config()
    updated_scores, accepted_cnt, discarded_cnt = apply_challenge_objections(
        payload.scores, objections, cfg
    )
    updated_input = payload.model_copy(update={"scores": updated_scores})
    updated_verdict = evaluate_verdict(updated_input, cfg)
    return ChallengeResult(
        accepted_count=accepted_cnt,
        discarded_count=discarded_cnt,
        objections=objections,
        updated_verdict=updated_verdict,
    )
