import pytest
from httpx import AsyncClient

from tests.conftest import SAMPLE_JOB, SAMPLE_RESUME, register_and_login


@pytest.mark.asyncio
async def test_hybrid_matching_formula_and_eligibility_separation(client: AsyncClient) -> None:
    auth = await register_and_login(client, "match@example.com")
    headers = auth["headers"]

    await client.patch("/v1/profile", headers=headers, json={"graduation_year": 2027})  # type: ignore[arg-type]
    await client.put(
        "/v1/profile/preferences",
        headers=headers,  # type: ignore[arg-type]
        json={"preferred_locations": ["Bengaluru"], "work_modes": ["hybrid", "remote"]},
    )

    resume = (await client.post("/v1/resumes", headers=headers, json={"title": "R1", "raw_text": SAMPLE_RESUME})).json()  # type: ignore[arg-type]
    await client.post(f"/v1/resumes/{resume['id']}/verify", headers=headers, json={"confirm_all": True})  # type: ignore[arg-type]

    strong_job = (await client.post("/v1/jobs", headers=headers, json={"raw_description": SAMPLE_JOB})).json()  # type: ignore[arg-type]
    weak_senior_job = (
        await client.post(
            "/v1/jobs",
            headers=headers,  # type: ignore[arg-type]
            json={
                "raw_description": (
                    "Company: LegacyCorp\nRole: Senior Rust Kernel Architect\nLocation: Tokyo\nWork Mode: Onsite\n"
                    "Graduation Eligibility: Class of 2024\n"
                    "Requirements:\n- Senior 5+ years Rust, C++, Kubernetes, Terraform, Kafka, AWS\n"
                )
            },
        )
    ).json()

    m_strong = (
        await client.post("/v1/matches", headers=headers, json={"resume_id": resume["id"], "job_id": strong_job["id"]})  # type: ignore[arg-type]
    ).json()
    m_weak = (
        await client.post("/v1/matches", headers=headers, json={"resume_id": resume["id"], "job_id": weak_senior_job["id"]})  # type: ignore[arg-type]
    ).json()

    # Exact 50/30/20 weighted formula check
    expected_strong = round(
        m_strong["required_skills_score"] * 0.50
        + m_strong["project_relevance_score"] * 0.30
        + m_strong["preferred_skills_score"] * 0.20,
        1,
    )
    assert abs(m_strong["overall_score"] - expected_strong) <= 0.1
    assert m_strong["overall_score"] > m_weak["overall_score"] + 25
    assert m_strong["eligibility_status"] == "pass"
    assert m_weak["eligibility_status"] == "fail"
    assert m_strong["scoring_rubric_version"] == "v1.0.0"
    assert "NOT a probability" in m_strong["score_disclaimer"]
    assert len(m_strong["evidence_citations"]) > 0
    assert len(m_weak["learning_recommendations"]) > 0


@pytest.mark.asyncio
async def test_tailoring_diff_accept_reject_and_pdf_export(client: AsyncClient) -> None:
    auth = await register_and_login(client, "tailor@example.com")
    headers = auth["headers"]
    resume = (await client.post("/v1/resumes", headers=headers, json={"title": "R1", "raw_text": SAMPLE_RESUME})).json()  # type: ignore[arg-type]
    job = (await client.post("/v1/jobs", headers=headers, json={"raw_description": SAMPLE_JOB})).json()  # type: ignore[arg-type]

    draft_resp = await client.post(
        "/v1/drafts",
        headers=headers,  # type: ignore[arg-type]
        json={"draft_type": "tailored_resume", "resume_id": resume["id"], "job_id": job["id"]},
    )
    assert draft_resp.status_code == 201
    draft = draft_resp.json()
    changes = draft["structured_payload"]["changes"]
    assert len(changes) >= 2
    assert draft["approval_status"] == "pending_review"

    # Export blocked until approved
    blocked = await client.get(f"/v1/drafts/{draft['id']}/export?format=pdf", headers=headers)  # type: ignore[arg-type]
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "approval_required"

    # Accept first change, reject second if present
    decisions = [{"change_id": changes[0]["id"], "status": "accepted"}]
    if len(changes) > 1:
        decisions.append({"change_id": changes[1]["id"], "status": "rejected"})
    upd = await client.patch(f"/v1/drafts/{draft['id']}", headers=headers, json={"change_decisions": decisions})  # type: ignore[arg-type]
    assert upd.status_code == 200
    assert upd.json()["structured_payload"]["changes"][0]["status"] == "accepted"

    # Approve and export PDF
    approved = await client.post(f"/v1/drafts/{draft['id']}/approve", headers=headers)  # type: ignore[arg-type]
    assert approved.status_code == 200
    assert approved.json()["approval_status"] == "approved"

    exported = await client.get(f"/v1/drafts/{draft['id']}/export?format=pdf", headers=headers)  # type: ignore[arg-type]
    assert exported.status_code == 200
    assert exported.content.startswith(b"%PDF-")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "draft_type",
    [
        "cover_letter",
        "internship_email",
        "recruiter_message",
        "linkedin_outreach",
        "interview_followup",
        "hr_inquiry",
    ],
)
async def test_all_assistant_draft_types_require_human_approval(client: AsyncClient, draft_type: str) -> None:
    auth = await register_and_login(client, f"{draft_type}@example.com")
    headers = auth["headers"]
    resume = (await client.post("/v1/resumes", headers=headers, json={"title": "R1", "raw_text": SAMPLE_RESUME})).json()  # type: ignore[arg-type]
    job = (await client.post("/v1/jobs", headers=headers, json={"raw_description": SAMPLE_JOB})).json()  # type: ignore[arg-type]

    d = await client.post(
        "/v1/drafts",
        headers=headers,  # type: ignore[arg-type]
        json={"draft_type": draft_type, "resume_id": resume["id"], "job_id": job["id"], "recipient_name": "Sam"},
    )
    assert d.status_code == 201
    did = d.json()["id"]
    assert d.json()["approval_status"] == "pending_review"
    assert (await client.get(f"/v1/drafts/{did}/export?format=txt", headers=headers)).status_code == 409  # type: ignore[arg-type]
    assert (await client.post(f"/v1/drafts/{did}/approve", headers=headers)).status_code == 200  # type: ignore[arg-type]
    ok = await client.get(f"/v1/drafts/{did}/export?format=txt", headers=headers)  # type: ignore[arg-type]
    assert ok.status_code == 200
    assert "Acme Cloud" in ok.text


@pytest.mark.asyncio
async def test_applications_idempotency_history_and_real_analytics(client: AsyncClient) -> None:
    auth = await register_and_login(client, "tracker@example.com")
    headers = auth["headers"]

    resume = (await client.post("/v1/resumes", headers=headers, json={"title": "R1", "raw_text": SAMPLE_RESUME})).json()  # type: ignore[arg-type]
    job = (await client.post("/v1/jobs", headers=headers, json={"raw_description": SAMPLE_JOB})).json()  # type: ignore[arg-type]
    match = (await client.post("/v1/matches", headers=headers, json={"resume_id": resume["id"], "job_id": job["id"]})).json()  # type: ignore[arg-type]

    # Idempotent POST returns same record on retry
    idem_headers = {**headers, "Idempotency-Key": "idem-abc-123"}  # type: ignore[dict-item]
    a1 = await client.post(
        "/v1/applications",
        headers=idem_headers,
        json={"job_id": job["id"], "resume_id": resume["id"], "match_id": match["id"], "status": "saved"},
    )
    a2 = await client.post(
        "/v1/applications",
        headers=idem_headers,
        json={"job_id": job["id"], "resume_id": resume["id"], "match_id": match["id"], "status": "saved"},
    )
    assert a1.status_code == 201 and a2.status_code == 201
    assert a1.json()["id"] == a2.json()["id"]

    # Duplicate without idempotency key returns 409
    dup = await client.post("/v1/applications", headers=headers, json={"job_id": job["id"], "status": "applied"})  # type: ignore[arg-type]
    assert dup.status_code == 409

    # Status transitions append event history
    aid = a1.json()["id"]
    await client.patch(f"/v1/applications/{aid}", headers=headers, json={"status": "applied", "status_note": "Submitted via portal"})  # type: ignore[arg-type]
    upd = await client.patch(f"/v1/applications/{aid}", headers=headers, json={"status": "interview", "status_note": "Phone screen booked"})  # type: ignore[arg-type]
    assert upd.status_code == 200
    assert upd.json()["status"] == "interview"
    assert len(upd.json()["events"]) == 3

    # Real analytics reflect exact DB counts
    analytics = await client.get("/v1/analytics", headers=headers)  # type: ignore[arg-type]
    assert analytics.status_code == 200
    a = analytics.json()
    assert a["total_applications"] == 1
    assert a["interviews"] == 1
    assert a["offers"] == 0
    assert a["rejections"] == 0
    assert a["average_match_score"] == match["overall_score"]
    assert a["total_jobs_saved"] == 1
    assert a["total_resumes"] == 1
