import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.common import ApprovalStatus, DraftType


class TailoringChangeItem(BaseModel):
    id: str
    section: Literal["summary", "project", "experience", "keywords"]
    target_name: str = ""
    original_text: str
    suggested_text: str
    rationale: str
    evidence_chunk_ids: list[str] = Field(default_factory=list)
    evidence_excerpt: str = ""
    status: Literal["pending", "accepted", "rejected"] = "pending"


class TailoringPayload(BaseModel):
    selected_projects: list[str] = Field(default_factory=list)
    keyword_recommendations: list[str] = Field(default_factory=list)
    summary_suggestion: str = ""
    changes: list[TailoringChangeItem] = Field(default_factory=list)
    fact_check_passed: bool = True
    fact_check_warnings: list[str] = Field(default_factory=list)


class DraftCreateRequest(BaseModel):
    draft_type: DraftType
    resume_id: uuid.UUID
    job_id: uuid.UUID
    match_id: uuid.UUID | None = None
    recipient_name: str | None = Field(default=None, max_length=120)
    custom_context: str | None = Field(default=None, max_length=1500)
    tone: Literal["professional", "concise", "enthusiastic"] = "professional"


class DraftDecisionPatch(BaseModel):
    change_id: str
    status: Literal["accepted", "rejected", "pending"]


class DraftUpdateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=240)
    content: str | None = Field(default=None, max_length=30000)
    change_decisions: list[DraftDecisionPatch] | None = None
    approval_status: ApprovalStatus | None = None


class DraftResponse(BaseModel):
    id: uuid.UUID
    resume_id: uuid.UUID | None
    job_id: uuid.UUID | None
    match_id: uuid.UUID | None
    draft_type: DraftType
    title: str
    content: str
    structured_payload: dict[str, Any]
    citations: list[dict[str, Any]]
    approval_status: ApprovalStatus
    approved_at: datetime | None
    model_version: str
    used_fallback: bool
    human_review_notice: str = (
        "Human approval is required before exporting or sending. AI Career Copilot never sends emails or applies automatically."
    )
    created_at: datetime
    updated_at: datetime
