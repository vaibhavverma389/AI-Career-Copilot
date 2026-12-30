"""
Synthetic demo data seeder — clearly labeled synthetic records for local
development, UI previews, and evaluation. Never runs in production.
"""

from datetime import UTC, date, datetime, timedelta

from app.core.config import Settings
from app.models.entities import Application, ApplicationEvent, Profile
from app.repositories.career_repo import CareerRepository
from app.services.gemini_adapter import GeminiProviderAdapter
from app.services.job_service import JobService
from app.services.matching_service import MatchingService
from app.services.resume_service import ResumeService

SYNTHETIC_RESUME_TEXT = """Alex Morgan (Synthetic Demo Profile)
Computer Science Undergraduate | Backend & Full-Stack Engineering

Summary
Final-year Computer Science student focused on reliable backend APIs, PostgreSQL data modeling, and TypeScript web applications. Interested in SDE internships and new-grad software engineering roles.

Technical Skills
Python, TypeScript, JavaScript, SQL, FastAPI, Next.js, React, PostgreSQL, Docker, Git, GitHub Actions, Pytest, REST API, Tailwind CSS, Redis, OAuth/JWT

Education
B.Tech in Computer Science & Engineering | State Institute of Technology | 2027 | GPA: 8.6/10

Internships
Software Engineering Intern | Northstar Cloud Labs | May 2026 - Aug 2026
• Built asynchronous FastAPI endpoints for job ingestion and cut median query latency by 38% via PostgreSQL composite indexing.
• Added 42 automated pytest integration tests running inside GitHub Actions CI pipelines.

Projects
PulseBoard Analytics | FastAPI, Next.js, PostgreSQL, Docker
• Designed a multi-tenant issue analytics service with JWT auth and strict row-level filtering handling 1,200 requests/min in local load testing.
• Implemented caching with Redis reducing repeated dashboard aggregation calls by 55%.

DocuFind Semantic Index | Python, SQL, Embeddings, RAG
• Built a document chunking and cosine-similarity search pipeline to answer technical documentation queries with inline source citations.

Certifications
Docker Foundations Professional Certificate

Achievements
• Finalist among 180 teams at Campus Systems Hackathon 2026
"""

SYNTHETIC_JOBS: list[dict[str, str | int]] = [
    {
        "company_name": "Meridian Systems [DEMO]",
        "title": "Software Engineer Intern — Backend Platform",
        "official_url": "https://careers.example.test/meridian/backend-intern",
        "deadline_offset_days": 18,
        "raw_description": """Company: Meridian Systems [DEMO]
Role: Software Engineer Intern — Backend Platform
Location: Bengaluru / Remote
Work Mode: Hybrid
Compensation: ₹60,000 - ₹75,000 / month (synthetic)
Graduation Eligibility: Graduating in 2026 or 2027
Application Method: Apply via company careers portal

Requirements:
- Strong proficiency in Python, SQL, and REST API design
- Experience with FastAPI or Django and PostgreSQL schema design
- Familiarity with Docker, Git, and automated testing (Pytest)
- Understanding of authentication (OAuth/JWT)

Preferred:
- Exposure to Redis caching and GitHub Actions CI/CD
- Familiarity with Kubernetes or AWS
- Experience with observability tools (Prometheus/Grafana)
""",
    },
    {
        "company_name": "VectorForge AI [DEMO]",
        "title": "Full-Stack AI Engineer (New Grad)",
        "official_url": "https://careers.example.test/vectorforge/fullstack-ai",
        "deadline_offset_days": 25,
        "raw_description": """Company: VectorForge AI [DEMO]
Role: Full-Stack AI Engineer (New Grad)
Location: Remote
Work Mode: Remote
Compensation: $115,000 - $135,000 (synthetic)
Graduation Eligibility: Class of 2027 graduates welcome

Requirements:
- TypeScript, React, and Next.js for responsive SaaS interfaces
- Python FastAPI backend services
- PostgreSQL with pgvector or embeddings-based semantic search
- Retrieval-Augmented Generation (RAG) and LLM API integration
- Docker and automated unit/E2E testing (Playwright or Pytest)

Preferred:
- Experience with Supabase and Row-Level Security
- Tailwind CSS and TanStack Query
""",
    },
    {
        "company_name": "Redwood Payments [DEMO]",
        "title": "Software Development Engineer I — Core Ledger",
        "official_url": "https://careers.example.test/redwood/sde1-ledger",
        "deadline_offset_days": 11,
        "raw_description": """Company: Redwood Payments [DEMO]
Role: Software Development Engineer I — Core Ledger
Location: Hyderabad
Work Mode: Onsite
Compensation: ₹18 LPA - ₹22 LPA (synthetic)
Graduation Eligibility: 2026 or 2027 B.Tech / B.E. CS graduates

Requirements:
- Strong Data Structures & Algorithms and System Design fundamentals
- Proficiency in Java, Go, or Python and relational SQL databases (PostgreSQL)
- Experience with Kafka or distributed message queues
- Solid testing practices and Linux fundamentals

Preferred:
- Kubernetes, Terraform, and AWS production deployment experience
""",
    },
    {
        "company_name": "OrbitData [DEMO]",
        "title": "Senior Staff Infrastructure Engineer",
        "official_url": "https://careers.example.test/orbitdata/senior-infra",
        "deadline_offset_days": 30,
        "raw_description": """Company: OrbitData [DEMO]
Role: Senior Staff Infrastructure Engineer
Location: San Francisco
Work Mode: Onsite

Requirements:
- Senior engineer with 5+ years operating production Kubernetes clusters
- Deep expertise in Go, Rust, Terraform, and AWS/GCP
- Kafka, observability, and distributed systems architecture
""",
    },
]


async def seed_demo_workspace(
    *,
    profile: Profile,
    repo: CareerRepository,
    ai: GeminiProviderAdapter,
    settings: Settings,
) -> None:
    """Populate a newly created demo user with clearly labeled synthetic records."""
    profile.full_name = "Alex Morgan (Demo)"
    profile.headline = "CS Undergraduate • Backend & Full-Stack Engineering"
    profile.university = "State Institute of Technology"
    profile.degree = "B.Tech Computer Science"
    profile.graduation_year = 2027
    if profile.preferences:
        profile.preferences.target_roles = ["Backend Engineer Intern", "Full-Stack SDE", "AI Engineer"]
        profile.preferences.preferred_locations = ["Bengaluru", "Remote", "Hyderabad"]
        profile.preferences.work_modes = ["remote", "hybrid"]
        profile.preferences.expected_compensation_min = 60000
        profile.preferences.compensation_currency = "USD"
    await repo.db.commit()

    resume_svc = ResumeService(repo, ai, settings)
    job_svc = JobService(repo, ai, settings)
    match_svc = MatchingService(repo, ai, settings)

    resume = await resume_svc.create_resume(
        profile=profile,
        title="SDE Backend & Full-Stack v1 [DEMO]",
        raw_text=SYNTHETIC_RESUME_TEXT,
        source_type="text",
        is_primary=True,
        use_ai_extraction=False,
    )
    resume = await resume_svc.verify_resume(profile=profile, resume_id=resume.id, confirm_all=True)

    today = date.today()
    created_jobs = []
    for item in SYNTHETIC_JOBS:
        job, _ = await job_svc.create_job(
            profile=profile,
            raw_description=str(item["raw_description"]),
            official_url=str(item["official_url"]),
            company_name_override=str(item["company_name"]),
            title_override=str(item["title"]),
            deadline_override=today + timedelta(days=int(item["deadline_offset_days"])),
            use_ai_extraction=False,
            allow_duplicate=True,
            is_demo=True,
        )
        created_jobs.append(job)

    matches = []
    for job in created_jobs:
        matches.append(await match_svc.compute_match(profile=profile, resume_id=resume.id, job_id=job.id))

    # Create 3 realistic tracked applications with event history
    now = datetime.now(UTC)
    app_specs = [
        (created_jobs[0], matches[0], "interview", 10, "Completed OA; technical round scheduled next week."),
        (created_jobs[1], matches[1], "applied", 5, "Submitted tailored résumé PDF after manual verification."),
        (created_jobs[2], matches[2], "saved", 0, "Bookmarked to study Kafka and distributed queues first."),
    ]
    for job, match, status, days_ago, note in app_specs:
        app = Application(
            user_id=profile.id,
            job_id=job.id,
            resume_id=resume.id,
            match_id=match.id,
            status=status,
            company_name=job.company_name,
            role_title=job.title,
            official_url=job.official_url,
            applied_at=now - timedelta(days=days_ago) if status in ("applied", "interview") else None,
            deadline_date=job.application_deadline,
            follow_up_date=today + timedelta(days=4) if status == "applied" else None,
            notes=note,
        )
        repo.db.add(app)
        await repo.db.flush()
        repo.db.add(
            ApplicationEvent(
                user_id=profile.id,
                application_id=app.id,
                from_status=None,
                to_status="saved",
                note="Application created from synthetic demo workspace.",
            )
        )
        if status != "saved":
            repo.db.add(
                ApplicationEvent(
                    user_id=profile.id,
                    application_id=app.id,
                    from_status="saved",
                    to_status=status,
                    note=note,
                )
            )
    await repo.db.commit()
