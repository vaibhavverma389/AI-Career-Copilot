import contextlib
import uuid

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from fastapi.responses import Response
from pydantic import ValidationError

from app.core.deps import (
    AppSettings,
    CurrentUser,
    DbSession,
    StorageDep,
    enforce_general_rate_limit,
)
from app.core.errors import AppError
from app.core.security import sanitize_plain_text, validate_pdf_upload
from app.models.entities import Resume
from app.repositories.career_repo import CareerRepository
from app.schemas.common import MessageResponse
from app.schemas.resume import (
    EvidenceChunkResponse,
    ExtractedResumeData,
    ResumeQualityReport,
    ResumeResponse,
    ResumeSummaryResponse,
    ResumeTextCreateRequest,
    ResumeUpdateRequest,
    ResumeVerifyRequest,
    ResumeVersionCreateRequest,
)
from app.services.gemini_adapter import GeminiProviderAdapter
from app.services.pdf_service import extract_text_from_pdf, generate_resume_pdf
from app.services.resume_service import ResumeService

router = APIRouter(prefix="/v1/resumes", tags=["Resumes"], dependencies=[Depends(enforce_general_rate_limit)])


def _serialize_resume(resume: Resume) -> ResumeResponse:
    parsed = ExtractedResumeData.model_validate(resume.parsed_data or {})
    quality = ResumeQualityReport.model_validate(
        resume.quality_report
        or {"overall_score": 0, "completeness_score": 0, "impact_score": 0, "formatting_score": 0}
    )
    chunks = [
        EvidenceChunkResponse(
            id=c.id,
            chunk_type=c.chunk_type,
            title=c.title,
            content=c.content,
            extracted_skills=list(c.extracted_skills or []),
            is_verified=c.is_verified,
            embedding_model=c.embedding_model,
            embedding_dim=c.embedding_dim,
        )
        for c in (resume.chunks or [])
    ]
    return ResumeResponse(
        id=resume.id,
        title=resume.title,
        version=resume.version,
        parent_resume_id=resume.parent_resume_id,
        is_primary=resume.is_primary,
        source_type=resume.source_type,
        original_filename=resume.original_filename,
        raw_text=resume.raw_text,
        parsed_data=parsed,
        quality_report=quality,
        is_verified=resume.is_verified,
        verified_at=resume.verified_at,
        prompt_injection_flags=list(resume.prompt_injection_flags or []),
        model_version=resume.model_version,
        embedding_model=resume.embedding_model,
        embedding_dim=resume.embedding_dim,
        chunks=chunks,
        created_at=resume.created_at,
        updated_at=resume.updated_at,
    )


def _serialize_summary(resume: Resume) -> ResumeSummaryResponse:
    parsed = resume.parsed_data or {}
    quality = resume.quality_report or {}
    return ResumeSummaryResponse(
        id=resume.id,
        title=resume.title,
        version=resume.version,
        parent_resume_id=resume.parent_resume_id,
        is_primary=resume.is_primary,
        source_type=resume.source_type,
        original_filename=resume.original_filename,
        is_verified=resume.is_verified,
        quality_score=int(quality.get("overall_score", 0)),
        skill_count=len(parsed.get("technical_skills", [])),
        project_count=len(parsed.get("projects", [])),
        chunk_count=len(resume.chunks or []),
        model_version=resume.model_version,
        created_at=resume.created_at,
        updated_at=resume.updated_at,
    )


@router.get("", response_model=list[ResumeSummaryResponse])
async def list_resumes(user: CurrentUser, db: DbSession) -> list[ResumeSummaryResponse]:
    repo = CareerRepository(db)
    resumes = await repo.list_resumes(user.id)
    return [_serialize_summary(r) for r in resumes]


@router.post("", response_model=ResumeResponse, status_code=status.HTTP_201_CREATED)
async def create_resume(
    request: Request,
    user: CurrentUser,
    db: DbSession,
    storage: StorageDep,
    settings: AppSettings,
) -> ResumeResponse:
    """Create a résumé via JSON pasted text OR multipart/form-data PDF upload."""
    repo = CareerRepository(db)
    profile = await repo.ensure_profile(user.id, user.email)
    svc = ResumeService(repo, GeminiProviderAdapter(settings), settings)

    content_type = request.headers.get("content-type", "").lower()
    if "multipart/form-data" in content_type:
        form = await request.form()
        upload = form.get("file")
        title_val = str(form.get("title") or "Uploaded Résumé").strip()
        is_primary_val = str(form.get("is_primary") or "false").lower() == "true"
        use_ai_val = str(form.get("use_ai_extraction") or "true").lower() == "true"
        if upload is None or not hasattr(upload, "read"):
            raise AppError("missing_file", "PDF file field 'file' is required for multipart upload.", 400)
        file_bytes = await upload.read()  # type: ignore[union-attr]
        safe_name = validate_pdf_upload(getattr(upload, "filename", "resume.pdf"), file_bytes, settings.max_upload_bytes)
        raw_text = extract_text_from_pdf(file_bytes)
        storage_key = f"{user.id}/{uuid.uuid4().hex}_{safe_name}"
        await storage.put_object(storage_key, file_bytes, "application/pdf")
        resume = await svc.create_resume(
            profile=profile,
            title=title_val[:200],
            raw_text=raw_text,
            source_type="pdf",
            original_filename=safe_name,
            storage_key=storage_key,
            is_primary=is_primary_val,
            use_ai_extraction=use_ai_val,
        )
        return _serialize_resume(resume)

    try:
        body = await request.json()
        payload = ResumeTextCreateRequest.model_validate(body)
    except ValidationError as exc:
        raise AppError("validation_error", "Invalid résumé request payload.", 422, exc.errors()) from exc

    clean_text = sanitize_plain_text(payload.raw_text, max_length=60000)
    resume = await svc.create_resume(
        profile=profile,
        title=payload.title,
        raw_text=clean_text,
        source_type="text",
        is_primary=payload.is_primary,
        use_ai_extraction=payload.use_ai_extraction,
    )
    return _serialize_resume(resume)


@router.post("/upload", response_model=ResumeResponse, status_code=status.HTTP_201_CREATED)
async def upload_resume_pdf(
    user: CurrentUser,
    db: DbSession,
    storage: StorageDep,
    settings: AppSettings,
    file: UploadFile = File(...),
    title: str = Form("Uploaded Résumé"),
    is_primary: bool = Form(False),
    use_ai_extraction: bool = Form(True),
) -> ResumeResponse:
    """Explicit multipart PDF upload endpoint with magic-byte & size validation."""
    content = await file.read()
    safe_name = validate_pdf_upload(file.filename or "resume.pdf", content, settings.max_upload_bytes)
    raw_text = extract_text_from_pdf(content)
    storage_key = f"{user.id}/{uuid.uuid4().hex}_{safe_name}"
    await storage.put_object(storage_key, content, "application/pdf")

    repo = CareerRepository(db)
    profile = await repo.ensure_profile(user.id, user.email)
    svc = ResumeService(repo, GeminiProviderAdapter(settings), settings)
    resume = await svc.create_resume(
        profile=profile,
        title=sanitize_plain_text(title, 200) or "Uploaded Résumé",
        raw_text=raw_text,
        source_type="pdf",
        original_filename=safe_name,
        storage_key=storage_key,
        is_primary=is_primary,
        use_ai_extraction=use_ai_extraction,
    )
    return _serialize_resume(resume)


@router.get("/{resume_id}", response_model=ResumeResponse)
async def get_resume(resume_id: uuid.UUID, user: CurrentUser, db: DbSession) -> ResumeResponse:
    repo = CareerRepository(db)
    resume = await repo.get_resume(user.id, resume_id)
    if resume is None:
        raise AppError("not_found", "Résumé not found.", 404)
    return _serialize_resume(resume)


@router.patch("/{resume_id}", response_model=ResumeResponse)
async def update_resume(
    resume_id: uuid.UUID,
    payload: ResumeUpdateRequest,
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
) -> ResumeResponse:
    repo = CareerRepository(db)
    profile = await repo.ensure_profile(user.id, user.email)
    svc = ResumeService(repo, GeminiProviderAdapter(settings), settings)
    resume = await svc.update_resume(
        profile=profile,
        resume_id=resume_id,
        title=payload.title,
        raw_text=sanitize_plain_text(payload.raw_text, 60000) if payload.raw_text is not None else None,
        is_primary=payload.is_primary,
        parsed_data=payload.parsed_data,
        reanalyze=payload.reanalyze,
    )
    return _serialize_resume(resume)


@router.post("/{resume_id}/verify", response_model=ResumeResponse)
async def verify_resume(
    resume_id: uuid.UUID,
    payload: ResumeVerifyRequest,
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
) -> ResumeResponse:
    repo = CareerRepository(db)
    profile = await repo.ensure_profile(user.id, user.email)
    svc = ResumeService(repo, GeminiProviderAdapter(settings), settings)
    resume = await svc.verify_resume(
        profile=profile,
        resume_id=resume_id,
        confirm_all=payload.confirm_all,
        parsed_data=payload.parsed_data,
    )
    return _serialize_resume(resume)


@router.post("/{resume_id}/versions", response_model=ResumeResponse, status_code=status.HTTP_201_CREATED)
async def clone_resume_version(
    resume_id: uuid.UUID,
    payload: ResumeVersionCreateRequest,
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
) -> ResumeResponse:
    repo = CareerRepository(db)
    profile = await repo.ensure_profile(user.id, user.email)
    svc = ResumeService(repo, GeminiProviderAdapter(settings), settings)
    resume = await svc.create_version(
        profile=profile,
        source_resume_id=resume_id,
        title=payload.title,
    )
    return _serialize_resume(resume)


@router.get("/{resume_id}/download")
async def download_original_pdf(
    resume_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    storage: StorageDep,
) -> Response:
    repo = CareerRepository(db)
    resume = await repo.get_resume(user.id, resume_id)
    if resume is None:
        raise AppError("not_found", "Résumé not found.", 404)
    if not resume.storage_key:
        raise AppError("no_file", "This résumé was submitted as text and has no uploaded PDF file.", 404)
    data = await storage.get_object(resume.storage_key)
    filename = resume.original_filename or f"resume-{resume.id.hex[:8]}.pdf"
    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{resume_id}/export-pdf")
async def export_resume_pdf(
    resume_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    draft_id: uuid.UUID | None = Query(default=None),
) -> Response:
    repo = CareerRepository(db)
    profile = await repo.ensure_profile(user.id, user.email)
    resume = await repo.get_resume(user.id, resume_id)
    if resume is None:
        raise AppError("not_found", "Résumé not found.", 404)

    summary_override: str | None = None
    bullet_overrides: dict[str, str] = {}
    if draft_id is not None:
        draft = await repo.get_draft(user.id, draft_id)
        if draft is None:
            raise AppError("not_found", "Tailoring draft not found.", 404)
        payload = draft.structured_payload or {}
        for ch in payload.get("changes", []):
            if ch.get("status") == "accepted":
                if ch.get("section") == "summary":
                    summary_override = str(ch.get("suggested_text", ""))
                elif ch.get("original_text"):
                    bullet_overrides[str(ch["original_text"])] = str(ch.get("suggested_text", ""))

    parsed = ExtractedResumeData.model_validate(resume.parsed_data or {})
    links = [u for u in (profile.github_url, profile.linkedin_url, profile.portfolio_url) if u]
    pdf_bytes = generate_resume_pdf(
        full_name=profile.full_name,
        email=profile.email,
        headline=profile.headline,
        resume_data=parsed,
        summary_override=summary_override,
        accepted_bullet_overrides=bullet_overrides,
        links=links,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="tailored-resume-v{resume.version}.pdf"'},
    )


@router.delete("/{resume_id}", response_model=MessageResponse)
async def delete_resume(
    resume_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    storage: StorageDep,
) -> MessageResponse:
    repo = CareerRepository(db)
    resume = await repo.get_resume(user.id, resume_id)
    if resume is None:
        raise AppError("not_found", "Résumé not found.", 404)
    key = resume.storage_key
    await db.delete(resume)
    await db.commit()
    if key:
        with contextlib.suppress(Exception):
            await storage.delete_object(key)
    return MessageResponse(message="Résumé deleted successfully.")
