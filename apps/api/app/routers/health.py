from datetime import UTC, datetime

from fastapi import APIRouter
from sqlalchemy import text

from app.core.config import get_settings
from app.core.deps import DbSession

router = APIRouter(tags=["Health"])


@router.get("/healthz")
async def healthz() -> dict[str, object]:
    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "auth_mode": settings.auth_mode,
        "ai_provider": "gemini" if settings.gemini_configured else "deterministic_fallback",
        "demo_mode_enabled": settings.enable_demo_mode,
        "timestamp": datetime.now(UTC).isoformat(),
    }


@router.get("/readyz")
async def readyz(db: DbSession) -> dict[str, object]:
    await db.execute(text("SELECT 1"))
    return {"status": "ready", "database": "connected"}
