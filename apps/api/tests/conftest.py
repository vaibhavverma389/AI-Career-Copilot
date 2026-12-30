import os
import tempfile
from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

# Configure isolated test environment BEFORE importing app modules.
_TMP_DIR = tempfile.mkdtemp(prefix="copilot_test_")
os.environ["APP_ENV"] = "test"
os.environ["AUTH_MODE"] = "local_demo"
os.environ["LOCAL_JWT_SECRET"] = "test-only-jwt-secret-key-at-least-32-chars-long"
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{Path(_TMP_DIR, 'test.db').as_posix()}"
os.environ["STORAGE_BACKEND"] = "local"
os.environ["LOCAL_STORAGE_PATH"] = str(Path(_TMP_DIR, "storage"))
os.environ["GEMINI_API_KEY"] = ""
os.environ["ENABLE_DEMO_MODE"] = "true"
os.environ["RATE_LIMIT_REQUESTS_PER_MINUTE"] = "500"
os.environ["RATE_LIMIT_AI_REQUESTS_PER_MINUTE"] = "200"

from app.core.config import get_settings  # noqa: E402
from app.core.database import Base, build_engine, reset_database_state  # noqa: E402
from app.core.rate_limit import rate_limiter  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest_asyncio.fixture
async def test_engine() -> AsyncGenerator[AsyncEngine, None]:
    get_settings.cache_clear()
    settings = get_settings()
    engine = build_engine(settings)
    reset_database_state(engine)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()
    reset_database_state(None)


@pytest_asyncio.fixture
async def db_session(test_engine: AsyncEngine) -> AsyncGenerator[AsyncSession, None]:
    factory = async_sessionmaker(bind=test_engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as session:
        yield session


@pytest_asyncio.fixture
async def client(test_engine: AsyncEngine) -> AsyncGenerator[AsyncClient, None]:
    _ = test_engine
    await rate_limiter.reset()
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


async def register_and_login(client: AsyncClient, email: str, password: str = "StrongPass123", name: str = "Test User") -> dict[str, object]:
    resp = await client.post(
        "/v1/auth/register",
        json={"email": email, "password": password, "full_name": name},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return {
        "token": data["access_token"],
        "refresh_token": data["refresh_token"],
        "headers": {"Authorization": f"Bearer {data['access_token']}"},
        "user": data["user"],
        "verification_token": data.get("verification_token_preview"),
    }


SAMPLE_RESUME = """Jordan Lee
Summary
Backend engineering student building reliable REST APIs and relational databases.

Technical Skills
Python, FastAPI, PostgreSQL, SQL, Docker, Git, GitHub Actions, Pytest, TypeScript, Next.js

Education
B.Tech Computer Science | Metro Tech University | 2027 | GPA: 8.8/10

Internships
Backend Engineer Intern | CloudDock Labs | May 2026 - Aug 2026
• Built async FastAPI ingestion services and reduced p95 latency by 42% using PostgreSQL indexing.
• Authored 35 automated pytest integration tests inside GitHub Actions CI.

Projects
StreamLedger | Python, FastAPI, PostgreSQL, Docker
• Implemented idempotent ledger APIs handling 900 req/s in local benchmarks with JWT authentication.

Achievements
• Top 10 finalist at National Systems Hackathon 2026
"""

SAMPLE_JOB = """Company: Acme Cloud
Role: Backend Engineer Intern
Location: Bengaluru
Work Mode: Hybrid
Compensation: ₹65,000 / month
Graduation Eligibility: Graduating in 2026 or 2027
Deadline: 2027-03-15
Application Method: Apply via company careers portal

Requirements:
- Python, FastAPI, and PostgreSQL
- REST API design and SQL optimization
- Docker and automated testing with Pytest

Preferred:
- Redis caching
- Kubernetes
"""
