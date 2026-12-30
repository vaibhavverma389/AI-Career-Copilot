-- =============================================================================
-- AI Career Copilot — Initial Normalized PostgreSQL + pgvector Schema
-- Target: Supabase PostgreSQL 15+ / PostgreSQL 17 with pgvector
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "vector";

-- Updated-at trigger helper
CREATE OR REPLACE FUNCTION public.set_updated_at()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  NEW.updated_at = timezone('utc', now());
  RETURN NEW;
END;
$$;

-- 1. profiles (mirrors auth.users.id on Supabase)
CREATE TABLE IF NOT EXISTS public.profiles (
  id uuid PRIMARY KEY,
  email varchar(255) NOT NULL UNIQUE,
  full_name varchar(200) NOT NULL DEFAULT '',
  headline varchar(240) NOT NULL DEFAULT '',
  university varchar(200) NOT NULL DEFAULT '',
  degree varchar(200) NOT NULL DEFAULT '',
  graduation_year integer CHECK (graduation_year IS NULL OR (graduation_year >= 1990 AND graduation_year <= 2040)),
  github_url varchar(500),
  linkedin_url varchar(500),
  portfolio_url varchar(500),
  ai_consent_granted boolean NOT NULL DEFAULT false,
  ai_consent_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now()),
  updated_at timestamptz NOT NULL DEFAULT timezone('utc', now())
);

-- 2. user_preferences
CREATE TABLE IF NOT EXISTS public.user_preferences (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL UNIQUE REFERENCES public.profiles(id) ON DELETE CASCADE,
  target_roles jsonb NOT NULL DEFAULT '[]'::jsonb,
  preferred_locations jsonb NOT NULL DEFAULT '[]'::jsonb,
  work_modes jsonb NOT NULL DEFAULT '["remote", "hybrid"]'::jsonb,
  expected_compensation_min integer CHECK (expected_compensation_min IS NULL OR expected_compensation_min >= 0),
  expected_compensation_max integer CHECK (expected_compensation_max IS NULL OR expected_compensation_max >= 0),
  compensation_currency varchar(10) NOT NULL DEFAULT 'USD',
  requires_visa_sponsorship boolean,
  work_authorization varchar(120),
  theme varchar(20) NOT NULL DEFAULT 'system' CHECK (theme IN ('light', 'dark', 'system')),
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now()),
  updated_at timestamptz NOT NULL DEFAULT timezone('utc', now())
);

-- 3. skills (global canonical catalog, read-only for clients)
CREATE TABLE IF NOT EXISTS public.skills (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  canonical_name varchar(100) NOT NULL UNIQUE,
  normalized_key varchar(100) NOT NULL UNIQUE,
  category varchar(60) NOT NULL DEFAULT 'general',
  aliases jsonb NOT NULL DEFAULT '[]'::jsonb,
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now())
);

-- 4. resumes
CREATE TABLE IF NOT EXISTS public.resumes (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  title varchar(200) NOT NULL,
  version integer NOT NULL DEFAULT 1 CHECK (version >= 1),
  parent_resume_id uuid REFERENCES public.resumes(id) ON DELETE SET NULL,
  is_primary boolean NOT NULL DEFAULT false,
  source_type varchar(20) NOT NULL DEFAULT 'text' CHECK (source_type IN ('pdf', 'text')),
  original_filename varchar(255),
  storage_key varchar(500),
  raw_text text NOT NULL DEFAULT '',
  parsed_data jsonb NOT NULL DEFAULT '{}'::jsonb,
  quality_report jsonb NOT NULL DEFAULT '{}'::jsonb,
  is_verified boolean NOT NULL DEFAULT false,
  verified_at timestamptz,
  prompt_injection_flags jsonb NOT NULL DEFAULT '[]'::jsonb,
  model_version varchar(120),
  embedding_model varchar(120),
  embedding_dim integer,
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now()),
  updated_at timestamptz NOT NULL DEFAULT timezone('utc', now())
);
CREATE INDEX IF NOT EXISTS ix_resumes_user_created ON public.resumes (user_id, created_at DESC);

-- 5. evidence_chunks (RAG chunks with pgvector 768-dim embedding)
CREATE TABLE IF NOT EXISTS public.evidence_chunks (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  resume_id uuid NOT NULL REFERENCES public.resumes(id) ON DELETE CASCADE,
  chunk_type varchar(40) NOT NULL CHECK (chunk_type IN ('skill', 'project', 'experience', 'internship', 'education', 'certification', 'achievement', 'summary')),
  title varchar(240) NOT NULL DEFAULT '',
  content text NOT NULL,
  extracted_skills jsonb NOT NULL DEFAULT '[]'::jsonb,
  metadata_json jsonb NOT NULL DEFAULT '{}'::jsonb,
  is_verified boolean NOT NULL DEFAULT false,
  embedding vector(768),
  embedding_model varchar(120),
  embedding_dim integer,
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now())
);
CREATE INDEX IF NOT EXISTS ix_evidence_chunks_user_resume ON public.evidence_chunks (user_id, resume_id);
CREATE INDEX IF NOT EXISTS ix_evidence_chunks_embedding_hnsw
  ON public.evidence_chunks USING hnsw (embedding vector_cosine_ops)
  WITH (m = 16, ef_construction = 64);

-- 6. jobs
CREATE TABLE IF NOT EXISTS public.jobs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  company_name varchar(200) NOT NULL,
  title varchar(240) NOT NULL,
  official_url varchar(1000),
  raw_description text NOT NULL,
  content_hash varchar(64) NOT NULL,
  location varchar(200) NOT NULL DEFAULT 'Unknown',
  work_mode varchar(40) NOT NULL DEFAULT 'unknown' CHECK (work_mode IN ('remote', 'hybrid', 'onsite', 'unknown')),
  experience_level varchar(120) NOT NULL DEFAULT 'Unknown',
  compensation_text varchar(200) NOT NULL DEFAULT 'Unknown',
  compensation_min integer,
  compensation_max integer,
  application_deadline date,
  graduation_eligibility varchar(240) NOT NULL DEFAULT 'Unknown',
  application_method varchar(200) NOT NULL DEFAULT 'Unknown',
  verification_status varchar(30) NOT NULL DEFAULT 'unverified' CHECK (verification_status IN ('unverified', 'user_verified')),
  is_bookmarked boolean NOT NULL DEFAULT false,
  is_demo boolean NOT NULL DEFAULT false,
  prompt_injection_flags jsonb NOT NULL DEFAULT '[]'::jsonb,
  parsed_metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
  model_version varchar(120),
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now()),
  updated_at timestamptz NOT NULL DEFAULT timezone('utc', now())
);
CREATE INDEX IF NOT EXISTS ix_jobs_user_created ON public.jobs (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_jobs_user_hash ON public.jobs (user_id, content_hash);

-- 7. job_requirements
CREATE TABLE IF NOT EXISTS public.job_requirements (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  job_id uuid NOT NULL REFERENCES public.jobs(id) ON DELETE CASCADE,
  requirement_kind varchar(30) NOT NULL CHECK (requirement_kind IN ('required', 'preferred', 'eligibility')),
  skill_key varchar(100),
  label varchar(300) NOT NULL,
  category varchar(60) NOT NULL DEFAULT 'technical',
  embedding vector(768),
  embedding_model varchar(120),
  embedding_dim integer,
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now())
);
CREATE INDEX IF NOT EXISTS ix_job_reqs_job_kind ON public.job_requirements (job_id, requirement_kind);
CREATE INDEX IF NOT EXISTS ix_job_reqs_embedding_hnsw
  ON public.job_requirements USING hnsw (embedding vector_cosine_ops)
  WITH (m = 16, ef_construction = 64);

-- 8. matches
CREATE TABLE IF NOT EXISTS public.matches (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  resume_id uuid NOT NULL REFERENCES public.resumes(id) ON DELETE CASCADE,
  job_id uuid NOT NULL REFERENCES public.jobs(id) ON DELETE CASCADE,
  overall_score double precision NOT NULL CHECK (overall_score >= 0 AND overall_score <= 100),
  required_skills_score double precision NOT NULL CHECK (required_skills_score >= 0 AND required_skills_score <= 100),
  project_relevance_score double precision NOT NULL CHECK (project_relevance_score >= 0 AND project_relevance_score <= 100),
  preferred_skills_score double precision NOT NULL CHECK (preferred_skills_score >= 0 AND preferred_skills_score <= 100),
  eligibility_status varchar(20) NOT NULL CHECK (eligibility_status IN ('pass', 'fail', 'unknown')),
  eligibility_checks jsonb NOT NULL DEFAULT '[]'::jsonb,
  matched_skills jsonb NOT NULL DEFAULT '[]'::jsonb,
  missing_skills jsonb NOT NULL DEFAULT '[]'::jsonb,
  relevant_projects jsonb NOT NULL DEFAULT '[]'::jsonb,
  evidence_citations jsonb NOT NULL DEFAULT '[]'::jsonb,
  learning_recommendations jsonb NOT NULL DEFAULT '[]'::jsonb,
  scoring_rubric_version varchar(32) NOT NULL DEFAULT 'v1.0.0',
  model_version varchar(120) NOT NULL,
  embedding_model varchar(120) NOT NULL,
  embedding_dim integer NOT NULL DEFAULT 768,
  used_fallback boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now())
);
CREATE INDEX IF NOT EXISTS ix_matches_user_resume_job ON public.matches (user_id, resume_id, job_id);

-- 9. applications
CREATE TABLE IF NOT EXISTS public.applications (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  job_id uuid NOT NULL REFERENCES public.jobs(id) ON DELETE CASCADE,
  resume_id uuid REFERENCES public.resumes(id) ON DELETE SET NULL,
  match_id uuid REFERENCES public.matches(id) ON DELETE SET NULL,
  status varchar(30) NOT NULL DEFAULT 'saved'
    CHECK (status IN ('saved', 'drafted', 'applied', 'assessment', 'interview', 'offered', 'rejected', 'withdrawn')),
  company_name varchar(200) NOT NULL,
  role_title varchar(240) NOT NULL,
  official_url varchar(1000),
  applied_at timestamptz,
  deadline_date date,
  follow_up_date date,
  notes text NOT NULL DEFAULT '',
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now()),
  updated_at timestamptz NOT NULL DEFAULT timezone('utc', now()),
  CONSTRAINT uq_applications_user_job UNIQUE (user_id, job_id)
);
CREATE INDEX IF NOT EXISTS ix_applications_user_status ON public.applications (user_id, status);

-- 10. application_events
CREATE TABLE IF NOT EXISTS public.application_events (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  application_id uuid NOT NULL REFERENCES public.applications(id) ON DELETE CASCADE,
  from_status varchar(30),
  to_status varchar(30) NOT NULL,
  note text NOT NULL DEFAULT '',
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now())
);
CREATE INDEX IF NOT EXISTS ix_app_events_application_created ON public.application_events (application_id, created_at DESC);

-- 11. drafts
CREATE TABLE IF NOT EXISTS public.drafts (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  resume_id uuid REFERENCES public.resumes(id) ON DELETE SET NULL,
  job_id uuid REFERENCES public.jobs(id) ON DELETE SET NULL,
  match_id uuid REFERENCES public.matches(id) ON DELETE SET NULL,
  draft_type varchar(40) NOT NULL CHECK (draft_type IN (
    'tailored_resume', 'cover_letter', 'internship_email',
    'recruiter_message', 'linkedin_outreach', 'interview_followup', 'hr_inquiry'
  )),
  title varchar(240) NOT NULL,
  content text NOT NULL DEFAULT '',
  structured_payload jsonb NOT NULL DEFAULT '{}'::jsonb,
  citations jsonb NOT NULL DEFAULT '[]'::jsonb,
  approval_status varchar(30) NOT NULL DEFAULT 'pending_review'
    CHECK (approval_status IN ('pending_review', 'approved', 'rejected')),
  approved_at timestamptz,
  model_version varchar(120) NOT NULL,
  used_fallback boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now()),
  updated_at timestamptz NOT NULL DEFAULT timezone('utc', now())
);
CREATE INDEX IF NOT EXISTS ix_drafts_user_type ON public.drafts (user_id, draft_type);

-- 12. analysis_runs
CREATE TABLE IF NOT EXISTS public.analysis_runs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  run_type varchar(50) NOT NULL,
  target_id uuid,
  model_version varchar(120) NOT NULL,
  prompt_version varchar(40) NOT NULL DEFAULT 'v1.0.0',
  embedding_model varchar(120),
  embedding_dim integer,
  scoring_rubric_version varchar(32),
  status varchar(20) NOT NULL CHECK (status IN ('succeeded', 'fallback', 'failed')),
  latency_ms double precision NOT NULL DEFAULT 0,
  error_summary varchar(500),
  metadata_json jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now())
);

-- 13. idempotency_keys
CREATE TABLE IF NOT EXISTS public.idempotency_keys (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  idempotency_key varchar(128) NOT NULL,
  endpoint varchar(120) NOT NULL,
  response_status integer NOT NULL,
  response_body jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT timezone('utc', now()),
  CONSTRAINT uq_idempotency_user_key_ep UNIQUE (user_id, idempotency_key, endpoint)
);

-- Attach updated_at triggers
DROP TRIGGER IF EXISTS trg_profiles_updated_at ON public.profiles;
CREATE TRIGGER trg_profiles_updated_at BEFORE UPDATE ON public.profiles
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_user_preferences_updated_at ON public.user_preferences;
CREATE TRIGGER trg_user_preferences_updated_at BEFORE UPDATE ON public.user_preferences
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_resumes_updated_at ON public.resumes;
CREATE TRIGGER trg_resumes_updated_at BEFORE UPDATE ON public.resumes
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_jobs_updated_at ON public.jobs;
CREATE TRIGGER trg_jobs_updated_at BEFORE UPDATE ON public.jobs
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_applications_updated_at ON public.applications;
CREATE TRIGGER trg_applications_updated_at BEFORE UPDATE ON public.applications
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_drafts_updated_at ON public.drafts;
CREATE TRIGGER trg_drafts_updated_at BEFORE UPDATE ON public.drafts
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
