import uuid
from typing import Any

from sqlalchemy import asc, delete, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.entities import (
    AnalysisRun,
    Application,
    ApplicationEvent,
    Draft,
    EvidenceChunk,
    IdempotencyKey,
    Job,
    JobRequirement,
    Match,
    Profile,
    Resume,
    UserPreference,
)


class CareerRepository:
    """Data-access layer enforcing user_id scoping on every query."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    # --- Profile & Preferences ---
    async def get_profile(self, user_id: uuid.UUID) -> Profile | None:
        stmt = (
            select(Profile)
            .options(selectinload(Profile.preferences))
            .where(Profile.id == user_id)
            .execution_options(populate_existing=True)
        )
        res = await self.db.execute(stmt)
        return res.scalar_one_or_none()

    async def ensure_profile(self, user_id: uuid.UUID, email: str, full_name: str = "") -> Profile:
        profile = await self.get_profile(user_id)
        if profile is None:
            profile = Profile(id=user_id, email=email.lower(), full_name=full_name)
            self.db.add(profile)
            await self.db.flush()
            pref = UserPreference(user_id=user_id)
            self.db.add(pref)
            await self.db.commit()
            profile = await self.get_profile(user_id)
        elif profile.preferences is None:
            pref = UserPreference(user_id=user_id)
            self.db.add(pref)
            await self.db.commit()
            profile = await self.get_profile(user_id)
        assert profile is not None
        return profile

    async def delete_profile_and_data(self, user_id: uuid.UUID) -> list[str]:
        res_keys = await self.db.execute(
            select(Resume.storage_key).where(Resume.user_id == user_id, Resume.storage_key.is_not(None))
        )
        storage_keys = [row[0] for row in res_keys.all() if row[0]]
        await self.db.execute(delete(Profile).where(Profile.id == user_id))
        await self.db.commit()
        return storage_keys

    # --- Resumes ---
    async def list_resumes(self, user_id: uuid.UUID) -> list[Resume]:
        stmt = (
            select(Resume)
            .options(selectinload(Resume.chunks))
            .where(Resume.user_id == user_id)
            .order_by(desc(Resume.is_primary), desc(Resume.updated_at))
        )
        res = await self.db.execute(stmt)
        return list(res.scalars().all())

    async def get_resume(self, user_id: uuid.UUID, resume_id: uuid.UUID) -> Resume | None:
        stmt = (
            select(Resume)
            .options(selectinload(Resume.chunks))
            .where(Resume.id == resume_id, Resume.user_id == user_id)
            .execution_options(populate_existing=True)
        )
        res = await self.db.execute(stmt)
        return res.scalar_one_or_none()

    async def clear_primary_resumes(self, user_id: uuid.UUID) -> None:
        resumes = await self.list_resumes(user_id)
        for r in resumes:
            r.is_primary = False

    async def delete_resume_chunks(self, user_id: uuid.UUID, resume_id: uuid.UUID) -> None:
        await self.db.execute(
            delete(EvidenceChunk).where(EvidenceChunk.user_id == user_id, EvidenceChunk.resume_id == resume_id)
        )

    # --- Jobs ---
    async def find_duplicate_job(
        self,
        user_id: uuid.UUID,
        *,
        content_hash: str,
        official_url: str | None,
        company_name: str,
        title: str,
    ) -> Job | None:
        conds = [Job.content_hash == content_hash]
        if official_url:
            conds.append(Job.official_url == official_url)
        if company_name.lower() != "unknown" and title.lower() != "unknown role":
            conds.append(
                (func.lower(Job.company_name) == company_name.lower())
                & (func.lower(Job.title) == title.lower())
            )
        stmt = select(Job).where(Job.user_id == user_id, or_(*conds)).limit(1)
        res = await self.db.execute(stmt)
        return res.scalar_one_or_none()

    async def list_jobs(
        self,
        user_id: uuid.UUID,
        *,
        search: str | None = None,
        work_mode: str | None = None,
        bookmarked: bool | None = None,
        sort_by: str = "created_at",
        sort_dir: str = "desc",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Job], int]:
        base = select(Job).where(Job.user_id == user_id)
        if search:
            like = f"%{search.strip().lower()}%"
            base = base.where(
                or_(
                    func.lower(Job.company_name).like(like),
                    func.lower(Job.title).like(like),
                    func.lower(Job.location).like(like),
                    func.lower(Job.raw_description).like(like),
                )
            )
        if work_mode and work_mode != "all":
            base = base.where(Job.work_mode == work_mode)
        if bookmarked is not None:
            base = base.where(Job.is_bookmarked == bookmarked)

        total_res = await self.db.execute(select(func.count()).select_from(base.subquery()))
        total = int(total_res.scalar() or 0)

        sort_col_map = {
            "created_at": Job.created_at,
            "company_name": Job.company_name,
            "title": Job.title,
            "application_deadline": Job.application_deadline,
        }
        col = sort_col_map.get(sort_by, Job.created_at)
        order_expr = asc(col) if sort_dir == "asc" else desc(col)

        stmt = (
            base.options(selectinload(Job.requirements))
            .order_by(order_expr)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        res = await self.db.execute(stmt)
        return list(res.scalars().all()), total

    async def get_job(self, user_id: uuid.UUID, job_id: uuid.UUID) -> Job | None:
        stmt = (
            select(Job)
            .options(selectinload(Job.requirements))
            .where(Job.id == job_id, Job.user_id == user_id)
            .execution_options(populate_existing=True)
        )
        res = await self.db.execute(stmt)
        return res.scalar_one_or_none()

    # --- Matches ---
    async def list_matches(self, user_id: uuid.UUID, job_id: uuid.UUID | None = None) -> list[Match]:
        stmt = select(Match).where(Match.user_id == user_id)
        if job_id:
            stmt = stmt.where(Match.job_id == job_id)
        stmt = stmt.order_by(desc(Match.created_at))
        res = await self.db.execute(stmt)
        return list(res.scalars().all())

    async def get_match(self, user_id: uuid.UUID, match_id: uuid.UUID) -> Match | None:
        stmt = select(Match).where(Match.id == match_id, Match.user_id == user_id)
        res = await self.db.execute(stmt)
        return res.scalar_one_or_none()

    # --- Applications ---
    async def get_application_by_job(self, user_id: uuid.UUID, job_id: uuid.UUID) -> Application | None:
        stmt = select(Application).where(Application.user_id == user_id, Application.job_id == job_id)
        res = await self.db.execute(stmt)
        return res.scalar_one_or_none()

    async def get_application(self, user_id: uuid.UUID, app_id: uuid.UUID) -> Application | None:
        stmt = (
            select(Application)
            .options(selectinload(Application.events))
            .where(Application.id == app_id, Application.user_id == user_id)
            .execution_options(populate_existing=True)
        )
        res = await self.db.execute(stmt)
        return res.scalar_one_or_none()

    async def list_applications(
        self,
        user_id: uuid.UUID,
        *,
        status: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 100,
    ) -> tuple[list[Application], int]:
        base = select(Application).where(Application.user_id == user_id)
        if status and status != "all":
            base = base.where(Application.status == status)
        if search:
            like = f"%{search.strip().lower()}%"
            base = base.where(
                or_(
                    func.lower(Application.company_name).like(like),
                    func.lower(Application.role_title).like(like),
                    func.lower(Application.notes).like(like),
                )
            )
        total_res = await self.db.execute(select(func.count()).select_from(base.subquery()))
        total = int(total_res.scalar() or 0)
        stmt = (
            base.options(selectinload(Application.events))
            .order_by(desc(Application.updated_at))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        res = await self.db.execute(stmt)
        return list(res.scalars().all()), total

    # --- Drafts ---
    async def list_drafts(
        self,
        user_id: uuid.UUID,
        *,
        draft_type: str | None = None,
        job_id: uuid.UUID | None = None,
    ) -> list[Draft]:
        stmt = select(Draft).where(Draft.user_id == user_id)
        if draft_type:
            stmt = stmt.where(Draft.draft_type == draft_type)
        if job_id:
            stmt = stmt.where(Draft.job_id == job_id)
        stmt = stmt.order_by(desc(Draft.updated_at))
        res = await self.db.execute(stmt)
        return list(res.scalars().all())

    async def get_draft(self, user_id: uuid.UUID, draft_id: uuid.UUID) -> Draft | None:
        stmt = select(Draft).where(Draft.id == draft_id, Draft.user_id == user_id)
        res = await self.db.execute(stmt)
        return res.scalar_one_or_none()

    # --- Analysis Runs & Idempotency ---
    async def record_analysis_run(
        self,
        *,
        user_id: uuid.UUID,
        run_type: str,
        target_id: uuid.UUID | None,
        model_version: str,
        prompt_version: str = "v1.0.0",
        embedding_model: str | None = None,
        embedding_dim: int | None = None,
        scoring_rubric_version: str | None = None,
        status: str,
        latency_ms: float,
        error_summary: str | None = None,
        metadata_json: dict[str, Any] | None = None,
    ) -> AnalysisRun:
        run = AnalysisRun(
            user_id=user_id,
            run_type=run_type,
            target_id=target_id,
            model_version=model_version,
            prompt_version=prompt_version,
            embedding_model=embedding_model,
            embedding_dim=embedding_dim,
            scoring_rubric_version=scoring_rubric_version,
            status=status,
            latency_ms=latency_ms,
            error_summary=error_summary,
            metadata_json=metadata_json or {},
        )
        self.db.add(run)
        return run

    async def get_idempotency(
        self, user_id: uuid.UUID, key: str, endpoint: str
    ) -> IdempotencyKey | None:
        stmt = select(IdempotencyKey).where(
            IdempotencyKey.user_id == user_id,
            IdempotencyKey.idempotency_key == key,
            IdempotencyKey.endpoint == endpoint,
        )
        res = await self.db.execute(stmt)
        return res.scalar_one_or_none()

    async def save_idempotency(
        self, user_id: uuid.UUID, key: str, endpoint: str, status: int, body: dict[str, Any]
    ) -> None:
        rec = IdempotencyKey(
            user_id=user_id,
            idempotency_key=key,
            endpoint=endpoint,
            response_status=status,
            response_body=body,
        )
        self.db.add(rec)
        await self.db.flush()

    async def delete_job_requirements(self, user_id: uuid.UUID, job_id: uuid.UUID) -> None:
        await self.db.execute(
            delete(JobRequirement).where(JobRequirement.user_id == user_id, JobRequirement.job_id == job_id)
        )

    async def add_application_event(
        self, user_id: uuid.UUID, app_id: uuid.UUID, from_status: str | None, to_status: str, note: str
    ) -> ApplicationEvent:
        evt = ApplicationEvent(
            user_id=user_id,
            application_id=app_id,
            from_status=from_status,
            to_status=to_status,
            note=note,
        )
        self.db.add(evt)
        return evt
