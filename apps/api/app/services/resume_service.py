import re
import uuid
from datetime import UTC, datetime

from app.core.config import Settings
from app.core.errors import AppError
from app.models.entities import EvidenceChunk, Profile, Resume
from app.repositories.career_repo import CareerRepository
from app.schemas.resume import (
    ExtractedResumeData,
    ResumeQualityReport,
    SkillCategoryGroup,
)
from app.services.gemini_adapter import PROMPT_VERSION, GeminiProviderAdapter
from app.services.skill_taxonomy import (
    canonicalize_skill_name,
    categorize_skills,
    extract_skills_from_text,
)


def compute_quality_report(data: ExtractedResumeData, raw_text: str) -> ResumeQualityReport:
    missing: list[str] = []
    recs: list[str] = []
    strengths: list[str] = []

    completeness = 0
    if data.summary:
        completeness += 15
        strengths.append("Includes a concise professional summary.")
    else:
        missing.append("Professional summary")
        recs.append("Add a 2–3 line role-targeted summary grounded in verified work.")

    if len(data.technical_skills) >= 6:
        completeness += 20
        strengths.append(f"Lists {len(data.technical_skills)} recognized technical skills.")
    elif data.technical_skills:
        completeness += 10
        recs.append("List core languages, frameworks, databases, and testing tools clearly.")
    else:
        missing.append("Technical skills")
        recs.append("Add a categorized Technical Skills section.")

    if data.education:
        completeness += 15
    else:
        missing.append("Education")
        recs.append("Include institution, degree, and graduation year.")

    if data.work_experience or data.internships:
        completeness += 25
        strengths.append("Includes experience/internship history.")
    else:
        missing.append("Work experience or internships")
        recs.append("Add internships, TA/research roles, or open-source engineering contributions.")

    if data.projects:
        completeness += 20
        strengths.append(f"Highlights {len(data.projects)} project(s).")
    else:
        missing.append("Projects")
        recs.append("Add 2–3 technical projects with stack, architecture choices, and outcomes.")

    if data.certifications or data.achievements:
        completeness += 5

    # Impact score: measurable verified metrics + action verbs
    metric_count = len(data.verified_metrics)
    action_verbs = re.findall(
        r"\b(?:built|designed|implemented|reduced|improved|optimized|deployed|automated|architected|scaled|migrated|tested)\b",
        raw_text.lower(),
    )
    impact = min(100, metric_count * 18 + min(40, len(set(action_verbs)) * 6))
    if metric_count >= 2:
        strengths.append(f"Contains {metric_count} quantified outcome statement(s) to verify.")
    else:
        recs.append("Quantify impact only with real measurements (latency, test coverage, throughput, users).")

    # Formatting score
    formatting = 65
    bullet_lines = sum(1 for ln in raw_text.splitlines() if ln.strip().startswith(("•", "-", "*")))
    if bullet_lines >= 4:
        formatting += 15
    else:
        recs.append("Use consistent bullet points under experience and project entries for ATS readability.")
    word_count = len(raw_text.split())
    if 180 <= word_count <= 950:
        formatting += 20
        strengths.append("Length is well suited for a 1–2 page SDE résumé.")
    elif word_count < 180:
        recs.append("Expand project descriptions with concrete technical details and your specific contributions.")
    else:
        recs.append("Tighten phrasing to stay concise (ideally 1 page for early-career, up to 2 pages otherwise).")
    formatting = min(100, formatting)

    overall = round(completeness * 0.45 + impact * 0.30 + formatting * 0.25)

    # Keyword suggestions based on common SDE role expectations absent from resume
    baseline_sde = [
        "Docker",
        "GitHub Actions",
        "Pytest",
        "PostgreSQL",
        "REST API",
        "System Design",
        "Data Structures & Algorithms",
        "Git",
        "OAuth/JWT",
    ]
    existing_lower = {s.lower() for s in data.technical_skills}
    keyword_suggestions = [k for k in baseline_sde if k.lower() not in existing_lower][:6]

    return ResumeQualityReport(
        overall_score=overall,
        completeness_score=min(100, completeness),
        impact_score=impact,
        formatting_score=formatting,
        missing_sections=missing,
        formatting_recommendations=recs,
        keyword_suggestions=keyword_suggestions,
        strengths=strengths,
    )


def build_evidence_chunks(
    resume_id: uuid.UUID,
    user_id: uuid.UUID,
    data: ExtractedResumeData,
    *,
    verified: bool,
) -> list[dict[str, object]]:
    chunks: list[dict[str, object]] = []

    if data.summary:
        chunks.append(
            {
                "user_id": user_id,
                "resume_id": resume_id,
                "chunk_type": "summary",
                "title": "Professional Summary",
                "content": data.summary,
                "extracted_skills": extract_skills_from_text(data.summary),
                "metadata_json": {},
                "is_verified": verified,
            }
        )

    if data.technical_skills:
        chunks.append(
            {
                "user_id": user_id,
                "resume_id": resume_id,
                "chunk_type": "skill",
                "title": "Technical Skills",
                "content": ", ".join(data.technical_skills),
                "extracted_skills": list(data.technical_skills),
                "metadata_json": {"categories": [g.model_dump() for g in data.skill_categories]},
                "is_verified": verified,
            }
        )

    for proj in data.projects:
        parts = [proj.name]
        if proj.summary:
            parts.append(proj.summary)
        if proj.tech_stack:
            parts.append(f"Tech: {', '.join(proj.tech_stack)}")
        parts.extend(proj.bullets)
        text = " | ".join(p for p in parts if p)
        skills = sorted(set(proj.tech_stack + extract_skills_from_text(text)))
        chunks.append(
            {
                "user_id": user_id,
                "resume_id": resume_id,
                "chunk_type": "project",
                "title": proj.name or "Project",
                "content": text,
                "extracted_skills": skills,
                "metadata_json": {"url": proj.url, "metrics": proj.metrics, "tech_stack": proj.tech_stack},
                "is_verified": verified or proj.verified,
            }
        )

    for exp in data.work_experience:
        text = f"{exp.role} at {exp.company} ({exp.start_date} - {exp.end_date}). " + " ".join(exp.bullets)
        skills = sorted(set(exp.skills + extract_skills_from_text(text)))
        chunks.append(
            {
                "user_id": user_id,
                "resume_id": resume_id,
                "chunk_type": "experience",
                "title": f"{exp.role} — {exp.company}".strip(" —"),
                "content": text.strip(),
                "extracted_skills": skills,
                "metadata_json": {"company": exp.company, "role": exp.role, "employment_type": exp.employment_type},
                "is_verified": verified or exp.verified,
            }
        )

    for intern in data.internships:
        text = f"{intern.role} at {intern.company} ({intern.start_date} - {intern.end_date}). " + " ".join(intern.bullets)
        skills = sorted(set(intern.skills + extract_skills_from_text(text)))
        chunks.append(
            {
                "user_id": user_id,
                "resume_id": resume_id,
                "chunk_type": "internship",
                "title": f"{intern.role} — {intern.company}".strip(" —"),
                "content": text.strip(),
                "extracted_skills": skills,
                "metadata_json": {"company": intern.company, "role": intern.role, "employment_type": "internship"},
                "is_verified": verified or intern.verified,
            }
        )

    for edu in data.education:
        text = f"{edu.degree} at {edu.institution}" + (f" ({edu.graduation_year})" if edu.graduation_year else "")
        if edu.gpa:
            text += f" GPA: {edu.gpa}"
        chunks.append(
            {
                "user_id": user_id,
                "resume_id": resume_id,
                "chunk_type": "education",
                "title": edu.institution or "Education",
                "content": text,
                "extracted_skills": [],
                "metadata_json": {"graduation_year": edu.graduation_year, "gpa": edu.gpa},
                "is_verified": verified or edu.verified,
            }
        )

    for cert in data.certifications:
        text = f"{cert.name}" + (f" — {cert.issuer}" if cert.issuer else "") + (f" ({cert.year})" if cert.year else "")
        chunks.append(
            {
                "user_id": user_id,
                "resume_id": resume_id,
                "chunk_type": "certification",
                "title": cert.name or "Certification",
                "content": text,
                "extracted_skills": extract_skills_from_text(text),
                "metadata_json": {},
                "is_verified": verified or cert.verified,
            }
        )

    for ach in data.achievements:
        chunks.append(
            {
                "user_id": user_id,
                "resume_id": resume_id,
                "chunk_type": "achievement",
                "title": "Achievement",
                "content": ach,
                "extracted_skills": extract_skills_from_text(ach),
                "metadata_json": {},
                "is_verified": verified,
            }
        )

    return chunks


class ResumeService:
    def __init__(self, repo: CareerRepository, ai: GeminiProviderAdapter, settings: Settings) -> None:
        self.repo = repo
        self.ai = ai
        self.settings = settings

    async def create_resume(
        self,
        *,
        profile: Profile,
        title: str,
        raw_text: str,
        source_type: str,
        original_filename: str | None = None,
        storage_key: str | None = None,
        is_primary: bool = False,
        use_ai_extraction: bool = True,
    ) -> Resume:
        allow_remote = bool(use_ai_extraction and profile.ai_consent_granted)
        ai_res = await self.ai.extract_resume(raw_text, allow_remote=allow_remote)
        parsed = ai_res.data
        # Ensure skill categories stay synchronized
        parsed.technical_skills = sorted({canonicalize_skill_name(s) for s in parsed.technical_skills if s.strip()})
        parsed.skill_categories = [
            SkillCategoryGroup.model_validate(g) for g in categorize_skills(parsed.technical_skills)
        ]
        quality = compute_quality_report(parsed, raw_text)

        existing = await self.repo.list_resumes(profile.id)
        if is_primary or not existing:
            await self.repo.clear_primary_resumes(profile.id)
            is_primary = True

        resume = Resume(
            user_id=profile.id,
            title=title.strip()[:200],
            version=1,
            is_primary=is_primary,
            source_type=source_type,
            original_filename=original_filename,
            storage_key=storage_key,
            raw_text=raw_text,
            parsed_data=parsed.model_dump(),
            quality_report=quality.model_dump(),
            is_verified=False,
            prompt_injection_flags=ai_res.prompt_injection_flags,
            model_version=ai_res.model_version,
        )
        self.repo.db.add(resume)
        await self.repo.db.flush()

        await self._reindex_chunks(resume, parsed, verified=False, allow_remote=allow_remote)
        await self.repo.record_analysis_run(
            user_id=profile.id,
            run_type="resume_parse",
            target_id=resume.id,
            model_version=ai_res.model_version,
            prompt_version=PROMPT_VERSION,
            embedding_model=resume.embedding_model,
            embedding_dim=resume.embedding_dim,
            status="fallback" if ai_res.used_fallback else "succeeded",
            latency_ms=ai_res.latency_ms,
            error_summary=ai_res.error_summary,
            metadata_json={"prompt_injection_flags": len(ai_res.prompt_injection_flags)},
        )
        await self.repo.db.commit()
        loaded = await self.repo.get_resume(profile.id, resume.id)
        assert loaded is not None
        return loaded

    async def _reindex_chunks(
        self,
        resume: Resume,
        parsed: ExtractedResumeData,
        *,
        verified: bool,
        allow_remote: bool,
    ) -> None:
        await self.repo.delete_resume_chunks(resume.user_id, resume.id)
        chunk_dicts = build_evidence_chunks(resume.id, resume.user_id, parsed, verified=verified)
        texts = [str(c["content"]) for c in chunk_dicts]
        vectors, emb_model, _used_fb = await self.ai.embed_texts(texts, allow_remote=allow_remote)
        for c_dict, vec in zip(chunk_dicts, vectors, strict=False):
            chunk = EvidenceChunk(
                **c_dict,
                embedding=vec,
                embedding_model=emb_model,
                embedding_dim=len(vec),
            )
            self.repo.db.add(chunk)
        resume.embedding_model = emb_model
        resume.embedding_dim = self.settings.embedding_dimension

    async def update_resume(
        self,
        *,
        profile: Profile,
        resume_id: uuid.UUID,
        title: str | None = None,
        raw_text: str | None = None,
        is_primary: bool | None = None,
        parsed_data: ExtractedResumeData | None = None,
        reanalyze: bool = False,
    ) -> Resume:
        resume = await self.repo.get_resume(profile.id, resume_id)
        if resume is None:
            raise AppError("not_found", "Résumé not found.", 404)

        if title is not None:
            resume.title = title.strip()[:200]
        if raw_text is not None:
            resume.raw_text = raw_text
        if is_primary:
            await self.repo.clear_primary_resumes(profile.id)
            resume.is_primary = True
        elif is_primary is False:
            resume.is_primary = False

        current_parsed = ExtractedResumeData.model_validate(resume.parsed_data or {})
        if parsed_data is not None:
            parsed_data.technical_skills = sorted(
                {canonicalize_skill_name(s) for s in parsed_data.technical_skills if s.strip()}
            )
            parsed_data.skill_categories = [
                SkillCategoryGroup.model_validate(g) for g in categorize_skills(parsed_data.technical_skills)
            ]
            current_parsed = parsed_data
        elif reanalyze:
            ai_res = await self.ai.extract_resume(
                resume.raw_text, allow_remote=profile.ai_consent_granted
            )
            current_parsed = ai_res.data
            resume.model_version = ai_res.model_version
            resume.prompt_injection_flags = ai_res.prompt_injection_flags
            resume.is_verified = False

        quality = compute_quality_report(current_parsed, resume.raw_text)
        resume.parsed_data = current_parsed.model_dump()
        resume.quality_report = quality.model_dump()

        if parsed_data is not None or raw_text is not None or reanalyze:
            await self._reindex_chunks(
                resume,
                current_parsed,
                verified=resume.is_verified,
                allow_remote=profile.ai_consent_granted,
            )

        await self.repo.db.commit()
        loaded = await self.repo.get_resume(profile.id, resume.id)
        assert loaded is not None
        return loaded

    async def verify_resume(
        self,
        *,
        profile: Profile,
        resume_id: uuid.UUID,
        confirm_all: bool,
        parsed_data: ExtractedResumeData | None = None,
    ) -> Resume:
        resume = await self.repo.get_resume(profile.id, resume_id)
        if resume is None:
            raise AppError("not_found", "Résumé not found.", 404)

        data = parsed_data or ExtractedResumeData.model_validate(resume.parsed_data or {})
        if confirm_all:
            for edu in data.education:
                edu.verified = True
            for exp in data.work_experience:
                exp.verified = True
            for intern in data.internships:
                intern.verified = True
            for proj in data.projects:
                proj.verified = True
            for cert in data.certifications:
                cert.verified = True
        resume.parsed_data = data.model_dump()
        resume.quality_report = compute_quality_report(data, resume.raw_text).model_dump()
        resume.is_verified = True
        resume.verified_at = datetime.now(UTC)

        await self._reindex_chunks(
            resume,
            data,
            verified=True,
            allow_remote=profile.ai_consent_granted,
        )
        await self.repo.db.commit()
        loaded = await self.repo.get_resume(profile.id, resume.id)
        assert loaded is not None
        return loaded

    async def create_version(
        self,
        *,
        profile: Profile,
        source_resume_id: uuid.UUID,
        title: str | None = None,
    ) -> Resume:
        source = await self.repo.get_resume(profile.id, source_resume_id)
        if source is None:
            raise AppError("not_found", "Source résumé not found.", 404)

        existing = await self.repo.list_resumes(profile.id)
        root_id = source.parent_resume_id or source.id
        max_ver = max(
            (r.version for r in existing if r.id == root_id or r.parent_resume_id == root_id),
            default=source.version,
        )
        clone = Resume(
            user_id=profile.id,
            title=title or f"{source.title} (v{max_ver + 1})",
            version=max_ver + 1,
            parent_resume_id=root_id,
            is_primary=False,
            source_type=source.source_type,
            original_filename=source.original_filename,
            storage_key=source.storage_key,
            raw_text=source.raw_text,
            parsed_data=source.parsed_data,
            quality_report=source.quality_report,
            is_verified=source.is_verified,
            verified_at=source.verified_at,
            model_version=source.model_version,
            embedding_model=source.embedding_model,
            embedding_dim=source.embedding_dim,
        )
        self.repo.db.add(clone)
        await self.repo.db.flush()
        parsed = ExtractedResumeData.model_validate(clone.parsed_data or {})
        await self._reindex_chunks(clone, parsed, verified=clone.is_verified, allow_remote=False)
        await self.repo.db.commit()
        loaded = await self.repo.get_resume(profile.id, clone.id)
        assert loaded is not None
        return loaded
