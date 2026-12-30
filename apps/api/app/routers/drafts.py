import uuid

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import Response

from app.core.deps import (
    AppSettings,
    CurrentUser,
    DbSession,
    enforce_ai_rate_limit,
    enforce_general_rate_limit,
)
from app.core.errors import AppError
from app.models.entities import Draft
from app.repositories.career_repo import CareerRepository
from app.schemas.common import MessageResponse
from app.schemas.draft import DraftCreateRequest, DraftResponse, DraftUpdateRequest
from app.schemas.resume import ExtractedResumeData
from app.services.draft_service import DraftService
from app.services.gemini_adapter import GeminiProviderAdapter
from app.services.matching_service import MatchingService
from app.services.pdf_service import generate_resume_pdf

router = APIRouter(prefix="/v1/drafts", tags=["Tailoring & Drafts"], dependencies=[Depends(enforce_general_rate_limit)])


def _serialize_draft(draft: Draft) -> DraftResponse:
    return DraftResponse(
        id=draft.id,
        resume_id=draft.resume_id,
        job_id=draft.job_id,
        match_id=draft.match_id,
        draft_type=draft.draft_type,  # type: ignore[arg-type]
        title=draft.title,
        content=draft.content,
        structured_payload=dict(draft.structured_payload or {}),
        citations=list(draft.citations or []),
        approval_status=draft.approval_status,  # type: ignore[arg-type]
        approved_at=draft.approved_at,
        model_version=draft.model_version,
        used_fallback=draft.used_fallback,
        created_at=draft.created_at,
        updated_at=draft.updated_at,
    )


@router.post(
    "",
    response_model=DraftResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_ai_rate_limit)],
)
async def create_draft(
    payload: DraftCreateRequest,
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
) -> DraftResponse:
    repo = CareerRepository(db)
    profile = await repo.ensure_profile(user.id, user.email)
    ai = GeminiProviderAdapter(settings)
    svc = DraftService(repo, ai, MatchingService(repo, ai, settings))
    draft = await svc.create_draft(
        profile=profile,
        draft_type=payload.draft_type,
        resume_id=payload.resume_id,
        job_id=payload.job_id,
        match_id=payload.match_id,
        recipient_name=payload.recipient_name,
        custom_context=payload.custom_context,
        tone=payload.tone,
    )
    return _serialize_draft(draft)


@router.get("", response_model=list[DraftResponse])
async def list_drafts(
    user: CurrentUser,
    db: DbSession,
    draft_type: str | None = Query(default=None),
    job_id: uuid.UUID | None = Query(default=None),
) -> list[DraftResponse]:
    repo = CareerRepository(db)
    drafts = await repo.list_drafts(user.id, draft_type=draft_type, job_id=job_id)
    return [_serialize_draft(d) for d in drafts]


@router.get("/{draft_id}", response_model=DraftResponse)
async def get_draft(draft_id: uuid.UUID, user: CurrentUser, db: DbSession) -> DraftResponse:
    repo = CareerRepository(db)
    draft = await repo.get_draft(user.id, draft_id)
    if draft is None:
        raise AppError("not_found", "Draft not found.", 404)
    return _serialize_draft(draft)


@router.patch("/{draft_id}", response_model=DraftResponse)
async def update_draft(
    draft_id: uuid.UUID,
    payload: DraftUpdateRequest,
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
) -> DraftResponse:
    repo = CareerRepository(db)
    ai = GeminiProviderAdapter(settings)
    svc = DraftService(repo, ai, MatchingService(repo, ai, settings))
    draft = await svc.apply_updates(
        user_id=user.id,
        draft_id=draft_id,
        title=payload.title,
        content=payload.content,
        change_decisions=payload.change_decisions,
        approval_status=payload.approval_status,
    )
    return _serialize_draft(draft)


@router.post("/{draft_id}/approve", response_model=DraftResponse)
async def approve_draft(
    draft_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
) -> DraftResponse:
    repo = CareerRepository(db)
    ai = GeminiProviderAdapter(settings)
    svc = DraftService(repo, ai, MatchingService(repo, ai, settings))
    draft = await svc.apply_updates(
        user_id=user.id,
        draft_id=draft_id,
        approval_status="approved",
    )
    return _serialize_draft(draft)


@router.get("/{draft_id}/export")
async def export_draft(
    draft_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    format: str = Query(default="txt", pattern="^(txt|pdf)$"),
) -> Response:
    """Export requires explicit human approval first."""
    repo = CareerRepository(db)
    draft = await repo.get_draft(user.id, draft_id)
    if draft is None:
        raise AppError("not_found", "Draft not found.", 404)
    if draft.approval_status != "approved":
        raise AppError(
            "approval_required",
            "Human approval is required before exporting this draft. Review and click Approve first.",
            status_code=409,
        )

    if format == "pdf" and draft.draft_type == "tailored_resume" and draft.resume_id:
        profile = await repo.ensure_profile(user.id, user.email)
        resume = await repo.get_resume(user.id, draft.resume_id)
        if resume is None:
            raise AppError("not_found", "Linked résumé not found.", 404)
        summary_override: str | None = None
        bullet_overrides: dict[str, str] = {}
        for ch in (draft.structured_payload or {}).get("changes", []):
            if ch.get("status") == "accepted":
                if ch.get("section") == "summary":
                    summary_override = str(ch.get("suggested_text", ""))
                elif ch.get("original_text"):
                    bullet_overrides[str(ch["original_text"])] = str(ch.get("suggested_text", ""))
        parsed = ExtractedResumeData.model_validate(resume.parsed_data or {})
        pdf_bytes = generate_resume_pdf(
            full_name=profile.full_name,
            email=profile.email,
            headline=profile.headline,
            resume_data=parsed,
            summary_override=summary_override,
            accepted_bullet_overrides=bullet_overrides,
            links=[u for u in (profile.github_url, profile.linkedin_url, profile.portfolio_url) if u],
        )
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="approved-tailored-{draft.id.hex[:8]}.pdf"'},
        )

    return Response(
        content=draft.content.encode("utf-8"),
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{draft.draft_type}-{draft.id.hex[:8]}.txt"'},
    )


@router.delete("/{draft_id}", response_model=MessageResponse)
async def delete_draft(draft_id: uuid.UUID, user: CurrentUser, db: DbSession) -> MessageResponse:
    repo = CareerRepository(db)
    draft = await repo.get_draft(user.id, draft_id)
    if draft is None:
        raise AppError("not_found", "Draft not found.", 404)
    await db.delete(draft)
    await db.commit()
    return MessageResponse(message="Draft deleted successfully.")
