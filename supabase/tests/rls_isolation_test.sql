-- =============================================================================
-- AI Career Copilot — PostgreSQL RLS Cross-User Isolation Verification Test
-- Run against a database where migrations 0001 and 0002 have been applied:
--   psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f supabase/tests/rls_isolation_test.sql
-- =============================================================================

BEGIN;

-- Create synthetic auth.uid() stub ONLY if running against vanilla postgres in CI
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.schemata WHERE schema_name = 'auth') THEN
    CREATE SCHEMA auth;
    CREATE OR REPLACE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS $fn$
      SELECT NULLIF(current_setting('request.jwt.claim.sub', true), '')::uuid;
    $fn$;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
    CREATE ROLE authenticated;
  END IF;
  GRANT USAGE ON SCHEMA public TO authenticated;
  GRANT ALL ON ALL TABLES IN SCHEMA public TO authenticated;
END;
$$;

-- Seed two isolated test users as superuser
INSERT INTO public.profiles (id, email, full_name)
VALUES
  ('11111111-1111-1111-1111-111111111111', 'alice.rls@example.test', 'Alice Test'),
  ('22222222-2222-2222-2222-222222222222', 'bob.rls@example.test', 'Bob Test')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.resumes (id, user_id, title, raw_text)
VALUES
  ('aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa', '11111111-1111-1111-1111-111111111111', 'Alice Resume', 'Python FastAPI'),
  ('bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb', '22222222-2222-2222-2222-222222222222', 'Bob Resume', 'Java Spring Boot')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.jobs (id, user_id, company_name, title, raw_description, content_hash)
VALUES
  ('cccccccc-cccc-cccc-cccc-cccccccccccc', '11111111-1111-1111-1111-111111111111', 'Acme', 'Backend Intern', 'Python FastAPI', 'hash-alice'),
  ('dddddddd-dddd-dddd-dddd-dddddddddddd', '22222222-2222-2222-2222-222222222222', 'Globex', 'Java Intern', 'Java Spring', 'hash-bob')
ON CONFLICT (id) DO NOTHING;

-- Switch to authenticated role as Alice
SET LOCAL ROLE authenticated;
SET LOCAL "request.jwt.claim.sub" = '11111111-1111-1111-1111-111111111111';

DO $$
DECLARE
  v_resume_count int;
  v_job_count int;
  v_other_profile int;
BEGIN
  SELECT count(*) INTO v_resume_count FROM public.resumes;
  IF v_resume_count <> 1 THEN
    RAISE EXCEPTION 'RLS VIOLATION: Alice saw % resumes instead of 1', v_resume_count;
  END IF;

  SELECT count(*) INTO v_job_count FROM public.jobs;
  IF v_job_count <> 1 THEN
    RAISE EXCEPTION 'RLS VIOLATION: Alice saw % jobs instead of 1', v_job_count;
  END IF;

  SELECT count(*) INTO v_other_profile FROM public.profiles WHERE id = '22222222-2222-2222-2222-222222222222';
  IF v_other_profile <> 0 THEN
    RAISE EXCEPTION 'RLS VIOLATION: Alice could read Bob profile!';
  END IF;
END;
$$;

-- Verify Alice cannot insert a resume pretending to be Bob
DO $$
BEGIN
  INSERT INTO public.resumes (id, user_id, title, raw_text)
  VALUES ('eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee', '22222222-2222-2222-2222-222222222222', 'Spoofed', 'Bad');
  RAISE EXCEPTION 'RLS VIOLATION: Alice inserted resume for Bob!';
EXCEPTION
  WHEN insufficient_privilege THEN
    NULL; -- Expected RLS rejection
END;
$$;

ROLLBACK;
