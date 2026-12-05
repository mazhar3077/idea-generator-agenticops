"""Repositories for M2 (Users, Profiles, Ideas, Verdicts, Runs, Approvals)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from schemas import (
    DIMENSION_NAMES,
    DimensionName,
    IdeaRecord,
    IdeaVersionRecord,
    RunStatus,
    StudentProfile,
    VerdictResult,
)
from services.profile_cache.src.models import (
    ApprovalRow,
    DimensionScoreRow,
    IdeaRow,
    IdeaVersionRow,
    ProfileRow,
    TraceIndexRow,
    UserRow,
    VerdictRow,
)


def _utc_now() -> datetime:
    return datetime.now(UTC)


class UserProfileRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_user_by_email(self, email: str) -> UserRow | None:
        return self.db.scalar(select(UserRow).where(UserRow.email == email))

    def get_user_by_id(self, user_id: str) -> UserRow | None:
        return self.db.get(UserRow, user_id)

    def create_user(self, email: str, password_hash: str, full_name: str = "") -> UserRow:
        uid = f"u_{uuid.uuid4().hex[:10]}"
        user = UserRow(id=uid, email=email, password_hash=password_hash, full_name=full_name)
        profile = ProfileRow(user_id=uid)
        self.db.add(user)
        self.db.add(profile)
        self.db.commit()
        self.db.refresh(user)
        return user

    def get_profile(self, user_id: str) -> StudentProfile | None:
        row = self.db.get(ProfileRow, user_id)
        if row is None:
            return None
        return StudentProfile(
            user_id=row.user_id,
            skills=list(row.skills or []),
            hours_per_week=row.hours_per_week,
            weeks_available=row.weeks_available,
            team_size=row.team_size,
            compute=row.compute,  # type: ignore[arg-type]
            goal=row.goal,  # type: ignore[arg-type]
            interests=list(row.interests or []),
            preferred_niche=row.preferred_niche,
            profile_version=row.profile_version,
        )

    def upsert_profile(self, profile: StudentProfile) -> StudentProfile:
        row = self.db.get(ProfileRow, profile.user_id)
        if row is None:
            row = ProfileRow(
                user_id=profile.user_id,
                skills=profile.skills,
                hours_per_week=profile.hours_per_week,
                weeks_available=profile.weeks_available,
                team_size=profile.team_size,
                compute=profile.compute,
                goal=profile.goal,
                interests=profile.interests,
                preferred_niche=profile.preferred_niche,
                profile_version=1,
            )
            self.db.add(row)
        else:
            row.skills = profile.skills
            row.hours_per_week = profile.hours_per_week
            row.weeks_available = profile.weeks_available
            row.team_size = profile.team_size
            row.compute = profile.compute
            row.goal = profile.goal
            row.interests = profile.interests
            row.preferred_niche = profile.preferred_niche
            row.profile_version += 1
            row.updated_at = _utc_now()
        self.db.commit()
        saved = self.get_profile(profile.user_id)
        assert saved is not None
        return saved


class IdeaRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def save_idea_version_and_verdict(
        self,
        user_id: str,
        title: str,
        description: str,
        source: str,
        verdict: VerdictResult,
        target_user: str = "",
        estimated_effort_hours: float = 60.0,
    ) -> IdeaVersionRecord:
        idea = self.db.get(IdeaRow, verdict.idea_id)
        if idea is None:
            idea = IdeaRow(
                id=verdict.idea_id,
                user_id=user_id,
                title=title,
                source=source,
                latest_version=verdict.version,
            )
            self.db.add(idea)
        else:
            idea.latest_version = max(idea.latest_version, verdict.version)
            idea.title = title

        version_pk = f"{verdict.idea_id}_v{verdict.version}"
        ver_row = IdeaVersionRow(
            id=version_pk,
            idea_id=verdict.idea_id,
            version=verdict.version,
            title=title,
            text=description,
            target_user=target_user,
            estimated_effort_hours=estimated_effort_hours,
        )
        self.db.merge(ver_row)

        verdict_pk = f"{version_pk}_{verdict.run_id}"
        v_row = VerdictRow(
            id=verdict_pk,
            version_id=version_pk,
            idea_id=verdict.idea_id,
            version=verdict.version,
            run_id=verdict.run_id,
            verdict=verdict.verdict,
            stability=verdict.stability,
            score=verdict.score,
            confidence=verdict.confidence,
            payload=verdict.model_dump(),
        )
        self.db.merge(v_row)

        for dim_score in verdict.scores:
            ds_row = DimensionScoreRow(
                id=f"{verdict_pk}_{dim_score.dimension}",
                verdict_id=verdict_pk,
                dimension=dim_score.dimension,
                score=dim_score.score,
                confidence=dim_score.confidence,
                evidence_ids=dim_score.evidence_ids,
                reason=dim_score.reason,
            )
            self.db.merge(ds_row)

        self.db.commit()
        return IdeaVersionRecord(
            idea_id=verdict.idea_id,
            version=verdict.version,
            title=title,
            description=description,
            created_at=ver_row.created_at.isoformat() if ver_row.created_at else _utc_now().isoformat(),
            verdict=verdict,
        )

    def list_ideas(self, user_id: str) -> list[IdeaRecord]:
        ideas = list(
            self.db.scalars(
                select(IdeaRow).where(IdeaRow.user_id == user_id).order_by(IdeaRow.created_at.desc())
            )
        )
        results: list[IdeaRecord] = []
        for idea in ideas:
            latest_ver = self.db.scalar(
                select(VerdictRow)
                .where(VerdictRow.idea_id == idea.id, VerdictRow.version == idea.latest_version)
                .order_by(VerdictRow.created_at.desc())
            )
            verdict_obj = VerdictResult(**latest_ver.payload) if latest_ver else None
            results.append(
                IdeaRecord(
                    idea_id=idea.id,
                    user_id=idea.user_id,
                    title=idea.title,
                    source=idea.source,  # type: ignore[arg-type]
                    latest_version=idea.latest_version,
                    created_at=idea.created_at.isoformat(),
                    verdict=verdict_obj,
                )
            )
        return results

    def get_idea_versions(self, idea_id: str) -> list[IdeaVersionRecord]:
        versions = list(
            self.db.scalars(
                select(IdeaVersionRow)
                .where(IdeaVersionRow.idea_id == idea_id)
                .order_by(IdeaVersionRow.version.asc())
            )
        )
        out: list[IdeaVersionRecord] = []
        for ver in versions:
            v_row = self.db.scalar(
                select(VerdictRow)
                .where(VerdictRow.version_id == ver.id)
                .order_by(VerdictRow.created_at.desc())
            )
            out.append(
                IdeaVersionRecord(
                    idea_id=ver.idea_id,
                    version=ver.version,
                    title=ver.title,
                    description=ver.text,
                    created_at=ver.created_at.isoformat(),
                    verdict=VerdictResult(**v_row.payload) if v_row else None,
                )
            )
        return out

    def get_idea_record(self, idea_id: str) -> IdeaRecord | None:
        idea = self.db.get(IdeaRow, idea_id)
        if idea is None:
            return None
        latest_ver = self.db.scalar(
            select(VerdictRow)
            .where(VerdictRow.idea_id == idea.id, VerdictRow.version == idea.latest_version)
            .order_by(VerdictRow.created_at.desc())
        )
        return IdeaRecord(
            idea_id=idea.id,
            user_id=idea.user_id,
            title=idea.title,
            source=idea.source,  # type: ignore[arg-type]
            latest_version=idea.latest_version,
            created_at=idea.created_at.isoformat(),
            verdict=VerdictResult(**latest_ver.payload) if latest_ver else None,
        )


class RunRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def save_run(self, run: RunStatus) -> RunStatus:
        row = TraceIndexRow(
            run_id=run.run_id,
            user_id=run.user_id,
            workflow=run.workflow,
            status=run.status,
            cost_usd=run.total_cost_usd,
            latency_ms=sum(t.latency_ms for t in run.traces),
            payload=run.model_dump(),
            updated_at=_utc_now(),
        )
        self.db.merge(row)
        self.db.commit()
        return run

    def get_run(self, run_id: str) -> RunStatus | None:
        row = self.db.get(TraceIndexRow, run_id)
        if row is None or not row.payload:
            return None
        return RunStatus(**row.payload)

    def list_runs(self, user_id: str) -> list[RunStatus]:
        rows = list(
            self.db.scalars(
                select(TraceIndexRow)
                .where(TraceIndexRow.user_id == user_id)
                .order_by(TraceIndexRow.updated_at.desc())
            )
        )
        return [RunStatus(**r.payload) for r in rows if r.payload]

    def record_approval(self, run_id: str, action: str, decision: str, reason: str = "") -> None:
        row = ApprovalRow(
            id=f"apr_{uuid.uuid4().hex[:10]}",
            run_id=run_id,
            action=action,
            decision=decision,
            reason=reason,
        )
        self.db.add(row)
        self.db.commit()

    def count_approvals(self) -> int:
        return len(list(self.db.scalars(select(ApprovalRow))))

    def compute_dimension_deltas(
        self, left: IdeaRecord, right: IdeaRecord
    ) -> tuple[dict[DimensionName, float], float]:
        if left.verdict is None or right.verdict is None:
            return {d: 0.0 for d in DIMENSION_NAMES}, 0.0
        l_map = {s.dimension: s.score for s in left.verdict.scores}
        r_map = {s.dimension: s.score for s in right.verdict.scores}
        deltas = {d: round(l_map[d] - r_map[d], 2) for d in DIMENSION_NAMES}
        return deltas, round(left.verdict.score - right.verdict.score, 2)
