import math
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Header, Query, status
from fastapi.responses import JSONResponse

from app.core.deps import CurrentUser, DbSession, enforce_general_rate_limit
from app.core.errors import AppError
from app.models.entities import Application
from app.repositories.career_repo import CareerRepository
from app.schemas.application import (
    ApplicationCreateRequest,
    ApplicationEventResponse,
    ApplicationResponse,
    ApplicationUpdateRequest,
)
from app.schemas.common import MessageResponse, PaginatedResponse

router = APIRouter(
    prefix="/v1/applications",
    tags=["Applications"],
    dependencies=[Depends(enforce_general_rate_limit)],
)


def _serialize_app(app: Application, match_score: float | None = None) -> ApplicationResponse:
    return ApplicationResponse(
        id=app.id,
        job_id=app.job_id,
        resume_id=app.resume_id,
        match_id=app.match_id,
        status=app.status,  # type: ignore[arg-type]
        company_name=app.company_name,
        role_title=app.role_title,
        official_url=app.official_url,
        applied_at=app.applied_at,
        deadline_date=app.deadline_date,
        follow_up_date=app.follow_up_date,
        notes=app.notes,
        match_score=match_score,
        events=[
            ApplicationEventResponse(
                id=e.id,
                from_status=e.from_status,
                to_status=e.to_status,
                note=e.note,
                created_at=e.created_at,
            )
            for e in (app.events or [])
        ],
        created_at=app.created_at,
        updated_at=app.updated_at,
    )


@router.post("", response_model=ApplicationResponse, status_code=status.HTTP_201_CREATED)
async def create_application(
    payload: ApplicationCreateRequest,
    user: CurrentUser,
    db: DbSession,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> ApplicationResponse | JSONResponse:
    repo = CareerRepository(db)
    await repo.ensure_profile(user.id, user.email)

    if idempotency_key:
        cached = await repo.get_idempotency(user.id, idempotency_key[:128], "POST /v1/applications")
        if cached is not None:
            return JSONResponse(status_code=cached.response_status, content=cached.response_body)

    job = await repo.get_job(user.id, payload.job_id)
    if job is None:
        raise AppError("not_found", "Referenced job not found.", 404)

    existing = await repo.get_application_by_job(user.id, payload.job_id)
    if existing is not None:
        raise AppError(
            "duplicate_application",
            "An application for this job already exists in your tracker.",
            status_code=409,
            details={"application_id": str(existing.id)},
        )

    if payload.resume_id:
        res = await repo.get_resume(user.id, payload.resume_id)
        if res is None:
            raise AppError("not_found", "Referenced résumé not found.", 404)

    match_score: float | None = None
    if payload.match_id:
        m = await repo.get_match(user.id, payload.match_id)
        if m is None:
            raise AppError("not_found", "Referenced match not found.", 404)
        match_score = round(m.overall_score, 1)

    app_record = Application(
        user_id=user.id,
        job_id=job.id,
        resume_id=payload.resume_id,
        match_id=payload.match_id,
        status=payload.status,
        company_name=job.company_name,
        role_title=job.title,
        official_url=job.official_url,
        applied_at=datetime.now(UTC) if payload.status in ("applied", "assessment", "interview", "offered") else None,
        deadline_date=payload.deadline_date or job.application_deadline,
        follow_up_date=payload.follow_up_date,
        notes=payload.notes,
    )
    db.add(app_record)
    await db.flush()
    await repo.add_application_event(
        user.id,
        app_record.id,
        None,
        payload.status,
        payload.notes or f"Added to tracker with status '{payload.status}'.",
    )

    loaded = await repo.get_application(user.id, app_record.id)
    assert loaded is not None
    serialized = _serialize_app(loaded, match_score=match_score)
    if idempotency_key:
        await repo.save_idempotency(
            user.id,
            idempotency_key[:128],
            "POST /v1/applications",
            status.HTTP_201_CREATED,
            serialized.model_dump(mode="json"),
        )
    await db.commit()
    return serialized


@router.get("", response_model=PaginatedResponse[ApplicationResponse])
async def list_applications(
    user: CurrentUser,
    db: DbSession,
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=200),
) -> PaginatedResponse[ApplicationResponse]:
    repo = CareerRepository(db)
    items, total = await repo.list_applications(
        user.id, status=status_filter, search=search, page=page, page_size=page_size
    )
    matches = {m.id: round(m.overall_score, 1) for m in await repo.list_matches(user.id)}
    return PaginatedResponse(
        items=[_serialize_app(a, match_score=matches.get(a.match_id) if a.match_id else None) for a in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)),
    )


@router.get("/{app_id}", response_model=ApplicationResponse)
async def get_application(app_id: uuid.UUID, user: CurrentUser, db: DbSession) -> ApplicationResponse:
    repo = CareerRepository(db)
    app_record = await repo.get_application(user.id, app_id)
    if app_record is None:
        raise AppError("not_found", "Application not found.", 404)
    score: float | None = None
    if app_record.match_id:
        m = await repo.get_match(user.id, app_record.match_id)
        score = round(m.overall_score, 1) if m else None
    return _serialize_app(app_record, match_score=score)


@router.patch("/{app_id}", response_model=ApplicationResponse)
async def update_application(
    app_id: uuid.UUID,
    payload: ApplicationUpdateRequest,
    user: CurrentUser,
    db: DbSession,
) -> ApplicationResponse:
    repo = CareerRepository(db)
    app_record = await repo.get_application(user.id, app_id)
    if app_record is None:
        raise AppError("not_found", "Application not found.", 404)

    prev_status = app_record.status
    data = payload.model_dump(exclude_unset=True)
    status_note = data.pop("status_note", None)

    for field, val in data.items():
        setattr(app_record, field, val)

    if payload.status and payload.status != prev_status:
        if payload.status == "applied" and app_record.applied_at is None:
            app_record.applied_at = datetime.now(UTC)
        await repo.add_application_event(
            user.id,
            app_record.id,
            prev_status,
            payload.status,
            status_note or f"Status moved from '{prev_status}' to '{payload.status}'.",
        )
    elif status_note:
        await repo.add_application_event(
            user.id, app_record.id, prev_status, app_record.status, status_note
        )

    await db.commit()
    refreshed = await repo.get_application(user.id, app_id)
    assert refreshed is not None
    score: float | None = None
    if refreshed.match_id:
        m = await repo.get_match(user.id, refreshed.match_id)
        score = round(m.overall_score, 1) if m else None
    return _serialize_app(refreshed, match_score=score)


@router.delete("/{app_id}", response_model=MessageResponse)
async def delete_application(app_id: uuid.UUID, user: CurrentUser, db: DbSession) -> MessageResponse:
    repo = CareerRepository(db)
    app_record = await repo.get_application(user.id, app_id)
    if app_record is None:
        raise AppError("not_found", "Application not found.", 404)
    await db.delete(app_record)
    await db.commit()
    return MessageResponse(message="Application deleted successfully.")
