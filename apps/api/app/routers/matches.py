import uuid

from fastapi import APIRouter, Depends, Query, status

from app.core.deps import (
    AppSettings,
    CurrentUser,
    DbSession,
    enforce_ai_rate_limit,
    enforce_general_rate_limit,
)
from app.core.errors import AppError
from app.models.entities import Match
from app.repositories.career_repo import CareerRepository
from app.schemas.match import (
    EligibilityCheck,
    EvidenceCitation,
    LearningRecommendation,
    MatchCreateRequest,
    MatchResponse,
    RelevantProjectMatch,
)
from app.services.gemini_adapter import GeminiProviderAdapter
from app.services.matching_service import MatchingService

router = APIRouter(prefix="/v1/matches", tags=["Matching"], dependencies=[Depends(enforce_general_rate_limit)])


def _serialize_match(match: Match, *, resume_title: str = "", job_title: str = "", company_name: str = "") -> MatchResponse:
    return MatchResponse(
        id=match.id,
        resume_id=match.resume_id,
        job_id=match.job_id,
        resume_title=resume_title,
        job_title=job_title,
        company_name=company_name,
        overall_score=round(match.overall_score, 1),
        required_skills_score=round(match.required_skills_score, 1),
        project_relevance_score=round(match.project_relevance_score, 1),
        preferred_skills_score=round(match.preferred_skills_score, 1),
        eligibility_status=match.eligibility_status,  # type: ignore[arg-type]
        eligibility_checks=[EligibilityCheck.model_validate(c) for c in (match.eligibility_checks or [])],
        matched_skills=list(match.matched_skills or []),
        missing_skills=list(match.missing_skills or []),
        relevant_projects=[RelevantProjectMatch.model_validate(p) for p in (match.relevant_projects or [])],
        evidence_citations=[EvidenceCitation.model_validate(c) for c in (match.evidence_citations or [])],
        learning_recommendations=[LearningRecommendation.model_validate(r) for r in (match.learning_recommendations or [])],
        scoring_rubric_version=match.scoring_rubric_version,
        model_version=match.model_version,
        embedding_model=match.embedding_model,
        embedding_dim=match.embedding_dim,
        used_fallback=match.used_fallback,
        created_at=match.created_at,
    )


@router.post(
    "",
    response_model=MatchResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_ai_rate_limit)],
)
async def create_match(
    payload: MatchCreateRequest,
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
) -> MatchResponse:
    repo = CareerRepository(db)
    profile = await repo.ensure_profile(user.id, user.email)
    svc = MatchingService(repo, GeminiProviderAdapter(settings), settings)
    match = await svc.compute_match(profile=profile, resume_id=payload.resume_id, job_id=payload.job_id)
    resume = await repo.get_resume(user.id, match.resume_id)
    job = await repo.get_job(user.id, match.job_id)
    return _serialize_match(
        match,
        resume_title=resume.title if resume else "",
        job_title=job.title if job else "",
        company_name=job.company_name if job else "",
    )


@router.get("", response_model=list[MatchResponse])
async def list_matches(
    user: CurrentUser,
    db: DbSession,
    job_id: uuid.UUID | None = Query(default=None),
) -> list[MatchResponse]:
    repo = CareerRepository(db)
    matches = await repo.list_matches(user.id, job_id=job_id)
    resumes = {r.id: r.title for r in await repo.list_resumes(user.id)}
    jobs_list, _ = await repo.list_jobs(user.id, page=1, page_size=200)
    jobs_map = {j.id: (j.title, j.company_name) for j in jobs_list}
    return [
        _serialize_match(
            m,
            resume_title=resumes.get(m.resume_id, ""),
            job_title=jobs_map.get(m.job_id, ("", ""))[0],
            company_name=jobs_map.get(m.job_id, ("", ""))[1],
        )
        for m in matches
    ]


@router.get("/{match_id}", response_model=MatchResponse)
async def get_match(match_id: uuid.UUID, user: CurrentUser, db: DbSession) -> MatchResponse:
    repo = CareerRepository(db)
    match = await repo.get_match(user.id, match_id)
    if match is None:
        raise AppError("not_found", "Match record not found.", 404)
    resume = await repo.get_resume(user.id, match.resume_id)
    job = await repo.get_job(user.id, match.job_id)
    return _serialize_match(
        match,
        resume_title=resume.title if resume else "",
        job_title=job.title if job else "",
        company_name=job.company_name if job else "",
    )
