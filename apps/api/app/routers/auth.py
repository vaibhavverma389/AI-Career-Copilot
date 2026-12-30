import contextlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, status
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.core.deps import (
    AppSettings,
    CurrentUser,
    DbSession,
    StorageDep,
    enforce_general_rate_limit,
)
from app.core.errors import AppError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_and_verify_jwt,
    hash_password,
    hash_token,
    validate_safe_url,
    verify_password,
)
from app.models.entities import AuthCredential, Profile, UserPreference
from app.repositories.career_repo import CareerRepository
from app.schemas.auth import (
    AuthTokenResponse,
    ConsentUpdateRequest,
    LoginRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    ProfileResponse,
    ProfileUpdateRequest,
    RefreshRequest,
    RegisterRequest,
    UserPreferenceData,
    VerifyEmailRequest,
)
from app.schemas.common import MessageResponse
from app.services.demo_seed import seed_demo_workspace
from app.services.gemini_adapter import GeminiProviderAdapter

router = APIRouter(prefix="/v1", tags=["Auth & Profile"], dependencies=[Depends(enforce_general_rate_limit)])


def _serialize_profile(profile: Profile, *, email_verified: bool = True, is_demo: bool = False, auth_provider: str = "local_demo") -> ProfileResponse:
    pref = profile.preferences
    pref_data = UserPreferenceData(
        target_roles=list(pref.target_roles) if pref else [],
        preferred_locations=list(pref.preferred_locations) if pref else [],
        work_modes=list(pref.work_modes) if pref else ["remote", "hybrid"],  # type: ignore[arg-type]
        expected_compensation_min=pref.expected_compensation_min if pref else None,
        expected_compensation_max=pref.expected_compensation_max if pref else None,
        compensation_currency=pref.compensation_currency if pref else "USD",
        requires_visa_sponsorship=pref.requires_visa_sponsorship if pref else None,
        work_authorization=pref.work_authorization if pref else None,
        theme=(pref.theme if pref else "system"),  # type: ignore[arg-type]
    )
    return ProfileResponse(
        id=profile.id,
        email=profile.email,
        full_name=profile.full_name,
        headline=profile.headline,
        university=profile.university,
        degree=profile.degree,
        graduation_year=profile.graduation_year,
        github_url=profile.github_url,
        linkedin_url=profile.linkedin_url,
        portfolio_url=profile.portfolio_url,
        ai_consent_granted=profile.ai_consent_granted,
        ai_consent_at=profile.ai_consent_at,
        email_verified=email_verified,
        is_demo=is_demo,
        auth_provider=auth_provider,
        preferences=pref_data,
        created_at=profile.created_at,
        updated_at=profile.updated_at,
    )


def _require_local_auth(settings: Settings) -> None:
    if settings.auth_mode != "local_demo":
        raise AppError(
            "use_supabase_auth",
            "Password auth endpoints are managed by Supabase Auth in this environment.",
            status_code=400,
        )


@router.post("/auth/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: DbSession, settings: AppSettings) -> AuthTokenResponse:
    _require_local_auth(settings)
    email = payload.email.lower().strip()
    existing = await db.execute(select(AuthCredential).where(AuthCredential.email == email))
    if existing.scalar_one_or_none() is not None:
        raise AppError("email_exists", "An account with this email already exists.", 409)

    user_id = uuid.uuid4()
    verification_token = secrets.token_urlsafe(24)
    cred = AuthCredential(
        user_id=user_id,
        email=email,
        password_hash=hash_password(payload.password),
        email_verified=False,
        verification_token_hash=hash_token(verification_token),
        is_demo=False,
    )
    db.add(cred)
    await db.flush()

    repo = CareerRepository(db)
    profile = await repo.ensure_profile(user_id, email, full_name=payload.full_name.strip())
    access = create_access_token(
        user_id=user_id, email=email, settings=settings, email_verified=False, is_demo=False
    )
    refresh = create_refresh_token(user_id=user_id, email=email, settings=settings)
    return AuthTokenResponse(
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.access_token_expire_minutes * 60,
        user=_serialize_profile(profile, email_verified=False, is_demo=False, auth_provider="local_demo"),
        # Only returned in local dev/test mode so verification flow is testable without SMTP.
        verification_token_preview=verification_token if settings.app_env in ("development", "test") else None,
    )


@router.post("/auth/login", response_model=AuthTokenResponse)
async def login(payload: LoginRequest, db: DbSession, settings: AppSettings) -> AuthTokenResponse:
    _require_local_auth(settings)
    email = payload.email.lower().strip()
    res = await db.execute(select(AuthCredential).where(AuthCredential.email == email))
    cred = res.scalar_one_or_none()
    if cred is None or not verify_password(payload.password, cred.password_hash):
        raise AppError("invalid_credentials", "Invalid email or password.", 401)

    repo = CareerRepository(db)
    profile = await repo.ensure_profile(cred.user_id, email)
    access = create_access_token(
        user_id=cred.user_id,
        email=email,
        settings=settings,
        email_verified=cred.email_verified,
        is_demo=cred.is_demo,
    )
    refresh = create_refresh_token(user_id=cred.user_id, email=email, settings=settings)
    return AuthTokenResponse(
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.access_token_expire_minutes * 60,
        user=_serialize_profile(profile, email_verified=cred.email_verified, is_demo=cred.is_demo),
    )


@router.post("/auth/demo-session", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
async def create_demo_session(db: DbSession, settings: AppSettings) -> AuthTokenResponse:
    """Create an isolated, clearly labeled synthetic demo workspace for exploration."""
    if not settings.enable_demo_mode or settings.auth_mode != "local_demo":
        raise AppError("demo_disabled", "Synthetic demo mode is disabled in this environment.", 403)

    demo_id = uuid.uuid4()
    demo_email = f"demo-{demo_id.hex[:8]}@synthetic.local"
    cred = AuthCredential(
        user_id=demo_id,
        email=demo_email,
        password_hash=hash_password(secrets.token_urlsafe(24)),
        email_verified=True,
        is_demo=True,
    )
    db.add(cred)
    await db.flush()

    repo = CareerRepository(db)
    profile = await repo.ensure_profile(demo_id, demo_email, full_name="Alex Morgan (Demo)")
    ai = GeminiProviderAdapter(settings)
    await seed_demo_workspace(profile=profile, repo=repo, ai=ai, settings=settings)
    refreshed = await repo.get_profile(demo_id)
    assert refreshed is not None

    access = create_access_token(
        user_id=demo_id, email=demo_email, settings=settings, email_verified=True, is_demo=True
    )
    refresh = create_refresh_token(user_id=demo_id, email=demo_email, settings=settings)
    return AuthTokenResponse(
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.access_token_expire_minutes * 60,
        user=_serialize_profile(refreshed, email_verified=True, is_demo=True, auth_provider="local_demo"),
    )


@router.post("/auth/refresh", response_model=AuthTokenResponse)
async def refresh_token(payload: RefreshRequest, db: DbSession, settings: AppSettings) -> AuthTokenResponse:
    _require_local_auth(settings)
    import jwt as pyjwt

    try:
        decoded = pyjwt.decode(
            payload.refresh_token,
            settings.local_jwt_secret,
            algorithms=[settings.local_jwt_algorithm],
            audience="authenticated",
            options={"require": ["sub", "exp"]},
        )
        if decoded.get("typ") != "refresh":
            raise AppError("invalid_token", "Provided token is not a refresh token.", 401)
        uid = uuid.UUID(str(decoded["sub"]))
        email = str(decoded["email"])
    except AppError:
        raise
    except Exception as exc:
        raise AppError("invalid_token", "Invalid or expired refresh token.", 401) from exc

    repo = CareerRepository(db)
    profile = await repo.get_profile(uid)
    if profile is None:
        raise AppError("invalid_token", "Account no longer exists.", 401)
    cred_res = await db.execute(select(AuthCredential).where(AuthCredential.user_id == uid))
    cred = cred_res.scalar_one_or_none()
    is_verified = cred.email_verified if cred else True
    is_demo = cred.is_demo if cred else False

    new_access = create_access_token(
        user_id=uid, email=email, settings=settings, email_verified=is_verified, is_demo=is_demo
    )
    new_refresh = create_refresh_token(user_id=uid, email=email, settings=settings)
    return AuthTokenResponse(
        access_token=new_access,
        refresh_token=new_refresh,
        expires_in=settings.access_token_expire_minutes * 60,
        user=_serialize_profile(profile, email_verified=is_verified, is_demo=is_demo),
    )


@router.post("/auth/verify-email", response_model=MessageResponse)
async def verify_email(payload: VerifyEmailRequest, db: DbSession, settings: AppSettings) -> MessageResponse:
    _require_local_auth(settings)
    t_hash = hash_token(payload.token.strip())
    res = await db.execute(select(AuthCredential).where(AuthCredential.verification_token_hash == t_hash))
    cred = res.scalar_one_or_none()
    if cred is None:
        raise AppError("invalid_token", "Email verification token is invalid or already used.", 400)
    cred.email_verified = True
    cred.verification_token_hash = None
    await db.commit()
    return MessageResponse(message="Email address verified successfully.")


@router.post("/auth/password-reset", response_model=MessageResponse)
async def request_password_reset(
    payload: PasswordResetRequest, db: DbSession, settings: AppSettings
) -> MessageResponse:
    _require_local_auth(settings)
    email = payload.email.lower().strip()
    res = await db.execute(select(AuthCredential).where(AuthCredential.email == email))
    cred = res.scalar_one_or_none()
    preview: str | None = None
    if cred is not None:
        raw_token = secrets.token_urlsafe(24)
        cred.reset_token_hash = hash_token(raw_token)
        cred.reset_token_expires_at = datetime.now(UTC) + timedelta(hours=1)
        await db.commit()
        if settings.app_env in ("development", "test"):
            preview = raw_token
    # Always return generic message to avoid account enumeration.
    return MessageResponse(
        message="If an account matches that email, password reset instructions have been issued.",
        data={"reset_token_preview": preview} if preview else None,
    )


@router.post("/auth/password-reset/confirm", response_model=MessageResponse)
async def confirm_password_reset(
    payload: PasswordResetConfirmRequest, db: DbSession, settings: AppSettings
) -> MessageResponse:
    _require_local_auth(settings)
    t_hash = hash_token(payload.token.strip())
    res = await db.execute(select(AuthCredential).where(AuthCredential.reset_token_hash == t_hash))
    cred = res.scalar_one_or_none()
    expires_at = cred.reset_token_expires_at if cred else None
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if cred is None or (expires_at is not None and expires_at < datetime.now(UTC)):
        raise AppError("invalid_token", "Password reset token is invalid or expired.", 400)
    cred.password_hash = hash_password(payload.new_password)
    cred.reset_token_hash = None
    cred.reset_token_expires_at = None
    await db.commit()
    return MessageResponse(message="Password has been reset successfully.")


@router.get("/auth/me", response_model=ProfileResponse)
async def get_me(user: CurrentUser, db: DbSession) -> ProfileResponse:
    repo = CareerRepository(db)
    profile = await repo.ensure_profile(user.id, user.email)
    return _serialize_profile(
        profile,
        email_verified=user.email_verified,
        is_demo=user.is_demo,
        auth_provider=user.auth_provider,
    )


@router.get("/profile", response_model=ProfileResponse)
async def get_profile(user: CurrentUser, db: DbSession) -> ProfileResponse:
    repo = CareerRepository(db)
    profile = await repo.ensure_profile(user.id, user.email)
    return _serialize_profile(
        profile,
        email_verified=user.email_verified,
        is_demo=user.is_demo,
        auth_provider=user.auth_provider,
    )


@router.patch("/profile", response_model=ProfileResponse)
async def update_profile(payload: ProfileUpdateRequest, user: CurrentUser, db: DbSession) -> ProfileResponse:
    repo = CareerRepository(db)
    profile = await repo.ensure_profile(user.id, user.email)
    data = payload.model_dump(exclude_unset=True)
    for url_field in ("github_url", "linkedin_url", "portfolio_url"):
        if url_field in data:
            data[url_field] = validate_safe_url(data[url_field])
    for field, val in data.items():
        setattr(profile, field, val)
    await db.commit()
    refreshed = await repo.get_profile(user.id)
    assert refreshed is not None
    return _serialize_profile(
        refreshed, email_verified=user.email_verified, is_demo=user.is_demo, auth_provider=user.auth_provider
    )


@router.put("/profile/preferences", response_model=ProfileResponse)
async def update_preferences(payload: UserPreferenceData, user: CurrentUser, db: DbSession) -> ProfileResponse:
    repo = CareerRepository(db)
    profile = await repo.ensure_profile(user.id, user.email)
    pref = profile.preferences
    if pref is None:
        pref = UserPreference(user_id=profile.id)
        db.add(pref)
    pref.target_roles = [r.strip() for r in payload.target_roles if r.strip()][:15]
    pref.preferred_locations = [loc.strip() for loc in payload.preferred_locations if loc.strip()][:15]
    pref.work_modes = list(payload.work_modes)
    pref.expected_compensation_min = payload.expected_compensation_min
    pref.expected_compensation_max = payload.expected_compensation_max
    pref.compensation_currency = payload.compensation_currency.upper()[:10]
    pref.requires_visa_sponsorship = payload.requires_visa_sponsorship
    pref.work_authorization = payload.work_authorization
    pref.theme = payload.theme
    await db.commit()
    refreshed = await repo.get_profile(user.id)
    assert refreshed is not None
    return _serialize_profile(
        refreshed, email_verified=user.email_verified, is_demo=user.is_demo, auth_provider=user.auth_provider
    )


@router.post("/profile/consent", response_model=ProfileResponse)
async def update_ai_consent(payload: ConsentUpdateRequest, user: CurrentUser, db: DbSession) -> ProfileResponse:
    repo = CareerRepository(db)
    profile = await repo.ensure_profile(user.id, user.email)
    profile.ai_consent_granted = payload.ai_consent_granted
    profile.ai_consent_at = datetime.now(UTC) if payload.ai_consent_granted else None
    await db.commit()
    refreshed = await repo.get_profile(user.id)
    assert refreshed is not None
    return _serialize_profile(
        refreshed, email_verified=user.email_verified, is_demo=user.is_demo, auth_provider=user.auth_provider
    )


@router.delete("/profile", response_model=MessageResponse)
async def delete_account_and_data(
    user: CurrentUser,
    db: DbSession,
    storage: StorageDep,
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    """Permanently delete user profile, all associated records, stored PDFs, and local credentials."""
    repo = CareerRepository(db)
    storage_keys = await repo.delete_profile_and_data(user.id)
    if settings.auth_mode == "local_demo":
        res = await db.execute(select(AuthCredential).where(AuthCredential.user_id == user.id))
        cred = res.scalar_one_or_none()
        if cred:
            await db.delete(cred)
            await db.commit()
    for key in storage_keys:
        with contextlib.suppress(Exception):
            await storage.delete_object(key)
    _ = decode_and_verify_jwt  # keep symbol referenced
    return MessageResponse(message="Account and all associated personal data have been permanently deleted.")
