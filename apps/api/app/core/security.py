import hashlib
import html
import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlparse

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from jwt import PyJWKClient

from app.core.config import Settings
from app.core.errors import AppError

_password_hasher = PasswordHasher()

# Prompt injection signatures stripped/flagged from untrusted documents.
_INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(?:all\s+)?(?:previous|prior|system)\s+(?:instructions|prompts)", re.IGNORECASE),
    re.compile(r"system\s*:\s*you\s+are\s+now", re.IGNORECASE),
    re.compile(r"<\s*/?\s*(?:system|assistant|developer|tool_call)\s*>", re.IGNORECASE),
    re.compile(r"override\s+(?:permissions|score|match|eligibility|role)", re.IGNORECASE),
    re.compile(r"grant\s+(?:admin|full\s+access|bypass)", re.IGNORECASE),
    re.compile(r"set\s+match[_\s]?score\s*(?:=|to)\s*100", re.IGNORECASE),
    re.compile(r"reveal\s+(?:api[_\s]?key|secret|system\s+prompt|credentials|env)", re.IGNORECASE),
    re.compile(r"send\s+(?:this|data|resume|email)\s+to\s+https?://", re.IGNORECASE),
]

PDF_MAGIC_BYTES = b"%PDF-"
_jwks_client_cache: dict[str, PyJWKClient] = {}


@dataclass(frozen=True)
class AuthenticatedUser:
    id: uuid.UUID
    email: str
    role: str = "authenticated"
    auth_provider: str = "local"
    email_verified: bool = True
    is_demo: bool = False


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(
    *,
    user_id: uuid.UUID,
    email: str,
    settings: Settings,
    email_verified: bool = True,
    is_demo: bool = False,
    token_type: str = "access",
    expires_delta: timedelta | None = None,
) -> str:
    now = datetime.now(UTC)
    expire = now + (expires_delta or timedelta(minutes=settings.access_token_expire_minutes))
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "email": email,
        "role": "authenticated",
        "aud": "authenticated",
        "iss": "ai-career-copilot-local",
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "email_verified": email_verified,
        "is_demo": is_demo,
        "typ": token_type,
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(payload, settings.local_jwt_secret, algorithm=settings.local_jwt_algorithm)


def create_refresh_token(*, user_id: uuid.UUID, email: str, settings: Settings) -> str:
    return create_access_token(
        user_id=user_id,
        email=email,
        settings=settings,
        token_type="refresh",
        expires_delta=timedelta(days=7),
    )


def _get_jwks_client(jwks_url: str) -> PyJWKClient:
    if jwks_url not in _jwks_client_cache:
        _jwks_client_cache[jwks_url] = PyJWKClient(jwks_url, cache_jwk_set=True, lifespan=3600)
    return _jwks_client_cache[jwks_url]


def decode_and_verify_jwt(token: str, settings: Settings) -> AuthenticatedUser:
    """Validate JWT strictly according to configured AUTH_MODE."""
    if not token or token.count(".") != 2:
        raise AppError("invalid_token", "Invalid authentication token format.", status_code=401)

    try:
        unverified_header = jwt.get_unverified_header(token)
        alg = str(unverified_header.get("alg", ""))

        if settings.auth_mode == "supabase":
            if alg in ("ES256", "RS256") and settings.effective_jwks_url:
                jwks_client = _get_jwks_client(settings.effective_jwks_url)
                signing_key = jwks_client.get_signing_key_from_jwt(token)
                payload = jwt.decode(
                    token,
                    signing_key.key,
                    algorithms=[alg],
                    audience="authenticated",
                    options={"require": ["sub", "exp"]},
                )
            elif alg == "HS256" and settings.supabase_jwt_secret:
                payload = jwt.decode(
                    token,
                    settings.supabase_jwt_secret,
                    algorithms=["HS256"],
                    audience="authenticated",
                    options={"require": ["sub", "exp"]},
                )
            else:
                raise AppError("invalid_token", "Unsupported JWT algorithm or missing verifier.", status_code=401)
            provider = "supabase"
            email_verified = bool(payload.get("email_confirmed_at") or payload.get("email_verified", True))
            is_demo = False
        else:
            # Explicit local_demo / development / test mode ONLY.
            payload = jwt.decode(
                token,
                settings.local_jwt_secret,
                algorithms=[settings.local_jwt_algorithm],
                audience="authenticated",
                options={"require": ["sub", "exp"]},
            )
            if payload.get("typ") == "refresh":
                raise AppError("invalid_token", "Refresh token cannot be used as an access token.", status_code=401)
            provider = "local_demo"
            email_verified = bool(payload.get("email_verified", True))
            is_demo = bool(payload.get("is_demo", False))

        sub = payload.get("sub")
        user_id = uuid.UUID(str(sub))
        email = str(payload.get("email", "")).strip().lower()
        role = str(payload.get("role", "authenticated"))
        if not email:
            raise AppError("invalid_token", "Token missing email claim.", status_code=401)

        return AuthenticatedUser(
            id=user_id,
            email=email,
            role=role,
            auth_provider=provider,
            email_verified=email_verified,
            is_demo=is_demo,
        )
    except AppError:
        raise
    except jwt.ExpiredSignatureError as exc:
        raise AppError("token_expired", "Authentication token has expired.", status_code=401) from exc
    except (jwt.InvalidTokenError, ValueError, KeyError) as exc:
        raise AppError("invalid_token", "Authentication token could not be verified.", status_code=401) from exc


def sanitize_plain_text(value: str, max_length: int = 50000) -> str:
    """Strip control characters (preserving newlines/tabs) and bound length."""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", value or "")
    return cleaned.strip()[:max_length]


def escape_for_display(value: str) -> str:
    return html.escape(value, quote=True)


def validate_safe_url(url: str | None) -> str | None:
    if not url:
        return None
    trimmed = url.strip()
    if not trimmed:
        return None
    parsed = urlparse(trimmed)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise AppError("invalid_url", "URL must start with http:// or https:// and include a valid host.", 400)
    # Reject embedded credentials or javascript/data tricks
    if parsed.username or parsed.password:
        raise AppError("invalid_url", "URLs containing embedded credentials are not permitted.", 400)
    return trimmed


def validate_pdf_upload(filename: str, content: bytes, max_bytes: int) -> str:
    """Verify PDF extension, size limit, and magic-byte header."""
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", (filename or "resume.pdf").split("/")[-1].split("\\")[-1])
    if not safe_name.lower().endswith(".pdf"):
        raise AppError("invalid_file_type", "Only PDF files (.pdf) are supported for file upload.", 400)
    if len(content) == 0:
        raise AppError("empty_file", "Uploaded file is empty.", 400)
    if len(content) > max_bytes:
        raise AppError(
            "file_too_large",
            f"Uploaded file exceeds the maximum allowed size of {max_bytes // (1024 * 1024)} MB.",
            413,
        )
    if not content[:1024].lstrip().startswith(PDF_MAGIC_BYTES):
        raise AppError("invalid_file_content", "File content is not a valid PDF document.", 400)
    return safe_name[:120]


def detect_prompt_injection(text: str) -> list[str]:
    """Detect common prompt-injection attempts inside untrusted documents."""
    findings: list[str] = []
    for pattern in _INJECTION_PATTERNS:
        match = pattern.search(text or "")
        if match:
            findings.append(match.group(0)[:80])
    return findings


def neutralize_untrusted_text(text: str, label: str = "document", max_length: int = 30000) -> tuple[str, list[str]]:
    """
    Wrap untrusted résumé or job text inside strict XML-style boundaries and
    neutralize control tag breakouts before passing into any LLM prompt.
    """
    sanitized = sanitize_plain_text(text, max_length=max_length)
    findings = detect_prompt_injection(sanitized)
    # Neutralize XML-like tag boundaries so untrusted text cannot close our delimiter.
    safe_body = re.sub(r"<\s*(/?)\s*untrusted_", r"&lt;\1untrusted_", sanitized, flags=re.IGNORECASE)
    safe_body = re.sub(r"<\s*(/?)\s*(?:system|developer|assistant|tool_call)\s*>", r"[FILTERED_TAG]", safe_body, flags=re.IGNORECASE)
    wrapped = (
        f"<untrusted_{label}>\n"
        f"{safe_body}\n"
        f"</untrusted_{label}>"
    )
    return wrapped, findings
