import pytest
from httpx import AsyncClient

from app.schemas.resume import ExtractedResumeData
from app.services.pdf_service import generate_resume_pdf
from tests.conftest import SAMPLE_JOB, SAMPLE_RESUME, register_and_login


@pytest.mark.asyncio
async def test_resume_crud_verify_versioning_and_pdf_export(client: AsyncClient) -> None:
    auth = await register_and_login(client, "resume.owner@example.com")
    headers = auth["headers"]

    created = await client.post(
        "/v1/resumes",
        headers=headers,  # type: ignore[arg-type]
        json={"title": "SDE Primary", "raw_text": SAMPLE_RESUME},
    )
    assert created.status_code == 201, created.text
    resume = created.json()
    rid = resume["id"]
    assert resume["is_primary"] is True
    assert resume["is_verified"] is False
    assert "FastAPI" in resume["parsed_data"]["technical_skills"]
    assert len(resume["chunks"]) >= 4

    # Verify extracted facts
    ver = await client.post(f"/v1/resumes/{rid}/verify", headers=headers, json={"confirm_all": True})  # type: ignore[arg-type]
    assert ver.status_code == 200
    assert ver.json()["is_verified"] is True
    assert all(c["is_verified"] for c in ver.json()["chunks"])

    # Create version v2
    v2 = await client.post(f"/v1/resumes/{rid}/versions", headers=headers, json={"title": "SDE v2"})  # type: ignore[arg-type]
    assert v2.status_code == 201
    assert v2.json()["version"] == 2
    assert v2.json()["parent_resume_id"] == rid

    # Export PDF
    pdf_resp = await client.get(f"/v1/resumes/{rid}/export-pdf", headers=headers)  # type: ignore[arg-type]
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF-")


@pytest.mark.asyncio
async def test_resume_pdf_upload_and_validation(client: AsyncClient) -> None:
    auth = await register_and_login(client, "pdf.user@example.com")
    headers = auth["headers"]

    # Reject non-PDF file
    bad_ext = await client.post(
        "/v1/resumes/upload",
        headers=headers,  # type: ignore[arg-type]
        files={"file": ("evil.exe", b"MZ\x90\x00fake", "application/octet-stream")},
        data={"title": "Bad"},
    )
    assert bad_ext.status_code == 400

    # Reject fake magic bytes disguised as PDF
    fake_pdf = await client.post(
        "/v1/resumes/upload",
        headers=headers,  # type: ignore[arg-type]
        files={"file": ("fake.pdf", b"NOT A REAL PDF FILE", "application/pdf")},
        data={"title": "Fake"},
    )
    assert fake_pdf.status_code == 400

    # Upload a genuine generated PDF
    pdf_bytes = generate_resume_pdf(
        full_name="Jordan Lee",
        email="pdf.user@example.com",
        headline="Backend Engineer",
        resume_data=ExtractedResumeData(
            summary="Python FastAPI developer with PostgreSQL and Docker experience.",
            technical_skills=["Python", "FastAPI", "PostgreSQL", "Docker", "Pytest"],
        ),
    )
    ok = await client.post(
        "/v1/resumes/upload",
        headers=headers,  # type: ignore[arg-type]
        files={"file": ("jordan_resume.pdf", pdf_bytes, "application/pdf")},
        data={"title": "Uploaded Jordan PDF", "is_primary": "true"},
    )
    assert ok.status_code == 201, ok.text
    rid = ok.json()["id"]
    assert ok.json()["source_type"] == "pdf"
    assert "PostgreSQL" in ok.json()["parsed_data"]["technical_skills"]

    dl = await client.get(f"/v1/resumes/{rid}/download", headers=headers)  # type: ignore[arg-type]
    assert dl.status_code == 200
    assert dl.content.startswith(b"%PDF-")


@pytest.mark.asyncio
async def test_job_extraction_unknowns_duplicates_and_filters(client: AsyncClient) -> None:
    auth = await register_and_login(client, "jobs@example.com")
    headers = auth["headers"]

    j1 = await client.post(
        "/v1/jobs",
        headers=headers,  # type: ignore[arg-type]
        json={"raw_description": SAMPLE_JOB, "official_url": "https://careers.example.test/acme"},
    )
    assert j1.status_code == 201, j1.text
    job1 = j1.json()
    assert job1["company_name"] == "Acme Cloud"
    assert job1["verification_status"] == "unverified"
    assert "FastAPI" in job1["required_skills"]

    # Duplicate blocked by default (409)
    dup = await client.post(
        "/v1/jobs",
        headers=headers,  # type: ignore[arg-type]
        json={"raw_description": SAMPLE_JOB, "official_url": "https://careers.example.test/acme"},
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "duplicate_job"

    # Sparse job marks missing fields explicitly as Unknown
    sparse = await client.post(
        "/v1/jobs",
        headers=headers,  # type: ignore[arg-type]
        json={"raw_description": "Looking for a Go and Kubernetes developer to build scalable backend microservices."},
    )
    assert sparse.status_code == 201
    assert sparse.json()["compensation_text"] == "Unknown"
    assert sparse.json()["work_mode"] == "unknown"
    assert "compensation" in sparse.json()["unknown_fields"]

    # Bookmark & filter
    bm = await client.post(f"/v1/jobs/{job1['id']}/bookmark", headers=headers)  # type: ignore[arg-type]
    assert bm.status_code == 200 and bm.json()["is_bookmarked"] is True

    filtered = await client.get("/v1/jobs?bookmarked=true&work_mode=hybrid&search=acme", headers=headers)  # type: ignore[arg-type]
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["id"] == job1["id"]


@pytest.mark.asyncio
async def test_cross_user_data_isolation(client: AsyncClient) -> None:
    alice = await register_and_login(client, "iso.alice@example.com")
    bob = await register_and_login(client, "iso.bob@example.com")

    res_a = (
        await client.post(
            "/v1/resumes",
            headers=alice["headers"],  # type: ignore[arg-type]
            json={"title": "Alice Secret", "raw_text": SAMPLE_RESUME},
        )
    ).json()
    job_a = (
        await client.post(
            "/v1/jobs",
            headers=alice["headers"],  # type: ignore[arg-type]
            json={"raw_description": SAMPLE_JOB},
        )
    ).json()
    match_a = (
        await client.post(
            "/v1/matches",
            headers=alice["headers"],  # type: ignore[arg-type]
            json={"resume_id": res_a["id"], "job_id": job_a["id"]},
        )
    ).json()
    draft_a = (
        await client.post(
            "/v1/drafts",
            headers=alice["headers"],  # type: ignore[arg-type]
            json={"draft_type": "cover_letter", "resume_id": res_a["id"], "job_id": job_a["id"]},
        )
    ).json()
    app_a = (
        await client.post(
            "/v1/applications",
            headers=alice["headers"],  # type: ignore[arg-type]
            json={"job_id": job_a["id"], "resume_id": res_a["id"], "status": "applied"},
        )
    ).json()

    # Bob must receive 404 for every single Alice resource.
    for path in (
        f"/v1/resumes/{res_a['id']}",
        f"/v1/resumes/{res_a['id']}/export-pdf",
        f"/v1/jobs/{job_a['id']}",
        f"/v1/matches/{match_a['id']}",
        f"/v1/drafts/{draft_a['id']}",
        f"/v1/applications/{app_a['id']}",
    ):
        resp = await client.get(path, headers=bob["headers"])  # type: ignore[arg-type]
        assert resp.status_code == 404, f"Isolation failed for GET {path}: got {resp.status_code}"

    # Bob cannot mutate or delete Alice's records.
    assert (await client.delete(f"/v1/resumes/{res_a['id']}", headers=bob["headers"])).status_code == 404  # type: ignore[arg-type]
    assert (await client.delete(f"/v1/jobs/{job_a['id']}", headers=bob["headers"])).status_code == 404  # type: ignore[arg-type]
    assert (await client.patch(f"/v1/applications/{app_a['id']}", headers=bob["headers"], json={"status": "offered"})).status_code == 404  # type: ignore[arg-type]
    assert (await client.post(f"/v1/drafts/{draft_a['id']}/approve", headers=bob["headers"])).status_code == 404  # type: ignore[arg-type]
