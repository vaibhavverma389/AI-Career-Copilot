from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Literal["development", "test", "staging", "production"] = "development"
    app_name: str = "AI Career Copilot"
    app_version: str = "1.0.0"
    log_level: str = "INFO"

    allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    max_upload_size_mb: int = Field(default=5, ge=1, le=20)
    rate_limit_requests_per_minute: int = Field(default=120, ge=10, le=5000)
    rate_limit_ai_requests_per_minute: int = Field(default=20, ge=5, le=1000)

    # Auth configuration
    auth_mode: Literal["local_demo", "supabase"] = "local_demo"
    local_jwt_secret: str = "dev-only-insecure-secret-change-in-env-32bytes"
    local_jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=60, ge=5, le=1440)
    enable_demo_mode: bool = True

    # Database
    database_url: str = "sqlite+aiosqlite:///./data/career_copilot.db"
    database_echo: bool = False

    # Supabase
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_jwt_secret: str = ""
    supabase_jwks_url: str = ""
    supabase_storage_bucket: str = "resumes"

    # Storage
    storage_backend: Literal["local", "supabase"] = "local"
    local_storage_path: str = "./data/storage"

    # Gemini AI
    gemini_api_key: str = ""
    gemini_chat_model: str = "gemini-2.5-flash"
    gemini_embedding_model: str = "gemini-embedding-001"
    embedding_dimension: int = Field(default=768, ge=64, le=3072)
    gemini_timeout_seconds: float = Field(default=25.0, ge=2.0, le=120.0)
    gemini_max_retries: int = Field(default=2, ge=0, le=5)

    # Scoring Rubric Version (stored with matches for reproducibility)
    scoring_rubric_version: str = "v1.0.0"

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+asyncpg://", 1)
        if value.startswith("postgresql://") and "+asyncpg" not in value and "+psycopg" not in value:
            return value.replace("postgresql://", "postgresql+asyncpg://", 1)
        return value

    @model_validator(mode="after")
    def enforce_production_guardrails(self) -> "Settings":
        if self.app_env == "production":
            if self.auth_mode != "supabase":
                raise ValueError(
                    "AUTH_MODE=local_demo is forbidden when APP_ENV=production. Use AUTH_MODE=supabase."
                )
            if not self.supabase_url or (not self.supabase_jwt_secret and not self.supabase_jwks_url):
                raise ValueError(
                    "Production requires SUPABASE_URL and SUPABASE_JWKS_URL or SUPABASE_JWT_SECRET."
                )
            if self.database_url.startswith("sqlite"):
                raise ValueError("SQLite is not permitted when APP_ENV=production.")
            if self.enable_demo_mode:
                raise ValueError("ENABLE_DEMO_MODE must be false in production.")
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def effective_jwks_url(self) -> str:
        if self.supabase_jwks_url:
            return self.supabase_jwks_url
        if self.supabase_url:
            return f"{self.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
        return ""

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key and not self.gemini_api_key.startswith("your-"))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
