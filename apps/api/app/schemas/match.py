import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import EligibilityStatus


class EligibilityCheck(BaseModel):
    criterion: str
    status: EligibilityStatus
    reason: str
    expected: str = "Unknown"
    candidate_value: str = "Unknown"


class RelevantProjectMatch(BaseModel):
    chunk_id: str
    project_name: str
    similarity: float = Field(ge=0.0, le=1.0)
    matched_skills: list[str] = Field(default_factory=list)
    excerpt: str


class EvidenceCitation(BaseModel):
    requirement: str
    requirement_kind: str
    chunk_id: str | None = None
    chunk_title: str = ""
    chunk_type: str = ""
    excerpt: str = ""
    match_method: str  # exact | normalized | semantic | none
    similarity: float = Field(ge=0.0, le=1.0)


class LearningRecommendation(BaseModel):
    skill: str
    priority: str  # high | medium
    rationale: str
    suggested_action: str


class MatchCreateRequest(BaseModel):
    resume_id: uuid.UUID
    job_id: uuid.UUID


class MatchResponse(BaseModel):
    id: uuid.UUID
    resume_id: uuid.UUID
    job_id: uuid.UUID
    resume_title: str = ""
    job_title: str = ""
    company_name: str = ""
    overall_score: float = Field(ge=0.0, le=100.0)
    required_skills_score: float = Field(ge=0.0, le=100.0)
    project_relevance_score: float = Field(ge=0.0, le=100.0)
    preferred_skills_score: float = Field(ge=0.0, le=100.0)
    score_disclaimer: str = (
        "This score measures skill, keyword, and project evidence alignment (50/30/20 rubric). "
        "It is NOT a probability of being hired."
    )
    eligibility_status: EligibilityStatus
    eligibility_checks: list[EligibilityCheck]
    matched_skills: list[str]
    missing_skills: list[str]
    relevant_projects: list[RelevantProjectMatch]
    evidence_citations: list[EvidenceCitation]
    learning_recommendations: list[LearningRecommendation]
    scoring_rubric_version: str
    model_version: str
    embedding_model: str
    embedding_dim: int
    used_fallback: bool
    created_at: datetime
