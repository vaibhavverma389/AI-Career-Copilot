import re
import time
import uuid

from app.core.config import Settings
from app.core.errors import AppError
from app.models.entities import EvidenceChunk, Job, Match, Profile, Resume
from app.repositories.career_repo import CareerRepository
from app.schemas.match import (
    EligibilityCheck,
    EvidenceCitation,
    LearningRecommendation,
    RelevantProjectMatch,
)
from app.schemas.resume import ExtractedResumeData
from app.services.gemini_adapter import (
    FALLBACK_EMBEDDING_MODEL,
    FALLBACK_MODEL_VERSION,
    GeminiProviderAdapter,
)
from app.services.skill_taxonomy import (
    canonicalize_skill_name,
    cosine_similarity,
    deterministic_embed_text,
    extract_skills_from_text,
    normalize_skill_key,
)

# Deterministic hybrid scoring rubric v1.0.0: 50% required + 30% projects + 20% preferred
REQUIRED_WEIGHT = 0.50
PROJECT_WEIGHT = 0.30
PREFERRED_WEIGHT = 0.20


def _evaluate_eligibility(profile: Profile, resume: Resume, job: Job) -> tuple[str, list[EligibilityCheck]]:
    checks: list[EligibilityCheck] = []
    parsed = ExtractedResumeData.model_validate(resume.parsed_data or {})
    prefs = profile.preferences

    # 1. Graduation Year
    grad_text = (job.graduation_eligibility or "Unknown").strip()
    years_in_job = [int(y) for y in re.findall(r"\b(202[4-9]|2030)\b", grad_text)]
    cand_year = profile.graduation_year
    if cand_year is None and parsed.education:
        cand_year = next((e.graduation_year for e in parsed.education if e.graduation_year), None)

    if years_in_job and cand_year is not None:
        if cand_year in years_in_job or (len(years_in_job) >= 2 and min(years_in_job) <= cand_year <= max(years_in_job)):
            checks.append(
                EligibilityCheck(
                    criterion="Graduation Year",
                    status="pass",
                    reason=f"Candidate graduation year {cand_year} matches job criteria.",
                    expected=grad_text,
                    candidate_value=str(cand_year),
                )
            )
        else:
            checks.append(
                EligibilityCheck(
                    criterion="Graduation Year",
                    status="fail",
                    reason=f"Job specifies {', '.join(map(str, sorted(set(years_in_job))))}, while profile lists {cand_year}.",
                    expected=grad_text,
                    candidate_value=str(cand_year),
                )
            )
    else:
        checks.append(
            EligibilityCheck(
                criterion="Graduation Year",
                status="unknown",
                reason="Graduation year requirement or candidate graduation year is not specified.",
                expected=grad_text,
                candidate_value=str(cand_year) if cand_year else "Unknown",
            )
        )

    # 2. Work Mode
    pref_modes = [m.lower() for m in (prefs.work_modes if prefs else [])]
    if job.work_mode != "unknown" and pref_modes:
        if job.work_mode.lower() in pref_modes:
            checks.append(
                EligibilityCheck(
                    criterion="Work Mode",
                    status="pass",
                    reason=f"Job work mode ({job.work_mode}) aligns with your preferences.",
                    expected=job.work_mode,
                    candidate_value=", ".join(pref_modes),
                )
            )
        else:
            checks.append(
                EligibilityCheck(
                    criterion="Work Mode",
                    status="fail",
                    reason=f"Job is {job.work_mode}, which is outside your preferred modes ({', '.join(pref_modes)}).",
                    expected=job.work_mode,
                    candidate_value=", ".join(pref_modes),
                )
            )
    else:
        checks.append(
            EligibilityCheck(
                criterion="Work Mode",
                status="unknown",
                reason="Work mode is unspecified in the job description or preferences.",
                expected=job.work_mode,
                candidate_value=", ".join(pref_modes) if pref_modes else "Unknown",
            )
        )

    # 3. Location (skipped as pass when remote)
    pref_locs = [loc.strip().lower() for loc in (prefs.preferred_locations if prefs else []) if loc.strip()]
    if job.work_mode == "remote":
        checks.append(
            EligibilityCheck(
                criterion="Location",
                status="pass",
                reason="Remote role satisfies location flexibility.",
                expected="Remote",
                candidate_value=", ".join(prefs.preferred_locations) if prefs and prefs.preferred_locations else "Flexible",
            )
        )
    elif job.location != "Unknown" and pref_locs:
        loc_low = job.location.lower()
        if any(pl in loc_low or loc_low in pl for pl in pref_locs):
            checks.append(
                EligibilityCheck(
                    criterion="Location",
                    status="pass",
                    reason=f"Job location ({job.location}) matches preferred locations.",
                    expected=job.location,
                    candidate_value=", ".join(prefs.preferred_locations if prefs else []),
                )
            )
        else:
            checks.append(
                EligibilityCheck(
                    criterion="Location",
                    status="unknown",
                    reason=f"Job lists '{job.location}'; verify relocation openness against preferences.",
                    expected=job.location,
                    candidate_value=", ".join(prefs.preferred_locations if prefs else []),
                )
            )
    else:
        checks.append(
            EligibilityCheck(
                criterion="Location",
                status="unknown",
                reason="Location details or preferred locations are incomplete.",
                expected=job.location,
                candidate_value=", ".join(prefs.preferred_locations) if prefs and prefs.preferred_locations else "Unknown",
            )
        )

    # 4. Experience Level
    exp_lvl = (job.experience_level or "Unknown").lower()
    if "senior" in exp_lvl and len(parsed.work_experience) < 2:
        checks.append(
            EligibilityCheck(
                criterion="Experience Level",
                status="fail",
                reason="Job targets Senior candidates; verified résumé shows fewer than 2 full-time roles.",
                expected=job.experience_level,
                candidate_value=f"{len(parsed.work_experience)} full-time, {len(parsed.internships)} internship(s)",
            )
        )
    elif "intern" in exp_lvl or "entry" in exp_lvl or "new grad" in exp_lvl:
        checks.append(
            EligibilityCheck(
                criterion="Experience Level",
                status="pass",
                reason=f"Role level ({job.experience_level}) aligns with early-career/student profile.",
                expected=job.experience_level,
                candidate_value=f"{len(parsed.work_experience)} full-time, {len(parsed.internships)} internship(s)",
            )
        )
    else:
        checks.append(
            EligibilityCheck(
                criterion="Experience Level",
                status="unknown",
                reason="Verify exact years of experience required on the official posting.",
                expected=job.experience_level,
                candidate_value=f"{len(parsed.work_experience)} full-time, {len(parsed.internships)} internship(s)",
            )
        )

    statuses = {c.status for c in checks}
    if "fail" in statuses:
        overall = "fail"
    elif "pass" in statuses and "unknown" not in statuses:
        overall = "pass"
    elif "pass" in statuses:
        overall = "unknown"  # Conservative: mark unknown if any requirement remains unverified
    else:
        overall = "unknown"

    return overall, checks


class MatchingService:
    def __init__(self, repo: CareerRepository, ai: GeminiProviderAdapter, settings: Settings) -> None:
        self.repo = repo
        self.ai = ai
        self.settings = settings

    async def compute_match(
        self,
        *,
        profile: Profile,
        resume_id: uuid.UUID,
        job_id: uuid.UUID,
    ) -> Match:
        start = time.perf_counter()
        resume = await self.repo.get_resume(profile.id, resume_id)
        if resume is None:
            raise AppError("not_found", "Résumé not found.", 404)
        job = await self.repo.get_job(profile.id, job_id)
        if job is None:
            raise AppError("not_found", "Job not found.", 404)

        parsed_resume = ExtractedResumeData.model_validate(resume.parsed_data or {})
        chunks: list[EvidenceChunk] = list(resume.chunks or [])
        verified_chunks = [c for c in chunks if c.is_verified] or chunks

        # Candidate canonical skills (exact + normalized sets)
        exact_skills_raw: set[str] = {s.strip().lower() for s in parsed_resume.technical_skills if s.strip()}
        normalized_skill_map: dict[str, str] = {
            normalize_skill_key(s): canonicalize_skill_name(s) for s in parsed_resume.technical_skills if s.strip()
        }
        for c in verified_chunks:
            for s in c.extracted_skills or []:
                exact_skills_raw.add(s.strip().lower())
                normalized_skill_map[normalize_skill_key(s)] = canonicalize_skill_name(s)
        for s in extract_skills_from_text(resume.raw_text):
            exact_skills_raw.add(s.lower())
            normalized_skill_map[normalize_skill_key(s)] = s

        required_reqs = [r for r in job.requirements if r.requirement_kind == "required"]
        preferred_reqs = [r for r in job.requirements if r.requirement_kind == "preferred"]

        matched_skills: list[str] = []
        missing_skills: list[str] = []
        citations: list[EvidenceCitation] = []

        def _score_requirement_group(reqs: list, is_required: bool) -> float:
            if not reqs:
                return 70.0 if is_required else 50.0
            total = 0.0
            for req in reqs:
                label = req.label
                label_low = label.strip().lower()
                s_key = req.skill_key or normalize_skill_key(label)

                # Best supporting chunk via cosine similarity
                best_chunk: EvidenceChunk | None = None
                best_sim = 0.0
                req_vec = req.embedding or deterministic_embed_text(label, dim=self.settings.embedding_dimension)
                for chunk in verified_chunks:
                    c_vec = chunk.embedding or deterministic_embed_text(chunk.content, dim=self.settings.embedding_dimension)
                    sim = cosine_similarity(req_vec, c_vec)
                    # Boost chunks explicitly listing the normalized skill
                    if s_key in {normalize_skill_key(cs) for cs in (chunk.extracted_skills or [])}:
                        sim = max(sim, 0.92)
                    if sim > best_sim:
                        best_sim = sim
                        best_chunk = chunk

                if label_low in exact_skills_raw:
                    req_score = 1.0
                    method = "exact"
                    matched_skills.append(canonicalize_skill_name(label))
                elif s_key in normalized_skill_map:
                    req_score = 0.95
                    method = "normalized"
                    matched_skills.append(canonicalize_skill_name(label))
                elif best_sim >= 0.34:
                    req_score = min(0.82, best_sim)
                    method = "semantic"
                    if best_sim >= 0.55:
                        matched_skills.append(canonicalize_skill_name(label))
                    else:
                        missing_skills.append(canonicalize_skill_name(label))
                else:
                    req_score = 0.0
                    method = "none"
                    missing_skills.append(canonicalize_skill_name(label))

                total += req_score
                citations.append(
                    EvidenceCitation(
                        requirement=label,
                        requirement_kind="required" if is_required else "preferred",
                        chunk_id=str(best_chunk.id) if best_chunk and method != "none" else None,
                        chunk_title=best_chunk.title if best_chunk and method != "none" else "",
                        chunk_type=best_chunk.chunk_type if best_chunk and method != "none" else "",
                        excerpt=(best_chunk.content[:220] if best_chunk and method != "none" else ""),
                        match_method=method,
                        similarity=round(best_sim, 3),
                    )
                )
            return round((total / len(reqs)) * 100.0, 1)

        req_score_pct = _score_requirement_group(required_reqs, is_required=True)
        pref_score_pct = _score_requirement_group(preferred_reqs, is_required=False)

        # Project / Experience relevance (30%)
        proj_chunks = [c for c in verified_chunks if c.chunk_type in ("project", "experience", "internship")]
        job_vec = deterministic_embed_text(job.raw_description, dim=self.settings.embedding_dimension)
        job_skill_keys = {r.skill_key or normalize_skill_key(r.label) for r in required_reqs + preferred_reqs}
        if not job_skill_keys:
            job_skill_keys = {normalize_skill_key(s) for s in extract_skills_from_text(job.raw_description)}

        relevant_projects: list[RelevantProjectMatch] = []
        proj_scores: list[float] = []
        for chunk in proj_chunks:
            c_vec = chunk.embedding or deterministic_embed_text(chunk.content, dim=self.settings.embedding_dimension)
            cos_sim = cosine_similarity(job_vec, c_vec)
            chunk_skill_keys = {normalize_skill_key(s) for s in (chunk.extracted_skills or [])}
            overlap_keys = sorted(job_skill_keys & chunk_skill_keys)
            overlap_ratio = len(overlap_keys) / max(1, min(len(job_skill_keys), 8))
            blended = min(1.0, overlap_ratio * 0.65 + cos_sim * 0.70)
            proj_scores.append(blended)
            matched_names = [canonicalize_skill_name(k.replace("_", " ")) for k in overlap_keys]
            if chunk.extracted_skills:
                matched_names = [s for s in chunk.extracted_skills if normalize_skill_key(s) in set(overlap_keys)]
            relevant_projects.append(
                RelevantProjectMatch(
                    chunk_id=str(chunk.id),
                    project_name=chunk.title,
                    similarity=round(blended, 3),
                    matched_skills=sorted(set(matched_names)),
                    excerpt=chunk.content[:240],
                )
            )
        relevant_projects.sort(key=lambda p: p.similarity, reverse=True)
        if proj_scores:
            top_k = sorted(proj_scores, reverse=True)[:3]
            project_score_pct = round((sum(top_k) / len(top_k)) * 100.0, 1)
        else:
            project_score_pct = 0.0

        overall = round(
            req_score_pct * REQUIRED_WEIGHT
            + project_score_pct * PROJECT_WEIGHT
            + pref_score_pct * PREFERRED_WEIGHT,
            1,
        )
        overall = max(0.0, min(100.0, overall))

        # Deduplicate skills preserving order
        matched_dedup = list(dict.fromkeys(matched_skills))
        missing_dedup = [s for s in dict.fromkeys(missing_skills) if s not in matched_dedup]

        # Learning recommendations for missing skills
        req_labels_lower = {r.label.lower() for r in required_reqs}
        learning_recs: list[LearningRecommendation] = []
        for skill in missing_dedup[:8]:
            is_req = skill.lower() in req_labels_lower
            learning_recs.append(
                LearningRecommendation(
                    skill=skill,
                    priority="high" if is_req else "medium",
                    rationale=(
                        f"Listed as a {'required' if is_req else 'preferred'} skill for {job.title} at {job.company_name}, "
                        "with no confirmed résumé evidence yet."
                    ),
                    suggested_action=(
                        f"Build a small verifiable feature or test suite demonstrating {skill}, document tradeoffs and benchmarks, "
                        "then add it to your résumé once completed."
                    ),
                )
            )

        elig_status, elig_checks = _evaluate_eligibility(profile, resume, job)

        used_fallback = (
            (resume.embedding_model or FALLBACK_EMBEDDING_MODEL) == FALLBACK_EMBEDDING_MODEL
            or not self.settings.gemini_configured
        )
        emb_model = resume.embedding_model or FALLBACK_EMBEDDING_MODEL
        model_ver = self.settings.gemini_chat_model if not used_fallback else FALLBACK_MODEL_VERSION

        match = Match(
            user_id=profile.id,
            resume_id=resume.id,
            job_id=job.id,
            overall_score=overall,
            required_skills_score=req_score_pct,
            project_relevance_score=project_score_pct,
            preferred_skills_score=pref_score_pct,
            eligibility_status=elig_status,
            eligibility_checks=[c.model_dump() for c in elig_checks],
            matched_skills=matched_dedup,
            missing_skills=missing_dedup,
            relevant_projects=[p.model_dump() for p in relevant_projects[:5]],
            evidence_citations=[c.model_dump() for c in citations],
            learning_recommendations=[r.model_dump() for r in learning_recs],
            scoring_rubric_version=self.settings.scoring_rubric_version,
            model_version=model_ver,
            embedding_model=emb_model,
            embedding_dim=resume.embedding_dim or self.settings.embedding_dimension,
            used_fallback=used_fallback,
        )
        self.repo.db.add(match)
        await self.repo.db.flush()

        await self.repo.record_analysis_run(
            user_id=profile.id,
            run_type="match",
            target_id=match.id,
            model_version=model_ver,
            embedding_model=emb_model,
            embedding_dim=match.embedding_dim,
            scoring_rubric_version=self.settings.scoring_rubric_version,
            status="fallback" if used_fallback else "succeeded",
            latency_ms=(time.perf_counter() - start) * 1000,
        )
        await self.repo.db.commit()
        await self.repo.db.refresh(match)
        return match
