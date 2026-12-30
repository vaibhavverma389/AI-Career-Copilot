import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class EducationItem(BaseModel):
    institution: str = ""
    degree: str = ""
    field_of_study: str = ""
    graduation_year: int | None = None
    gpa: str | None = None
    verified: bool = False


class ExperienceItem(BaseModel):
    company: str = ""
    role: str = ""
    employment_type: str = "full_time"  # full_time | internship | part_time | contract
    start_date: str = ""
    end_date: str = ""
    location: str = ""
    bullets: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    verified: bool = False


class ProjectItem(BaseModel):
    name: str = ""
    summary: str = ""
    tech_stack: list[str] = Field(default_factory=list)
    bullets: list[str] = Field(default_factory=list)
    url: str | None = None
    metrics: list[str] = Field(default_factory=list)
    verified: bool = False


class CertificationItem(BaseModel):
    name: str = ""
    issuer: str = ""
    year: str | None = None
    verified: bool = False


class SkillCategoryGroup(BaseModel):
    category: str
    skills: list[str] = Field(default_factory=list)


class ExtractedResumeData(BaseModel):
    """Strict structured schema validated on every AI or fallback résumé extraction."""

    summary: str = ""
    technical_skills: list[str] = Field(default_factory=list)
    skill_categories: list[SkillCategoryGroup] = Field(default_factory=list)
    education: list[EducationItem] = Field(default_factory=list)
    work_experience: list[ExperienceItem] = Field(default_factory=list)
    internships: list[ExperienceItem] = Field(default_factory=list)
    projects: list[ProjectItem] = Field(default_factory=list)
    certifications: list[CertificationItem] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    verified_metrics: list[str] = Field(default_factory=list)


class ResumeQualityReport(BaseModel):
    overall_score: int = Field(ge=0, le=100)
    completeness_score: int = Field(ge=0, le=100)
    impact_score: int = Field(ge=0, le=100)
    formatting_score: int = Field(ge=0, le=100)
    missing_sections: list[str] = Field(default_factory=list)
    formatting_recommendations: list[str] = Field(default_factory=list)
    keyword_suggestions: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)


class EvidenceChunkResponse(BaseModel):
    id: uuid.UUID
    chunk_type: str
    title: str
    content: str
    extracted_skills: list[str]
    is_verified: bool
    embedding_model: str | None
    embedding_dim: int | None


class ResumeTextCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    raw_text: str = Field(min_length=30, max_length=60000)
    is_primary: bool = False
    use_ai_extraction: bool = True


class ResumeUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    raw_text: str | None = Field(default=None, min_length=20, max_length=60000)
    is_primary: bool | None = None
    parsed_data: ExtractedResumeData | None = None
    reanalyze: bool = False


class ResumeVerifyRequest(BaseModel):
    confirm_all: bool = True
    notes: str | None = Field(default=None, max_length=500)
    parsed_data: ExtractedResumeData | None = None


class ResumeVersionCreateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class ResumeResponse(BaseModel):
    id: uuid.UUID
    title: str
    version: int
    parent_resume_id: uuid.UUID | None
    is_primary: bool
    source_type: str
    original_filename: str | None
    raw_text: str
    parsed_data: ExtractedResumeData
    quality_report: ResumeQualityReport
    is_verified: bool
    verified_at: datetime | None
    prompt_injection_flags: list[str]
    model_version: str | None
    embedding_model: str | None
    embedding_dim: int | None
    chunks: list[EvidenceChunkResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ResumeSummaryResponse(BaseModel):
    id: uuid.UUID
    title: str
    version: int
    parent_resume_id: uuid.UUID | None
    is_primary: bool
    source_type: str
    original_filename: str | None
    is_verified: bool
    quality_score: int
    skill_count: int
    project_count: int
    chunk_count: int
    model_version: str | None
    created_at: datetime
    updated_at: datetime
    extra: dict[str, Any] = Field(default_factory=dict)
