import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field

from app.schemas.common import WorkMode


class ExtractedJobData(BaseModel):
    """Strict structured schema validated on every AI or fallback JD extraction."""

    company_name: str = "Unknown"
    title: str = "Unknown Role"
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    experience_level: str = "Unknown"
    location: str = "Unknown"
    work_mode: WorkMode = "unknown"
    compensation_text: str = "Unknown"
    compensation_min: int | None = None
    compensation_max: int | None = None
    application_deadline: str | None = None
    graduation_eligibility: str = "Unknown"
    application_method: str = "Unknown"
    eligibility_constraints: list[str] = Field(default_factory=list)
    unknown_fields: list[str] = Field(default_factory=list)


class JobRequirementResponse(BaseModel):
    id: uuid.UUID
    requirement_kind: str  # required | preferred | eligibility
    skill_key: str | None
    label: str
    category: str


class JobCreateRequest(BaseModel):
    raw_description: str = Field(min_length=30, max_length=60000)
    official_url: str | None = Field(default=None, max_length=1000)
    company_name: str | None = Field(default=None, max_length=200)
    title: str | None = Field(default=None, max_length=240)
    application_deadline: date | None = None
    use_ai_extraction: bool = True
    allow_duplicate: bool = False


class JobUpdateRequest(BaseModel):
    company_name: str | None = Field(default=None, max_length=200)
    title: str | None = Field(default=None, max_length=240)
    official_url: str | None = Field(default=None, max_length=1000)
    location: str | None = Field(default=None, max_length=200)
    work_mode: WorkMode | None = None
    experience_level: str | None = Field(default=None, max_length=120)
    compensation_text: str | None = Field(default=None, max_length=200)
    application_deadline: date | None = None
    graduation_eligibility: str | None = Field(default=None, max_length=240)
    application_method: str | None = Field(default=None, max_length=200)
    verification_status: str | None = None
    is_bookmarked: bool | None = None


class JobResponse(BaseModel):
    id: uuid.UUID
    company_name: str
    title: str
    official_url: str | None
    raw_description: str
    content_hash: str
    location: str
    work_mode: str
    experience_level: str
    compensation_text: str
    compensation_min: int | None
    compensation_max: int | None
    application_deadline: date | None
    graduation_eligibility: str
    application_method: str
    verification_status: str
    is_bookmarked: bool
    is_demo: bool
    prompt_injection_flags: list[str]
    model_version: str | None
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    eligibility_constraints: list[str] = Field(default_factory=list)
    unknown_fields: list[str] = Field(default_factory=list)
    requirements: list[JobRequirementResponse] = Field(default_factory=list)
    duplicate_warning: str | None = None
    created_at: datetime
    updated_at: datetime
