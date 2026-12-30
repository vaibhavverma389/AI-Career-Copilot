from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")

ApplicationStatus = Literal[
    "saved",
    "drafted",
    "applied",
    "assessment",
    "interview",
    "offered",
    "rejected",
    "withdrawn",
]

APPLICATION_STATUSES: tuple[str, ...] = (
    "saved",
    "drafted",
    "applied",
    "assessment",
    "interview",
    "offered",
    "rejected",
    "withdrawn",
)

WorkMode = Literal["remote", "hybrid", "onsite", "unknown"]
EligibilityStatus = Literal["pass", "fail", "unknown"]
DraftType = Literal[
    "tailored_resume",
    "cover_letter",
    "internship_email",
    "recruiter_message",
    "linkedin_outreach",
    "interview_followup",
    "hr_inquiry",
]
ApprovalStatus = Literal["pending_review", "approved", "rejected"]


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=1)


class MessageResponse(BaseModel):
    message: str
    data: dict[str, Any] | None = None
