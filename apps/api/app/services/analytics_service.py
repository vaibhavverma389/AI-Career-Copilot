import uuid
from collections import Counter, defaultdict
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Application, Job, JobRequirement, Match, Resume
from app.schemas.analytics import (
    AnalyticsResponse,
    SkillMetricItem,
    StatusCountItem,
    TrendPointItem,
    UpcomingDeadlineItem,
)
from app.schemas.common import APPLICATION_STATUSES


async def compute_user_analytics(db: AsyncSession, user_id: uuid.UUID) -> AnalyticsResponse:
    # Applications
    apps_res = await db.execute(select(Application).where(Application.user_id == user_id))
    apps = list(apps_res.scalars().all())

    status_counts: Counter[str] = Counter(a.status for a in apps)
    total_apps = len(apps)
    pending_apps = sum(status_counts[s] for s in ("saved", "drafted", "applied", "assessment"))
    interviews = status_counts["interview"]
    offers = status_counts["offered"]
    rejections = status_counts["rejected"]

    # Average match score
    avg_res = await db.execute(select(func.avg(Match.overall_score)).where(Match.user_id == user_id))
    raw_avg = avg_res.scalar()
    avg_match = round(float(raw_avg), 1) if raw_avg is not None else None

    # Counts of jobs & resumes
    jobs_res = await db.execute(select(Job).where(Job.user_id == user_id))
    jobs = list(jobs_res.scalars().all())
    res_count_res = await db.execute(
        select(func.count()).select_from(Resume).where(Resume.user_id == user_id)
    )
    total_resumes = int(res_count_res.scalar() or 0)

    # Trends by ISO week (last 6 weeks including current)
    today = date.today()
    week_buckets: dict[str, dict[str, int]] = defaultdict(lambda: {"applications": 0, "interviews": 0})
    for wk in range(5, -1, -1):
        wk_start = today - timedelta(days=today.weekday() + 7 * wk)
        label = wk_start.strftime("%b %d")
        _ = week_buckets[label]

    for app in apps:
        ref_dt = (app.applied_at or app.created_at).date()
        wk_start = ref_dt - timedelta(days=ref_dt.weekday())
        label = wk_start.strftime("%b %d")
        if label in week_buckets:
            week_buckets[label]["applications"] += 1
            if app.status in ("interview", "offered"):
                week_buckets[label]["interviews"] += 1

    trends = [
        TrendPointItem(period=label, applications=vals["applications"], interviews=vals["interviews"])
        for label, vals in week_buckets.items()
    ]

    # Most requested skills across user's saved jobs
    reqs_res = await db.execute(
        select(JobRequirement.label).where(
            JobRequirement.user_id == user_id,
            JobRequirement.requirement_kind.in_(["required", "preferred"]),
        )
    )
    skill_freq = Counter(r[0] for r in reqs_res.all() if r[0])
    most_requested = [SkillMetricItem(skill=s, count=c) for s, c in skill_freq.most_common(10)]

    # Skill gaps from computed matches
    matches_res = await db.execute(select(Match.missing_skills).where(Match.user_id == user_id))
    gap_counter: Counter[str] = Counter()
    for (missing,) in matches_res.all():
        for skill in missing or []:
            gap_counter[skill] += 1
    skill_gaps = [SkillMetricItem(skill=s, count=c) for s, c in gap_counter.most_common(8)]

    # Upcoming deadlines (applications + jobs without applications)
    upcoming: list[UpcomingDeadlineItem] = []
    app_job_ids = {a.job_id for a in apps}
    for app in apps:
        if app.deadline_date and app.deadline_date >= today and app.status not in ("rejected", "withdrawn", "offered"):
            upcoming.append(
                UpcomingDeadlineItem(
                    id=str(app.id),
                    source="application",
                    company_name=app.company_name,
                    role_title=app.role_title,
                    deadline_date=app.deadline_date,
                    status=app.status,
                )
            )
    for job in jobs:
        if job.id not in app_job_ids and job.application_deadline and job.application_deadline >= today:
            upcoming.append(
                UpcomingDeadlineItem(
                    id=str(job.id),
                    source="job",
                    company_name=job.company_name,
                    role_title=job.title,
                    deadline_date=job.application_deadline,
                    status="saved_job",
                )
            )
    upcoming.sort(key=lambda x: x.deadline_date)

    return AnalyticsResponse(
        total_applications=total_apps,
        pending_applications=pending_apps,
        interviews=interviews,
        offers=offers,
        rejections=rejections,
        average_match_score=avg_match,
        total_jobs_saved=len(jobs),
        total_resumes=total_resumes,
        status_breakdown=[StatusCountItem(status=s, count=status_counts[s]) for s in APPLICATION_STATUSES],
        application_trends=trends,
        most_requested_skills=most_requested,
        skill_gaps=skill_gaps,
        upcoming_deadlines=upcoming[:8],
    )
