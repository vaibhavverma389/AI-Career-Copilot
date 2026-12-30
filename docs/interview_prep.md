# Technical Interview Preparation Guide — AI Career Copilot

## 60-Second Elevator Pitch
"AI Career Copilot is a full-stack career workflow platform built as a modular monolith with Next.js (strict TypeScript, Tailwind v4, TanStack Query), FastAPI (async SQLAlchemy 2.0, Pydantic v2), PostgreSQL with `pgvector` and RLS, and Google's `google-genai` SDK. Unlike generic résumé wrappers that hallucinate experience or inflate scores, it requires users to verify extracted facts before indexing evidence chunks, computes an explainable 50/30/20 hybrid match score with separate hard-eligibility evaluation, defends against prompt injection using XML delimiting and output fact-checking, gates outreach exports behind human approval, and degrades gracefully to a deterministic offline engine whenever Gemini is unavailable."

## High-Yield System Design Questions & Answers

### 1. Why a modular monolith instead of microservices?
Single deployable unit avoids distributed consensus and RPC latency at early scale while enforcing strict separation of concerns (`routers -> services -> repositories -> adapters`). Each domain (`matching`, `resumes`, `jobs`, `drafts`, `applications`, `analytics`) communicates via typed Python interfaces.

### 2. How do you prevent cross-user data leaks (defense in depth)?
Three independent layers:
1. Server-side JWT signature verification (Supabase JWKS ES256/RS256 or HS256 secret).
2. Explicit `user_id` scoping on every SQLAlchemy repository query (`WHERE user_id = :uid`), returning `404` rather than `403` to prevent resource-existence enumeration.
3. PostgreSQL Row-Level Security (`FORCE ROW LEVEL SECURITY` + `auth.uid() = user_id`) and folder-scoped private Storage bucket policies verified by `supabase/tests/rls_isolation_test.sql`.

### 3. How does your hybrid matching engine stay reproducible and trustworthy?
- Exact skill match (`1.0`), canonical alias match (`0.95`), and cosine similarity over 768-dim embeddings (`<= 0.82` cap).
- Fixed weighted formula (`0.50` required + `0.30` project relevance + `0.20` preferred) persisted alongside `scoring_rubric_version`, `model_version`, `embedding_model`, `embedding_dim`, and `used_fallback`.
- Hard eligibility (`pass | fail | unknown`) evaluated separately so a student missing a Senior-level requirement still sees accurate skill overlap without conflating eligibility with fit.

### 4. How do you handle prompt injection inside uploaded PDFs and job descriptions?
1. Untrusted text is stripped of control characters, scanned for injection patterns (logged as `prompt_injection_flags`), tag-escaped against delimiter breakout, and enclosed inside `<untrusted_resume>` / `<untrusted_job_description>` tags.
2. The system instruction treats delimited content strictly as passive data.
3. Match scoring runs deterministically in Python — NOT by asking an LLM to output a number — so injected text literally cannot set `match_score = 100`.
4. Output fact-checking flags newly introduced metrics (`%`, `ms`, `x`, `req/s`) or unverified skills absent from the source résumé.

### 5. What breaks first at 10x traffic and how would you scale it?
1. **In-memory sliding-window rate limiter** → move to Redis sorted sets (`ZADD`/`ZREMRANGEBYSCORE`).
2. **Synchronous PDF parsing & Gemini calls** → offload heavy uploads/batch matching to a background worker queue (Celery/ARQ/Cloud Tasks) with SSE status polling.
3. **Database connections** → PgBouncer/Supabase Supavisor transaction pooling + read replica for analytics aggregations.
4. **Vector search** → tune pgvector HNSW `ef_search` and partition `evidence_chunks` by `user_id` or keep btree pre-filter on `resume_id`.
