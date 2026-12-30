from datetime import date

from pydantic import BaseModel


class StatusCountItem(BaseModel):
    status: str
    count: int


class TrendPointItem(BaseModel):
    period: str
    applications: int
    interviews: int


class SkillMetricItem(BaseModel):
    skill: str
    count: int


class UpcomingDeadlineItem(BaseModel):
    id: str
    source: str  # application | job
    company_name: str
    role_title: str
    deadline_date: date
    status: str


class AnalyticsResponse(BaseModel):
    total_applications: int
    pending_applications: int
    interviews: int
    offers: int
    rejections: int
    average_match_score: float | None
    total_jobs_saved: int
    total_resumes: int
    status_breakdown: list[StatusCountItem]
    application_trends: list[TrendPointItem]
    most_requested_skills: list[SkillMetricItem]
    skill_gaps: list[SkillMetricItem]
    upcoming_deadlines: list[UpcomingDeadlineItem]
