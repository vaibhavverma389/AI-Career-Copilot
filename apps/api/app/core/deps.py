from typing import Annotated

from fastapi import Depends, Header, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.errors import AppError
from app.core.rate_limit import rate_limiter
from app.core.security import AuthenticatedUser, decode_and_verify_jwt
from app.core.storage import PrivateStorageAdapter, get_storage_adapter

DbSession = Annotated[AsyncSession, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


async def get_current_user(
    authorization: Annotated[str | None, Header()] = None,
    settings: Settings = Depends(get_settings),
) -> AuthenticatedUser:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise AppError("unauthorized", "Missing or malformed Authorization bearer header.", status_code=401)
    token = authorization.split(" ", 1)[1].strip()
    return decode_and_verify_jwt(token, settings)


CurrentUser = Annotated[AuthenticatedUser, Depends(get_current_user)]


def get_storage(settings: Settings = Depends(get_settings)) -> PrivateStorageAdapter:
    return get_storage_adapter(settings)


StorageDep = Annotated[PrivateStorageAdapter, Depends(get_storage)]


async def enforce_general_rate_limit(
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
) -> None:
    client_host = request.client.host if request.client else "unknown"
    key = f"general:{client_host}"
    allowed, remaining, retry_after = await rate_limiter.check(key, settings.rate_limit_requests_per_minute, 60)
    response.headers["X-RateLimit-Limit"] = str(settings.rate_limit_requests_per_minute)
    response.headers["X-RateLimit-Remaining"] = str(remaining)
    if not allowed:
        response.headers["Retry-After"] = str(retry_after)
        raise AppError("rate_limited", "Too many requests. Please slow down.", status_code=429)


async def enforce_ai_rate_limit(
    request: Request,
    response: Response,
    user: CurrentUser,
    settings: Settings = Depends(get_settings),
) -> None:
    _ = request
    key = f"ai:{user.id}"
    allowed, remaining, retry_after = await rate_limiter.check(key, settings.rate_limit_ai_requests_per_minute, 60)
    response.headers["X-RateLimit-AI-Limit"] = str(settings.rate_limit_ai_requests_per_minute)
    response.headers["X-RateLimit-AI-Remaining"] = str(remaining)
    if not allowed:
        response.headers["Retry-After"] = str(retry_after)
        raise AppError("rate_limited", "AI request quota exceeded for this minute. Please retry shortly.", status_code=429)
