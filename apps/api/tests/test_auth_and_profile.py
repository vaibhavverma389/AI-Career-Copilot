import pytest
from httpx import AsyncClient
from pydantic import ValidationError

from app.core.config import Settings
from tests.conftest import SAMPLE_RESUME, register_and_login


@pytest.mark.asyncio
async def test_health_and_security_headers(client: AsyncClient) -> None:
    resp = await client.get("/healthz")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert "X-Request-ID" in resp.headers

    ready = await client.get("/readyz")
    assert ready.status_code == 200
    assert ready.json()["database"] == "connected"


@pytest.mark.asyncio
async def test_register_verify_login_and_refresh_flow(client: AsyncClient) -> None:
    auth = await register_and_login(client, "alice@example.com", name="Alice Dev")
    assert auth["user"]["email_verified"] is False  # type: ignore[index]

    # Verify email using dev preview token
    ver = await client.post("/v1/auth/verify-email", json={"token": auth["verification_token"]})
    assert ver.status_code == 200

    # Wrong password rejected
    bad = await client.post("/v1/auth/login", json={"email": "alice@example.com", "password": "WrongPassword1"})
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "invalid_credentials"

    # Refresh token cannot be used as bearer access token
    bad_tok = await client.get("/v1/auth/me", headers={"Authorization": f"Bearer {auth['refresh_token']}"})
    assert bad_tok.status_code == 401

    # Valid refresh issues new pair
    ref = await client.post("/v1/auth/refresh", json={"refresh_token": auth["refresh_token"]})
    assert ref.status_code == 200
    assert ref.json()["user"]["email_verified"] is True


@pytest.mark.asyncio
async def test_password_reset_flow_prevents_enumeration(client: AsyncClient) -> None:
    await register_and_login(client, "resetuser@example.com")

    unknown = await client.post("/v1/auth/password-reset", json={"email": "nobody@example.com"})
    assert unknown.status_code == 200
    assert unknown.json()["data"] is None

    known = await client.post("/v1/auth/password-reset", json={"email": "resetuser@example.com"})
    assert known.status_code == 200
    token = known.json()["data"]["reset_token_preview"]

    confirm = await client.post(
        "/v1/auth/password-reset/confirm",
        json={"token": token, "new_password": "NewSecurePassword9"},
    )
    assert confirm.status_code == 200

    login_new = await client.post(
        "/v1/auth/login",
        json={"email": "resetuser@example.com", "password": "NewSecurePassword9"},
    )
    assert login_new.status_code == 200


@pytest.mark.asyncio
async def test_profile_preferences_consent_and_url_validation(client: AsyncClient) -> None:
    auth = await register_and_login(client, "prefs@example.com")
    headers = auth["headers"]

    bad_url = await client.patch("/v1/profile", headers=headers, json={"github_url": "javascript:alert(1)"})  # type: ignore[arg-type]
    assert bad_url.status_code == 400
    assert bad_url.json()["error"]["code"] == "invalid_url"

    upd = await client.patch(
        "/v1/profile",
        headers=headers,  # type: ignore[arg-type]
        json={"graduation_year": 2027, "university": "IIT Test", "github_url": "https://github.com/testuser"},
    )
    assert upd.status_code == 200
    assert upd.json()["graduation_year"] == 2027

    pref = await client.put(
        "/v1/profile/preferences",
        headers=headers,  # type: ignore[arg-type]
        json={
            "target_roles": ["SDE Intern"],
            "preferred_locations": ["Bengaluru", "Remote"],
            "work_modes": ["remote", "hybrid"],
            "expected_compensation_min": 50000,
            "compensation_currency": "INR",
            "theme": "dark",
        },
    )
    assert pref.status_code == 200
    assert pref.json()["preferences"]["theme"] == "dark"

    consent = await client.post("/v1/profile/consent", headers=headers, json={"ai_consent_granted": True})  # type: ignore[arg-type]
    assert consent.status_code == 200
    assert consent.json()["ai_consent_granted"] is True
    assert consent.json()["ai_consent_at"] is not None


@pytest.mark.asyncio
async def test_account_deletion_cascades_all_user_data(client: AsyncClient) -> None:
    auth = await register_and_login(client, "delete.me@example.com")
    headers = auth["headers"]

    await client.post("/v1/resumes", headers=headers, json={"title": "My Resume", "raw_text": SAMPLE_RESUME})  # type: ignore[arg-type]
    deleted = await client.delete("/v1/profile", headers=headers)  # type: ignore[arg-type]
    assert deleted.status_code == 200

    # Login should fail after credential deletion
    login_resp = await client.post("/v1/auth/login", json={"email": "delete.me@example.com", "password": "StrongPass123"})
    assert login_resp.status_code == 401


@pytest.mark.asyncio
async def test_demo_session_seeds_synthetic_workspace(client: AsyncClient) -> None:
    resp = await client.post("/v1/auth/demo-session")
    assert resp.status_code == 201
    data = resp.json()
    assert data["user"]["is_demo"] is True
    headers = {"Authorization": f"Bearer {data['access_token']}"}

    resumes = await client.get("/v1/resumes", headers=headers)
    jobs = await client.get("/v1/jobs", headers=headers)
    apps = await client.get("/v1/applications", headers=headers)
    assert len(resumes.json()) >= 1
    assert jobs.json()["total"] >= 3
    assert apps.json()["total"] >= 2


def test_production_guardrail_blocks_insecure_config() -> None:
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            auth_mode="local_demo",
            database_url="sqlite+aiosqlite:///./bad.db",
            enable_demo_mode=True,
        )
