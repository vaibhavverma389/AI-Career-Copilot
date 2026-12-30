import re
import uuid
from datetime import UTC, datetime

from app.core.errors import AppError
from app.core.security import neutralize_untrusted_text
from app.models.entities import Draft, EvidenceChunk, Job, Match, Profile, Resume
from app.repositories.career_repo import CareerRepository
from app.schemas.common import DraftType
from app.schemas.draft import DraftDecisionPatch, TailoringChangeItem, TailoringPayload
from app.schemas.resume import ExtractedResumeData
from app.services.gemini_adapter import PROMPT_VERSION, GeminiProviderAdapter
from app.services.matching_service import MatchingService
from app.services.skill_taxonomy import (
    cosine_similarity,
    deterministic_embed_text,
    extract_skills_from_text,
    normalize_skill_key,
)


def validate_generated_claims_against_facts(
    generated_text: str,
    source_resume_text: str,
    allowed_skills: set[str],
) -> tuple[bool, list[str]]:
    """
    Guardrail checking that generated bullets/drafts do not fabricate metrics
    or introduce skills unsupported by the verified résumé.
    """
    warnings: list[str] = []
    # Check numeric metrics (e.g., 42%, 120ms, 5x)
    metric_re = re.compile(r"\b\d+(?:\.\d+)?\s*(?:%|ms\b|x\b|k\+|m\+|req/s\b|rps\b)", re.IGNORECASE)
    source_metrics = {m.lower().replace(" ", "") for m in metric_re.findall(source_resume_text)}
    for m in metric_re.findall(generated_text):
        norm = m.lower().replace(" ", "")
        if norm not in source_metrics:
            warnings.append(f"Unverified metric detected: '{m}' is not present in your source résumé.")

    # Check technical skills mentioned
    gen_skills = extract_skills_from_text(generated_text)
    allowed_keys = {normalize_skill_key(s) for s in allowed_skills}
    for s in gen_skills:
        if normalize_skill_key(s) not in allowed_keys:
            warnings.append(f"Skill '{s}' is not verified on your résumé — confirm before keeping.")

    return len(warnings) == 0, warnings


def _retrieve_top_chunks(resume: Resume, job: Job, top_k: int = 5) -> list[EvidenceChunk]:
    chunks = [c for c in (resume.chunks or []) if c.is_verified] or list(resume.chunks or [])
    if not chunks:
        return []
    dim = resume.embedding_dim or 768
    job_vec = deterministic_embed_text(job.raw_description, dim=dim)
    scored: list[tuple[float, EvidenceChunk]] = []
    for c in chunks:
        c_vec = c.embedding or deterministic_embed_text(c.content, dim=dim)
        sim = cosine_similarity(job_vec, c_vec)
        if c.chunk_type in ("project", "experience", "internship"):
            sim += 0.1
        scored.append((sim, c))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [c for _, c in scored[:top_k]]


class DraftService:
    def __init__(
        self,
        repo: CareerRepository,
        ai: GeminiProviderAdapter,
        matching_service: MatchingService,
    ) -> None:
        self.repo = repo
        self.ai = ai
        self.matching = matching_service

    async def create_draft(
        self,
        *,
        profile: Profile,
        draft_type: DraftType,
        resume_id: uuid.UUID,
        job_id: uuid.UUID,
        match_id: uuid.UUID | None = None,
        recipient_name: str | None = None,
        custom_context: str | None = None,
        tone: str = "professional",
    ) -> Draft:
        resume = await self.repo.get_resume(profile.id, resume_id)
        if resume is None:
            raise AppError("not_found", "Résumé not found.", 404)
        job = await self.repo.get_job(profile.id, job_id)
        if job is None:
            raise AppError("not_found", "Job not found.", 404)

        match: Match | None = None
        if match_id:
            match = await self.repo.get_match(profile.id, match_id)
        if match is None:
            match = await self.matching.compute_match(profile=profile, resume_id=resume_id, job_id=job_id)

        top_chunks = _retrieve_top_chunks(resume, job, top_k=6)
        parsed = ExtractedResumeData.model_validate(resume.parsed_data or {})
        allowed_skills = set(parsed.technical_skills) | set(extract_skills_from_text(resume.raw_text))

        if draft_type == "tailored_resume":
            return await self._create_tailored_resume_draft(
                profile=profile,
                resume=resume,
                job=job,
                match=match,
                top_chunks=top_chunks,
                parsed=parsed,
                allowed_skills=allowed_skills,
            )

        return await self._create_assistant_draft(
            profile=profile,
            draft_type=draft_type,
            resume=resume,
            job=job,
            match=match,
            top_chunks=top_chunks,
            parsed=parsed,
            allowed_skills=allowed_skills,
            recipient_name=recipient_name,
            custom_context=custom_context,
            tone=tone,
        )

    async def _create_tailored_resume_draft(
        self,
        *,
        profile: Profile,
        resume: Resume,
        job: Job,
        match: Match,
        top_chunks: list[EvidenceChunk],
        parsed: ExtractedResumeData,
        allowed_skills: set[str],
    ) -> Draft:
        proj_chunks = [c for c in top_chunks if c.chunk_type in ("project", "experience", "internship")]
        selected_projects = [c.title for c in proj_chunks[:3]]
        matched_str = ", ".join(match.matched_skills[:6]) or "software engineering fundamentals"
        candidate_headline = f"Targeting {job.title} at {job.company_name}"

        summary_orig = parsed.summary or "(No summary on original résumé)"
        summary_suggested = (
            f"Software engineer focused on {matched_str}. "
            f"{'Hands-on background building ' + selected_projects[0] + '. ' if selected_projects else ''}"
            f"Applying for {job.title} at {job.company_name} with verified résumé evidence."
        )

        changes: list[TailoringChangeItem] = [
            TailoringChangeItem(
                id="summary-1",
                section="summary",
                target_name="Professional Summary",
                original_text=summary_orig,
                suggested_text=summary_suggested,
                rationale=f"Aligns opening summary with matched skills ({matched_str}) for {job.title}.",
                evidence_chunk_ids=[str(c.id) for c in top_chunks[:2]],
                evidence_excerpt=(top_chunks[0].content[:180] if top_chunks else ""),
                status="pending",
            )
        ]

        # Suggest fact-preserving bullet tightening for top relevant project/experience bullets
        matched_set = {s.lower() for s in match.matched_skills}
        change_idx = 1
        for proj in parsed.projects[:3]:
            chunk_ref = next((c for c in proj_chunks if c.title == proj.name), None)
            if not proj.bullets:
                continue
            orig_b = proj.bullets[0]
            relevant_stack = [t for t in proj.tech_stack if t.lower() in matched_set]
            stack_note = f" using {', '.join(relevant_stack[:3])}" if relevant_stack else ""
            if relevant_stack and not any(t.lower() in orig_b.lower() for t in relevant_stack[:2]):
                suggested_b = f"{orig_b.rstrip('.')} (implemented{stack_note})."
            else:
                suggested_b = f"{orig_b.rstrip('.')}, directly supporting {job.title} engineering goals."
            changes.append(
                TailoringChangeItem(
                    id=f"proj-{change_idx}",
                    section="project",
                    target_name=proj.name,
                    original_text=orig_b,
                    suggested_text=suggested_b,
                    rationale=(
                        f"Highlights verified stack overlap ({', '.join(relevant_stack) or 'project work'}) "
                        "without adding unverified metrics or claims."
                    ),
                    evidence_chunk_ids=[str(chunk_ref.id)] if chunk_ref else [],
                    evidence_excerpt=(chunk_ref.content[:180] if chunk_ref else orig_b[:180]),
                    status="pending",
                )
            )
            change_idx += 1

        for exp in [*parsed.work_experience, *parsed.internships][:2]:
            chunk_ref = next((c for c in proj_chunks if exp.company and exp.company in c.title), None)
            if not exp.bullets:
                continue
            orig_b = exp.bullets[0]
            suggested_b = f"{orig_b.rstrip('.')}. Relevant to {job.company_name}'s {job.title} requirements."
            changes.append(
                TailoringChangeItem(
                    id=f"exp-{change_idx}",
                    section="experience",
                    target_name=f"{exp.role} — {exp.company}".strip(" —"),
                    original_text=orig_b,
                    suggested_text=suggested_b,
                    rationale="Emphasizes transferability of verified role experience to the target JD.",
                    evidence_chunk_ids=[str(chunk_ref.id)] if chunk_ref else [],
                    evidence_excerpt=(chunk_ref.content[:180] if chunk_ref else orig_b[:180]),
                    status="pending",
                )
            )
            change_idx += 1

        combined_suggested = " ".join(c.suggested_text for c in changes)
        fc_ok, fc_warnings = validate_generated_claims_against_facts(
            combined_suggested, resume.raw_text, allowed_skills
        )

        # Missing keywords clearly separated as learning/addition suggestions only IF candidate actually knows them
        keyword_recs = match.missing_skills[:8]
        payload = TailoringPayload(
            selected_projects=selected_projects,
            keyword_recommendations=keyword_recs,
            summary_suggestion=summary_suggested,
            changes=changes,
            fact_check_passed=fc_ok,
            fact_check_warnings=fc_warnings,
        )

        citations = [
            {
                "chunk_id": str(c.id),
                "chunk_type": c.chunk_type,
                "title": c.title,
                "excerpt": c.content[:200],
            }
            for c in top_chunks
        ]

        model_ver = match.model_version
        draft = Draft(
            user_id=profile.id,
            resume_id=resume.id,
            job_id=job.id,
            match_id=match.id,
            draft_type="tailored_resume",
            title=f"Tailored Résumé — {job.title} @ {job.company_name}"[:240],
            content=f"{candidate_headline}\n\nSummary:\n{summary_suggested}",
            structured_payload=payload.model_dump(),
            citations=citations,
            approval_status="pending_review",
            model_version=model_ver,
            used_fallback=match.used_fallback,
        )
        self.repo.db.add(draft)
        await self.repo.db.flush()
        await self.repo.record_analysis_run(
            user_id=profile.id,
            run_type="tailoring",
            target_id=draft.id,
            model_version=model_ver,
            prompt_version=PROMPT_VERSION,
            status="fallback" if match.used_fallback else "succeeded",
            latency_ms=12.0,
            metadata_json={"changes_count": len(changes), "fact_check_passed": fc_ok},
        )
        await self.repo.db.commit()
        await self.repo.db.refresh(draft)
        return draft

    async def _create_assistant_draft(
        self,
        *,
        profile: Profile,
        draft_type: DraftType,
        resume: Resume,
        job: Job,
        match: Match,
        top_chunks: list[EvidenceChunk],
        parsed: ExtractedResumeData,
        allowed_skills: set[str],
        recipient_name: str | None,
        custom_context: str | None,
        tone: str,
    ) -> Draft:
        sender_name = profile.full_name or "Your Name"
        recipient = recipient_name or "Hiring Team"
        matched_list = ", ".join(match.matched_skills[:5]) or "full-stack engineering"
        top_proj_text = ""
        if parsed.projects:
            p0 = parsed.projects[0]
            top_proj_text = f"In my project '{p0.name}', I worked with {', '.join(p0.tech_stack[:4]) or 'modern tools'}"
            if p0.bullets:
                top_proj_text += f" ({p0.bullets[0][:140]})"
            top_proj_text += "."

        fallback_templates: dict[str, str] = {
            "cover_letter": (
                f"Dear {recipient},\n\n"
                f"I am writing to express my interest in the {job.title} role at {job.company_name}. "
                f"My verified background includes experience with {matched_list}. {top_proj_text}\n\n"
                f"I am particularly excited about the engineering challenges described in this role "
                f"and would welcome the opportunity to contribute while continuing to grow alongside the team.\n\n"
                f"Thank you for your time and consideration.\n\n"
                f"Best regards,\n{sender_name}\n{profile.email}"
            ),
            "internship_email": (
                f"Subject: Application for {job.title} — {sender_name}\n\n"
                f"Hi {recipient},\n\n"
                f"I recently reviewed the {job.title} posting at {job.company_name} and wanted to share my application. "
                f"I have hands-on experience in {matched_list}. {top_proj_text}\n\n"
                f"I have attached my résumé for review and would appreciate any opportunity to speak further.\n\n"
                f"Best,\n{sender_name}\n{profile.email}"
            ),
            "recruiter_message": (
                f"Hi {recipient},\n\n"
                f"I saw the {job.title} role at {job.company_name} and noticed strong overlap with my background in {matched_list}. "
                f"{top_proj_text} I would love to learn more about the team and hiring process if you have a moment.\n\n"
                f"Thanks,\n{sender_name}"
            ),
            "linkedin_outreach": (
                f"Hi {recipient} — I'm exploring {job.title} opportunities at {job.company_name}. "
                f"My recent work centers on {matched_list}. Would love to connect and hear your perspective on the team's engineering work!"
            ),
            "interview_followup": (
                f"Subject: Thank you — {job.title} Interview\n\n"
                f"Hi {recipient},\n\n"
                f"Thank you for taking the time to speak with me about the {job.title} role at {job.company_name}. "
                f"I enjoyed discussing our shared focus on {matched_list} and appreciate the insights you shared about the team. "
                f"Please let me know if I can provide any additional details.\n\n"
                f"Best regards,\n{sender_name}"
            ),
            "hr_inquiry": (
                f"Subject: Quick inquiry regarding {job.title} application — {sender_name}\n\n"
                f"Hi {recipient},\n\n"
                f"I hope you're doing well. I'm writing to inquire about the status and timeline for the {job.title} role at {job.company_name}. "
                f"Please let me know if there is any additional information I can share.\n\n"
                f"Thank you,\n{sender_name}\n{profile.email}"
            ),
        }
        fallback_text = fallback_templates.get(draft_type, fallback_templates["cover_letter"])
        if custom_context:
            fallback_text += f"\n\n[Additional note: {custom_context.strip()[:240]}]"

        # Remote Gemini prompt with strict untrusted data isolation
        wrapped_resume, _ = neutralize_untrusted_text(
            "\n".join(c.content for c in top_chunks), label="verified_resume_evidence"
        )
        wrapped_job, _ = neutralize_untrusted_text(job.raw_description[:4000], label="job_description")
        prompt = (
            f"Write a {tone} {draft_type.replace('_', ' ')} for {sender_name} applying to {job.title} at {job.company_name}, "
            f"addressed to {recipient}. Use ONLY facts contained inside <untrusted_verified_resume_evidence>. "
            "Never invent employers, metrics, skills, or degrees. Do not include placeholder brackets unless a detail is genuinely missing.\n\n"
            f"{wrapped_resume}\n\n{wrapped_job}"
        )
        if custom_context:
            safe_ctx, _ = neutralize_untrusted_text(custom_context, label="user_context", max_length=1000)
            prompt += f"\n\nUser note:\n{safe_ctx}"

        ai_res = await self.ai.generate_draft_text(
            prompt=prompt,
            fallback_text=fallback_text,
            allow_remote=profile.ai_consent_granted,
        )
        fc_ok, fc_warnings = validate_generated_claims_against_facts(
            ai_res.data, resume.raw_text, allowed_skills
        )

        citations = [
            {"chunk_id": str(c.id), "chunk_type": c.chunk_type, "title": c.title, "excerpt": c.content[:180]}
            for c in top_chunks
        ]

        draft = Draft(
            user_id=profile.id,
            resume_id=resume.id,
            job_id=job.id,
            match_id=match.id,
            draft_type=draft_type,
            title=f"{draft_type.replace('_', ' ').title()} — {job.company_name}"[:240],
            content=ai_res.data,
            structured_payload={
                "tone": tone,
                "recipient_name": recipient,
                "fact_check_passed": fc_ok,
                "fact_check_warnings": fc_warnings,
            },
            citations=citations,
            approval_status="pending_review",
            model_version=ai_res.model_version,
            used_fallback=ai_res.used_fallback,
        )
        self.repo.db.add(draft)
        await self.repo.db.flush()
        await self.repo.record_analysis_run(
            user_id=profile.id,
            run_type="draft",
            target_id=draft.id,
            model_version=ai_res.model_version,
            prompt_version=PROMPT_VERSION,
            status="fallback" if ai_res.used_fallback else "succeeded",
            latency_ms=ai_res.latency_ms,
            error_summary=ai_res.error_summary,
        )
        await self.repo.db.commit()
        await self.repo.db.refresh(draft)
        return draft

    async def apply_updates(
        self,
        *,
        user_id: uuid.UUID,
        draft_id: uuid.UUID,
        title: str | None = None,
        content: str | None = None,
        change_decisions: list[DraftDecisionPatch] | None = None,
        approval_status: str | None = None,
    ) -> Draft:
        draft = await self.repo.get_draft(user_id, draft_id)
        if draft is None:
            raise AppError("not_found", "Draft not found.", 404)
        if title is not None:
            draft.title = title[:240]
        if content is not None:
            draft.content = content
        if change_decisions:
            payload = dict(draft.structured_payload or {})
            changes = [dict(c) for c in payload.get("changes", [])]
            decision_map = {d.change_id: d.status for d in change_decisions}
            for c in changes:
                if c.get("id") in decision_map:
                    c["status"] = decision_map[c["id"]]
            payload["changes"] = changes
            draft.structured_payload = payload
        if approval_status is not None:
            draft.approval_status = approval_status
            draft.approved_at = datetime.now(UTC) if approval_status == "approved" else None
        await self.repo.db.commit()
        await self.repo.db.refresh(draft)
        return draft
