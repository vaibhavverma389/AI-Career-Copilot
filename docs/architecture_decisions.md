# Architecture Decision Records (ADRs)

## ADR-001: Modular Monolith over Microservices
- **Decision**: Structure the backend as a single FastAPI modular monolith (`routers -> services -> repositories -> core`) rather than separate microservices.
- **Rationale**: Eliminates distributed-transaction overhead, network hops, and premature operational complexity while keeping clean domain boundaries (`auth`, `resumes`, `jobs`, `matching`, `drafts`, `applications`, `analytics`). Modules can be extracted later if independent scaling becomes necessary.
- **Trade-off**: Tighter deployment coupling (all domains ship together) and shared process memory for in-process rate limiting (swap to Redis when scaling beyond 1 API replica).

## ADR-002: Dual-Dialect SQLAlchemy Async Repository Layer
- **Decision**: Author canonical PostgreSQL 17 + `pgvector` SQL migrations in `supabase/migrations/` for production/Docker/CI, paired with dialect-portable SQLAlchemy `TypeDecorator`s (`GUID`, `JSONData`, `EmbeddingVector(768)`) so local development and unit tests run seamlessly on SQLite (`aiosqlite`) without requiring Docker.
- **Rationale**: Preserves genuine PostgreSQL + `pgvector` HNSW cosine indexing and RLS in production while keeping contributor setup and CI unit feedback fast and reproducible.
- **Trade-off**: PostgreSQL-specific RLS policies and `vector` HNSW behavior must still be verified against `pgvector/pgvector:pg17` in CI (`supabase/tests/rls_isolation_test.sql`).

## ADR-003: Explainable 50/30/20 Hybrid Matching with Separate Hard Eligibility
- **Decision**: Compute numeric alignment strictly via a deterministic weighted formula (`0.50 * required_skills + 0.30 * project_relevance + 0.20 * preferred_skills`) combining exact matching, normalized alias matching, and cosine similarity over embeddings. Evaluate hard eligibility (graduation year, work mode, location, experience level) separately as `pass | fail | unknown`.
- **Rationale**: Black-box LLM scores drift across runs and hide failure modes. Separating eligibility avoids penalizing/inflating skill scores when a posting has unverified or disqualifying constraints, and prevents implying a hiring probability.
- **Trade-off**: Heuristic skill extraction and fixed weights may miss nuanced domain-specific equivalencies compared with a fine-tuned reranker.

## ADR-004: Official `google-genai` SDK with Deterministic Offline Fallback
- **Decision**: Use Google's unified `google-genai` SDK (`gemini-2.5-flash` for structured JSON extraction/generation and `gemini-embedding-001` at `768` dimensions) wrapped with bounded exponential backoff, XML untrusted-data delimiting, Pydantic schema validation, and a deterministic offline fallback (`deterministic-fallback-v1` + `local-hash-embed-v1`).
- **Rationale**: Guarantees availability when API quotas/rate limits hit, prevents vendor lock-in during testing, and records `used_fallback` and `model_version` honestly on every persisted `Match`, `Resume`, `Draft`, and `AnalysisRun`.
- **Trade-off**: Offline hash embeddings capture lexical/n-gram/skill overlap well but lack the deep paraphrasing semantics of `gemini-embedding-001`.

## ADR-005: Strict Human-in-the-Loop Controls
- **Decision**: All AI-extracted résumé items start `verified=false`, all job postings start `verification_status="unverified"`, and all generated drafts/tailored résumés start `approval_status="pending_review"`. Export endpoints return `409 approval_required` until explicitly approved by the user. Zero autonomous sending or submitting.
- **Rationale**: Protects candidate credibility, mitigates LLM hallucination risk, and enforces explicit consent before external Gemini processing (`ai_consent_granted`).
