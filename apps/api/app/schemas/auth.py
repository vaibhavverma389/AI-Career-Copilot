import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=200)

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, v: str) -> str:
        if not any(c.isdigit() for c in v) or not any(c.isalpha() for c in v):
            raise ValueError("Password must include both letters and numbers.")
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10)


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=6)


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirmRequest(BaseModel):
    token: str = Field(min_length=6)
    new_password: str = Field(min_length=8, max_length=128)


class ConsentUpdateRequest(BaseModel):
    ai_consent_granted: bool


class UserPreferenceData(BaseModel):
    target_roles: list[str] = Field(default_factory=list)
    preferred_locations: list[str] = Field(default_factory=list)
    work_modes: list[Literal["remote", "hybrid", "onsite"]] = Field(
        default_factory=lambda: ["remote", "hybrid"]
    )
    expected_compensation_min: int | None = Field(default=None, ge=0)
    expected_compensation_max: int | None = Field(default=None, ge=0)
    compensation_currency: str = Field(default="USD", max_length=10)
    requires_visa_sponsorship: bool | None = None
    work_authorization: str | None = Field(default=None, max_length=120)
    theme: Literal["light", "dark", "system"] = "system"


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, max_length=200)
    headline: str | None = Field(default=None, max_length=240)
    university: str | None = Field(default=None, max_length=200)
    degree: str | None = Field(default=None, max_length=200)
    graduation_year: int | None = Field(default=None, ge=1990, le=2040)
    github_url: str | None = Field(default=None, max_length=500)
    linkedin_url: str | None = Field(default=None, max_length=500)
    portfolio_url: str | None = Field(default=None, max_length=500)


class ProfileResponse(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    headline: str
    university: str
    degree: str
    graduation_year: int | None
    github_url: str | None
    linkedin_url: str | None
    portfolio_url: str | None
    ai_consent_granted: bool
    ai_consent_at: datetime | None
    email_verified: bool = True
    is_demo: bool = False
    auth_provider: str = "local_demo"
    preferences: UserPreferenceData
    created_at: datetime
    updated_at: datetime


class AuthTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: ProfileResponse
    verification_token_preview: str | None = None
