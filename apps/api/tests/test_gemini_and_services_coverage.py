import types as pytypes

import pytest

from app.core.config import Settings
from app.core.errors import AppError
from app.core.storage import LocalPrivateStorage
from app.schemas.job import ExtractedJobData
from app.schemas.resume import (
    CertificationItem,
    EducationItem,
    ExperienceItem,
    ExtractedResumeData,
    ProjectItem,
)
from app.services.gemini_adapter import (
    GeminiProviderAdapter,
    deterministic_parse_job,
    deterministic_parse_resume,
)
from app.services.pdf_service import extract_text_from_pdf
from app.services.resume_service import compute_quality_report
from app.services.skill_taxonomy import (
    canonicalize_skill_name,
    categorize_skills,
    cosine_similarity,
    deterministic_embed_text,
    extract_skills_from_text,
    normalize_skill_key,
)


def test_skill_taxonomy_edge_cases() -> None:
    assert normalize_skill_key("Next.js") == "nextjs"
    assert normalize_skill_key("Golang") == "go"
    assert canonicalize_skill_name("psql") == "PostgreSQL"
    assert "C++" in extract_skills_from_text("Built engines in C++ and Go with PostgreSQL.")
    assert "TypeScript" in extract_skills_from_text("Experienced with TS and ReactJS.")
    assert extract_skills_from_text("path/to/file.py") == [] or "Python" in extract_skills_from_text("file.py")
    assert cosine_similarity([], [1.0]) == 0.0
    assert cosine_similarity([0.0, 0.0], [1.0, 0.0]) == 0.0
    assert cosine_similarity(deterministic_embed_text(""), deterministic_embed_text("python")) == 0.0
    cats = categorize_skills(["Python", "PostgreSQL", "Docker", "CustomInternalTool"])
    assert any(c["category"] == "Other Skills" for c in cats)


def test_quality_report_missing_and_rich_resume() -> None:
    sparse = ExtractedResumeData()
    rep = compute_quality_report(sparse, "Short text")
    assert rep.overall_score < 40
    assert "Professional summary" in rep.missing_sections
    assert "Projects" in rep.missing_sections

    rich = ExtractedResumeData(
        summary="Experienced backend engineer.",
        technical_skills=["Python", "FastAPI", "PostgreSQL", "Docker", "SQL", "Git", "Pytest"],
        education=[EducationItem(institution="Uni", degree="B.Tech", graduation_year=2027)],
        work_experience=[ExperienceItem(company="Acme", role="SDE", bullets=["Built APIs"])],
        projects=[ProjectItem(name="App", tech_stack=["Python"], bullets=["Shipped feature"])],
        certifications=[CertificationItem(name="AWS Cloud")],
        verified_metrics=["Cut latency by 40%", "Handled 1000 req/s"],
    )
    long_text = "• Built designed implemented reduced improved optimized deployed automated architected scaled " * 28
    rep_rich = compute_quality_report(rich, long_text)
    assert rep_rich.overall_score >= 85
    assert rep_rich.missing_sections == []


def test_pdf_service_rejects_corrupt_bytes() -> None:
    with pytest.raises(AppError) as exc_info:
        extract_text_from_pdf(b"not-a-valid-pdf")
    assert exc_info.value.code == "pdf_parse_failed"


@pytest.mark.asyncio
async def test_local_storage_put_get_delete(tmp_path) -> None:
    store = LocalPrivateStorage(str(tmp_path / "private"))
    key = await store.put_object("user1/doc.pdf", b"%PDF-1.4 hello")
    assert await store.get_object(key) == b"%PDF-1.4 hello"
    await store.delete_object(key)
    with pytest.raises(AppError) as exc_info:
        await store.get_object(key)
    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_gemini_adapter_mocked_remote_json_embed_and_text(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(
        app_env="test",
        gemini_api_key="AIzaMockTestKey1234567890",
        gemini_max_retries=1,
        embedding_dimension=768,
    )
    adapter = GeminiProviderAdapter(settings)

    class _FakeModels:
        def generate_content(self, *, model: str, contents: str, config):
            _ = (model, contents, config)
            if "Extract structured résumé" in contents:
                return pytypes.SimpleNamespace(
                    text='```json\n{"summary":"Test","technical_skills":["python","pgvector"],"education":[],"work_experience":[],"internships":[],"projects":[],"certifications":[],"achievements":[],"verified_metrics":[]}\n```'
                )
            if "Extract structured job" in contents:
                return pytypes.SimpleNamespace(
                    text=ExtractedJobData(
                        company_name="MockCorp",
                        title="AI Engineer",
                        required_skills=["Python", "pgvector"],
                        preferred_skills=["Docker"],
                        work_mode="remote",
                    ).model_dump_json()
                )
            return pytypes.SimpleNamespace(text="Grounded cover letter body.")

        def embed_content(self, *, model: str, contents: list[str], config):
            _ = (model, config)
            return pytypes.SimpleNamespace(
                embeddings=[pytypes.SimpleNamespace(values=[0.01] * 768) for _ in contents]
            )

    adapter._client = pytypes.SimpleNamespace(models=_FakeModels())

    r_res = await adapter.extract_resume("Python pgvector engineer", allow_remote=True)
    assert r_res.used_fallback is False
    assert "Python" in r_res.data.technical_skills

    j_res = await adapter.extract_job("MockCorp AI Engineer remote", allow_remote=True)
    assert j_res.used_fallback is False
    assert j_res.data.company_name == "MockCorp"

    vecs, emb_model, fb = await adapter.embed_texts(["hello", "world"], allow_remote=True)
    assert fb is False and len(vecs) == 2 and len(vecs[0]) == 768
    assert emb_model == settings.gemini_embedding_model

    txt_res = await adapter.generate_draft_text(prompt="Write letter", fallback_text="fb", allow_remote=True)
    assert txt_res.used_fallback is False
    assert txt_res.data == "Grounded cover letter body."


def test_deterministic_parsers_handle_edge_cases() -> None:
    parsed_j = deterministic_parse_job(
        "Backend Engineer at BetaSoft\nCompensation: $100k - $120k\nLocation: NYC\n"
        "Requirements:\n- Python, SQL\nNice to have:\n- Docker, AWS\nApply via company careers portal"
    )
    assert parsed_j.company_name == "BetaSoft"
    assert parsed_j.compensation_min == 100000
    assert parsed_j.compensation_max == 120000
    assert parsed_j.application_method == "Company Careers Portal"

    parsed_r = deterministic_parse_resume(
        "Projects\nCoolTool | Python, FastAPI | https://github.com/example/cool\n"
        "• Built endpoint with 120ms latency.\nCertifications\n• AWS CCP"
    )
    assert parsed_r.projects and parsed_r.projects[0].url == "https://github.com/example/cool"
    assert parsed_r.certifications
