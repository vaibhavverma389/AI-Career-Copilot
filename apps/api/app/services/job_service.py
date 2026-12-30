import hashlib
import re
from datetime import date

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import validate_safe_url
from app.models.entities import Job, JobRequirement, Profile
from app.repositories.career_repo import CareerRepository
from app.services.gemini_adapter import PROMPT_VERSION, GeminiProviderAdapter
from app.services.skill_taxonomy import canonicalize_skill_name, normalize_skill_key


def compute_job_hash(raw_description: str) -> str:
    normalized = re.sub(r"\s+", " ", (raw_description or "").strip().lower())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _parse_iso_date(val: str | None) -> date | None:
    if not val:
        return None
    try:
        return date.fromisoformat(val[:10])
    except ValueError:
        return None


class JobService:
    def __init__(self, repo: CareerRepository, ai: GeminiProviderAdapter, settings: Settings) -> None:
        self.repo = repo
        self.ai = ai
        self.settings = settings

    async def create_job(
        self,
        *,
        profile: Profile,
        raw_description: str,
        official_url: str | None = None,
        company_name_override: str | None = None,
        title_override: str | None = None,
        deadline_override: date | None = None,
        use_ai_extraction: bool = True,
        allow_duplicate: bool = False,
        is_demo: bool = False,
    ) -> tuple[Job, str | None]:
        safe_url = validate_safe_url(official_url)
        allow_remote = bool(use_ai_extraction and profile.ai_consent_granted)
        ai_res = await self.ai.extract_job(raw_description, allow_remote=allow_remote)
        extracted = ai_res.data

        company = (company_name_override or extracted.company_name or "Unknown").strip()[:200]
        title = (title_override or extracted.title or "Unknown Role").strip()[:240]
        content_hash = compute_job_hash(raw_description)

        dup = await self.repo.find_duplicate_job(
            profile.id,
            content_hash=content_hash,
            official_url=safe_url,
            company_name=company,
            title=title,
        )
        duplicate_warning: str | None = None
        if dup is not None:
            duplicate_warning = f"Possible duplicate of existing job '{dup.title} at {dup.company_name}' (id: {dup.id})."
            if not allow_duplicate:
                raise AppError(
                    "duplicate_job",
                    duplicate_warning,
                    status_code=409,
                    details={"existing_job_id": str(dup.id)},
                )

        deadline = deadline_override or _parse_iso_date(extracted.application_deadline)
        req_skills = sorted({canonicalize_skill_name(s) for s in extracted.required_skills if s.strip()})
        pref_skills = sorted(
            {
                canonicalize_skill_name(s)
                for s in extracted.preferred_skills
                if s.strip() and normalize_skill_key(s) not in {normalize_skill_key(r) for r in req_skills}
            }
        )

        unknowns = list(extracted.unknown_fields)
        if deadline is None and "application_deadline" not in unknowns:
            unknowns.append("application_deadline")

        job = Job(
            user_id=profile.id,
            company_name=company,
            title=title,
            official_url=safe_url,
            raw_description=raw_description,
            content_hash=content_hash,
            location=extracted.location or "Unknown",
            work_mode=extracted.work_mode or "unknown",
            experience_level=extracted.experience_level or "Unknown",
            compensation_text=extracted.compensation_text or "Unknown",
            compensation_min=extracted.compensation_min,
            compensation_max=extracted.compensation_max,
            application_deadline=deadline,
            graduation_eligibility=extracted.graduation_eligibility or "Unknown",
            application_method=extracted.application_method or "Unknown",
            verification_status="unverified",
            is_demo=is_demo,
            prompt_injection_flags=ai_res.prompt_injection_flags,
            parsed_metadata={
                "unknown_fields": sorted(set(unknowns)),
                "eligibility_constraints": extracted.eligibility_constraints,
                "open_status_note": "Unverified posting — confirm availability on the official URL.",
            },
            model_version=ai_res.model_version,
        )
        self.repo.db.add(job)
        await self.repo.db.flush()

        req_items: list[tuple[str, str | None, str, str]] = []
        for s in req_skills:
            req_items.append(("required", normalize_skill_key(s), s, "technical"))
        for s in pref_skills:
            req_items.append(("preferred", normalize_skill_key(s), s, "technical"))
        for elig in extracted.eligibility_constraints:
            req_items.append(("eligibility", None, elig[:280], "eligibility"))

        texts = [item[2] for item in req_items]
        vectors, emb_model, _fb = await self.ai.embed_texts(texts, allow_remote=allow_remote)
        for (kind, s_key, label, cat), vec in zip(req_items, vectors, strict=False):
            self.repo.db.add(
                JobRequirement(
                    user_id=profile.id,
                    job_id=job.id,
                    requirement_kind=kind,
                    skill_key=s_key,
                    label=label,
                    category=cat,
                    embedding=vec,
                    embedding_model=emb_model,
                    embedding_dim=len(vec),
                )
            )

        await self.repo.record_analysis_run(
            user_id=profile.id,
            run_type="job_parse",
            target_id=job.id,
            model_version=ai_res.model_version,
            prompt_version=PROMPT_VERSION,
            embedding_model=emb_model if req_items else None,
            embedding_dim=self.settings.embedding_dimension if req_items else None,
            status="fallback" if ai_res.used_fallback else "succeeded",
            latency_ms=ai_res.latency_ms,
            error_summary=ai_res.error_summary,
            metadata_json={"prompt_injection_flags": len(ai_res.prompt_injection_flags)},
        )
        await self.repo.db.commit()
        loaded = await self.repo.get_job(profile.id, job.id)
        assert loaded is not None
        return loaded, duplicate_warning
