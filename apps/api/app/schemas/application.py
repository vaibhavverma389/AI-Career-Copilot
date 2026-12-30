import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field

from app.schemas.common import ApplicationStatus


class ApplicationEventResponse(BaseModel):
    id: uuid.UUID
    from_status: str | None
    to_status: str
    note: str
    created_at: datetime


class ApplicationCreateRequest(BaseModel):
    job_id: uuid.UUID
    resume_id: uuid.UUID | None = None
    match_id: uuid.UUID | None = None
    status: ApplicationStatus = "saved"
    deadline_date: date | None = None
    follow_up_date: date | None = None
    notes: str = Field(default="", max_length=5000)


class ApplicationUpdateRequest(BaseModel):
    status: ApplicationStatus | None = None
    resume_id: uuid.UUID | None = None
    applied_at: datetime | None = None
    deadline_date: date | None = None
    follow_up_date: date | None = None
    notes: str | None = Field(default=None, max_length=5000)
    status_note: str | None = Field(default=None, max_length=1000)


class ApplicationResponse(BaseModel):
    id: uuid.UUID
    job_id: uuid.UUID
    resume_id: uuid.UUID | None
    match_id: uuid.UUID | None
    status: ApplicationStatus
    company_name: str
    role_title: str
    official_url: str | None
    applied_at: datetime | None
    deadline_date: date | None
    follow_up_date: date | None
    notes: str
    match_score: float | None = None
    events: list[ApplicationEventResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
