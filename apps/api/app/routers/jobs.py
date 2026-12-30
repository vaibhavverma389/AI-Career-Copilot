import math
import uuid

from fastapi import APIRouter, Depends, Query, status

from app.core.deps import AppSettings, CurrentUser, DbSession, enforce_general_rate_limit
from app.core.errors import AppError
from app.core.security import sanitize_plain_text, validate_safe_url
from app.models.entities import Job
from app.repositories.career_repo import CareerRepository
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.job import (
    JobCreateRequest,
    JobRequirementResponse,
    JobResponse,
    JobUpdateRequest,
)
from app.services.gemini_adapter import GeminiProviderAdapter
from app.services.job_service import JobService

router = APIRouter(prefix="/v1/jobs", tags=["Jobs"], dependencies=[Depends(enforce_general_rate_limit)])


def _serialize_job(job: Job, duplicate_warning: str | None = None) -> JobResponse:
    reqs = list(job.requirements or [])
    req_skills = [r.label for r in reqs if r.requirement_kind == "required"]
    pref_skills = [r.label for r in reqs if r.requirement_kind == "preferred"]
    elig = [r.label for r in reqs if r.requirement_kind == "eligibility"]
    meta = job.parsed_metadata or {}
    return JobResponse(
        id=job.id,
        company_name=job.company_name,
        title=job.title,
        official_url=job.official_url,
        raw_description=job.raw_description,
        content_hash=job.content_hash,
        location=job.location,
        work_mode=job.work_mode,
        experience_level=job.experience_level,
        compensation_text=job.compensation_text,
        compensation_min=job.compensation_min,
        compensation_max=job.compensation_max,
        application_deadline=job.application_deadline,
        graduation_eligibility=job.graduation_eligibility,
        application_method=job.application_method,
        verification_status=job.verification_status,
        is_bookmarked=job.is_bookmarked,
        is_demo=job.is_demo,
        prompt_injection_flags=list(job.prompt_injection_flags or []),
        model_version=job.model_version,
        required_skills=req_skills,
        preferred_skills=pref_skills,
        eligibility_constraints=elig,
        unknown_fields=list(meta.get("unknown_fields", [])),
        requirements=[
            JobRequirementResponse(
                id=r.id,
                requirement_kind=r.requirement_kind,
                skill_key=r.skill_key,
                label=r.label,
                category=r.category,
            )
            for r in reqs
        ],
        duplicate_warning=duplicate_warning,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


@router.post("", response_model=JobResponse, status_code=status.HTTP_201_CREATED)
async def create_job(
    payload: JobCreateRequest,
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
) -> JobResponse:
    repo = CareerRepository(db)
    profile = await repo.ensure_profile(user.id, user.email)
    svc = JobService(repo, GeminiProviderAdapter(settings), settings)
    job, dup_warning = await svc.create_job(
        profile=profile,
        raw_description=sanitize_plain_text(payload.raw_description, 60000),
        official_url=payload.official_url,
        company_name_override=payload.company_name,
        title_override=payload.title,
        deadline_override=payload.application_deadline,
        use_ai_extraction=payload.use_ai_extraction,
        allow_duplicate=payload.allow_duplicate,
    )
    return _serialize_job(job, duplicate_warning=dup_warning)


@router.get("", response_model=PaginatedResponse[JobResponse])
async def list_jobs(
    user: CurrentUser,
    db: DbSession,
    search: str | None = Query(default=None, max_length=120),
    work_mode: str | None = Query(default=None),
    bookmarked: bool | None = Query(default=None),
    sort_by: str = Query(default="created_at", pattern="^(created_at|company_name|title|application_deadline)$"),
    sort_dir: str = Query(default="desc", pattern="^(asc|desc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> PaginatedResponse[JobResponse]:
    repo = CareerRepository(db)
    items, total = await repo.list_jobs(
        user.id,
        search=search,
        work_mode=work_mode,
        bookmarked=bookmarked,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
    )
    return PaginatedResponse(
        items=[_serialize_job(j) for j in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)),
    )


@router.get("/{job_id}", response_model=JobResponse)
async def get_job(job_id: uuid.UUID, user: CurrentUser, db: DbSession) -> JobResponse:
    repo = CareerRepository(db)
    job = await repo.get_job(user.id, job_id)
    if job is None:
        raise AppError("not_found", "Job not found.", 404)
    return _serialize_job(job)


@router.patch("/{job_id}", response_model=JobResponse)
async def update_job(
    job_id: uuid.UUID,
    payload: JobUpdateRequest,
    user: CurrentUser,
    db: DbSession,
) -> JobResponse:
    repo = CareerRepository(db)
    job = await repo.get_job(user.id, job_id)
    if job is None:
        raise AppError("not_found", "Job not found.", 404)
    data = payload.model_dump(exclude_unset=True)
    if "official_url" in data:
        data["official_url"] = validate_safe_url(data["official_url"])
    for field, val in data.items():
        setattr(job, field, val)
    await db.commit()
    refreshed = await repo.get_job(user.id, job_id)
    assert refreshed is not None
    return _serialize_job(refreshed)


@router.post("/{job_id}/bookmark", response_model=JobResponse)
async def toggle_bookmark(job_id: uuid.UUID, user: CurrentUser, db: DbSession) -> JobResponse:
    repo = CareerRepository(db)
    job = await repo.get_job(user.id, job_id)
    if job is None:
        raise AppError("not_found", "Job not found.", 404)
    job.is_bookmarked = not job.is_bookmarked
    await db.commit()
    refreshed = await repo.get_job(user.id, job_id)
    assert refreshed is not None
    return _serialize_job(refreshed)


@router.delete("/{job_id}", response_model=MessageResponse)
async def delete_job(job_id: uuid.UUID, user: CurrentUser, db: DbSession) -> MessageResponse:
    repo = CareerRepository(db)
    job = await repo.get_job(user.id, job_id)
    if job is None:
        raise AppError("not_found", "Job not found.", 404)
    await db.delete(job)
    await db.commit()
    return MessageResponse(message="Job deleted successfully.")
