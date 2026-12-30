# Database Design & Security Model

## Entity-Relationship Diagram

```mermaid
erDiagram
    PROFILES ||--|| USER_PREFERENCES : has
    PROFILES ||--o{ RESUMES : owns
    RESUMES ||--o{ EVIDENCE_CHUNKS : chunks
    RESUMES ||--o{ RESUMES : versions
    PROFILES ||--o{ JOBS : saves
    JOBS ||--o{ JOB_REQUIREMENTS : defines
    RESUMES ||--o{ MATCHES : evaluated_by
    JOBS ||--o{ MATCHES : matched_against
    PROFILES ||--o{ APPLICATIONS : tracks
    JOBS ||--o{ APPLICATIONS : applied_for
    APPLICATIONS ||--o{ APPLICATION_EVENTS : logs
    PROFILES ||--o{ DRAFTS : owns
    RESUMES ||--o{ DRAFTS : sources
    JOBS ||--o{ DRAFTS : targets
    PROFILES ||--o{ ANALYSIS_RUNS : audits
    PROFILES ||--o{ IDEMPOTENCY_KEYS : caches
```

## Tables Summary
1. **`profiles`**: Candidate identity mirroring `auth.users.id`, graduation year, links, and explicit `ai_consent_granted` + `ai_consent_at`.
2. **`user_preferences`**: Target roles, preferred locations, work modes, compensation expectations, visa/authorization metadata, and theme.
3. **`skills`**: Global canonical skill taxonomy (50+ SDE/AI/Cloud/DB skills with aliases & categories). Read-only for authenticated users.
4. **`resumes`**: Versioned résumés (`parent_resume_id`, `version`, `is_primary`), private `storage_key`, `raw_text`, validated `parsed_data` JSONB, `quality_report` JSONB, `is_verified`, `prompt_injection_flags`, and `model_version` / `embedding_model` / `embedding_dim`.
5. **`evidence_chunks`**: RAG chunks (`summary`, `skill`, `project`, `experience`, `internship`, `education`, `certification`, `achievement`) with `vector(768)` embedding and HNSW cosine index (`m=16, ef_construction=64`).
6. **`jobs`**: User-saved postings with SHA-256 `content_hash` for duplicate detection, `verification_status` (`unverified | user_verified`), explicit `Unknown` defaults, and bookmark flag.
7. **`job_requirements`**: Normalized `required`, `preferred`, and `eligibility` constraints linked to `jobs`, each with `vector(768)` embedding.
8. **`matches`**: Explainable 50/30/20 scores, separate `eligibility_status` (`pass | fail | unknown`), JSONB citations, skill gaps, learning recommendations, `scoring_rubric_version`, `model_version`, `embedding_model`, `embedding_dim`, and `used_fallback`.
9. **`applications`**: Unique `(user_id, job_id)` preventing duplicate tracked applications across 8 enforced statuses.
10. **`application_events`**: Immutable status-transition audit trail inside the same transaction as status updates.
11. **`drafts`**: Tailored résumé diffs and 6 outreach draft types with mandatory `approval_status` gate (`pending_review | approved | rejected`).
12. **`analysis_runs`**: Reproducibility and observability ledger recording latency, status, prompt version, model version, and fallback state.
13. **`idempotency_keys`**: Per-user `(user_id, idempotency_key, endpoint)` response cache preventing duplicate mutations on network retries.

## Row-Level Security (RLS)
- Every user-owned table has `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY` (except `user_preferences` owner policy).
- Policies enforce `auth.uid() = user_id` (`auth.uid() = id` on `profiles`) for `SELECT`, `INSERT`, `UPDATE`, and `DELETE`.
- Private Supabase Storage bucket `resumes` (5 MB max, `application/pdf` only) scopes access to folder prefix `(storage.foldername(name))[1] = auth.uid()::text`.
- Automated verification: `supabase/tests/rls_isolation_test.sql`.
