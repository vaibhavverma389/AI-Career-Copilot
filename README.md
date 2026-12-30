# AI Career Copilot

A production-oriented, security-first full-stack web application for software engineering candidates: evidence-verified résumé analysis, job description parsing, explainable hybrid skill matching, RAG résumé tailoring with PDF export, human-gated outreach drafts, Kanban application tracking, and database-backed analytics.

> **Core Guardrails**: Never fabricates qualifications, employers, or metrics. Never claims an unverified posting is open. Never represents match scores as hiring probabilities. Never auto-sends emails or submits applications without explicit human approval.

---

## Features

- **Authentication & Privacy**: Registration, login, email verification, password reset, JWT refresh rotation, Supabase Auth (ES256/RS256 JWKS + optional Google OAuth), explicit AI external-processing consent toggle, and full cascade account/data deletion.
- **AI Résumé Analyzer**: PDF upload (magic-byte + 5 MB validation, `pypdf`) or pasted text, structured extraction (`ExtractedResumeData`), quality score breakdown (completeness, impact, formatting), missing-information alerts, categorized skills, version cloning, editable extracted facts, manual verification workflow, RAG evidence chunking, and ATS-friendly PDF export (`reportlab`).
- **Job Management**: Paste JD + official URL, structured extraction with explicit `Unknown` defaults, SHA-256/URL/company+title duplicate detection (`409 Conflict`), search, work-mode/bookmark filters, sorting, pagination, and unverified posting badges.
- **Hybrid Job Matching (`v1.0.0`)**: Deterministic weighted rubric combining exact matching, normalized skill aliases, and 768-dim cosine similarity:
  - **50%** Required Skills
  - **30%** Demonstrated Project Relevance
  - **20%** Preferred Skills
  - Hard eligibility (graduation year, work mode, location, experience level) evaluated separately as `pass | fail | unknown`.
- **RAG Résumé Tailoring Studio**: Retrieves top-k verified evidence chunks, generates side-by-side original vs. suggested edits with source citations, flags unverified metrics/skills, supports per-edit Accept/Reject, gates PDF export behind explicit approval.
- **AI Application Assistant**: 6 draft types (`cover_letter`, `internship_email`, `recruiter_message`, `linkedin_outreach`, `interview_followup`, `hr_inquiry`). Export and copy stay disabled until explicit user approval.
- **Application Tracker**: 8-status pipeline (`saved`, `drafted`, `applied`, `assessment`, `interview`, `offered`, `rejected`, `withdrawn`) with Kanban drag-and-drop, filterable table view, `Idempotency-Key` protection, duplicate `(user_id, job_id)` constraint, and transactional `application_events` history drawer.
- **Analytics Dashboard**: Live SQL aggregations rendered with Recharts (weekly application trends, requested skills, skill gaps, pipeline breakdown, upcoming deadlines, average match score).
- **Synthetic Demo Mode**: Clearly labeled sandbox workspace (strictly forbidden when `APP_ENV=production`) for zero-friction local evaluation.

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | Next.js App Router, React 19, TypeScript (strict), Tailwind CSS v4, shadcn/Radix UI primitives, TanStack Query, React Hook Form, Zod, Recharts, Lucide React, `next-themes`, Sonner |
| **Backend** | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 Async, `pypdf`, `reportlab`, PyJWT (`[crypto]`), Argon2, `uv` lockfile |
| **Database & Auth** | PostgreSQL 17, `pgvector` (`vector(768)` + HNSW), Supabase Auth, Row-Level Security (`FORCE RLS`), private Storage bucket |
| **AI / ML** | Official `google-genai` SDK (`gemini-2.5-flash`, `gemini-embedding-001`), XML untrusted-data isolation, bounded retries w/ backoff, deterministic offline fallback |
| **DevOps & QA** | Docker, Docker Compose, GitHub Actions CI, `pytest`, `pytest-cov`, `ruff`, `mypy`, `pip-audit`, Playwright E2E, k6 load tests |

---

## System Architecture

```mermaid
flowchart LR
    U[Candidate Browser] --> W[Next.js App Router UI]
    W -->|Bearer JWT + REST| A[FastAPI Modular Monolith]
    A --> MW[Middleware: Request ID, Security Headers, CORS, Rate Limit]
    MW --> S[Service Layer: Auth, Resumes, Jobs, Matching, Drafts, Analytics]
    S --> R[Repository Layer: user_id scoped]
    R --> DB[(PostgreSQL 17 + pgvector + RLS)]
    S --> ST[(Private PDF Storage: Supabase / Local)]
    S --> AI[Gemini Adapter + Prompt-Injection Guard + Offline Fallback]
```

> Full ER diagram and RLS design: [docs/database_design.md](docs/database_design.md) · ADRs: [docs/architecture_decisions.md](docs/architecture_decisions.md) · Interview prep: [docs/interview_prep.md](docs/interview_prep.md)

---

## Repository Structure

```text
ai-career-copilot/
  apps/
    web/                # Next.js App Router frontend + Dockerfile + package-lock.json
    api/                # FastAPI modular monolith + Dockerfile + uv.lock
      app/
        core/           # config, database, deps, errors, logging (redaction), middleware, rate_limit, security, storage
        models/         # SQLAlchemy 2.0 async ORM entities (13 tables)
        repositories/   # user_id-scoped data access layer
        routers/        # versioned /v1/* REST endpoints + /healthz, /readyz
        schemas/        # strict Pydantic v2 request/response & AI extraction contracts
        services/       # skill_taxonomy, gemini_adapter, pdf_service, resume/job/matching/draft/analytics/demo_seed
      tests/            # 34 pytest unit, API, isolation, prompt-injection & fallback tests
  supabase/
    migrations/         # PostgreSQL 17 + pgvector schema, RLS & private storage bucket SQL
    tests/              # rls_isolation_test.sql
    seed.sql            # 50+ canonical skills catalog
  evals/                # 32 synthetic resume/job eval pairs + runner + EVAL_REPORT.md
  tests/
    e2e/                # Playwright end-to-end test suite
    load/               # k6 script + local_benchmark.py + benchmark_results.json
  docs/                 # ADRs, DB design, deployment guide, interview prep
  .github/workflows/    # CI (ruff, mypy, pytest, pgvector RLS, npm build, audits, evals, gitleaks)
  compose.yaml
  .env.example
```

---

## Key REST Endpoints

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/healthz`, `/readyz` | Liveness & database readiness |
| `POST` | `/v1/auth/register`, `/login`, `/refresh`, `/verify-email`, `/password-reset`, `/demo-session` | Authentication & demo sandbox |
| `GET/PATCH/DELETE` | `/v1/profile`, `/v1/profile/preferences`, `/v1/profile/consent` | Profile, career prefs, AI consent & cascade delete |
| `POST/GET` | `/v1/resumes`, `/v1/resumes/upload` | Create from text or validated PDF upload |
| `GET/PATCH/DELETE` | `/v1/resumes/{id}` | Retrieve, edit facts, delete |
| `POST` | `/v1/resumes/{id}/verify`, `/versions` | Confirm facts & clone version |
| `GET` | `/v1/resumes/{id}/download`, `/export-pdf` | Private download & ATS PDF export |
| `POST/GET/PATCH/DELETE` | `/v1/jobs`, `/v1/jobs/{id}`, `/bookmark` | Extract, filter, paginate, duplicate-check, bookmark |
| `POST/GET` | `/v1/matches`, `/v1/matches/{id}` | Hybrid 50/30/20 matching + separate eligibility |
| `POST/GET/PATCH/DELETE` | `/v1/drafts`, `/v1/drafts/{id}`, `/approve`, `/export` | RAG tailoring + 6 outreach drafts (approval-gated) |
| `POST/GET/PATCH/DELETE` | `/v1/applications`, `/v1/applications/{id}` | Idempotent tracker + event audit history |
| `GET` | `/v1/analytics` | Live database-backed metrics |

---

## Local Development Setup

### Prerequisites
- Node.js 22+ & npm
- Python 3.12 & [`uv`](https://docs.astral.sh/uv/)
- Optional: Docker Desktop (for local PostgreSQL 17 + `pgvector`), Gemini API key, Supabase project

### 1. Environment Variables
```bash
cp .env.example .env
```
By default, local development runs safely with `AUTH_MODE=local_demo`, SQLite async persistence (`./data/career_copilot.db`), local sandboxed PDF storage, and the deterministic AI fallback engine (set `GEMINI_API_KEY` to enable live Gemini calls).

### 2. Backend (`apps/api`)
```bash
uv --directory apps/api sync --python 3.12
uv --directory apps/api run uvicorn app.main:app --reload --port 8000
```
API docs: http://localhost:8000/docs

### 3. Frontend (`apps/web`)
```bash
npm --prefix apps/web install
npm --prefix apps/web run dev
```
App URL: http://localhost:3000

### 4. Full Stack with Docker Compose (`pgvector/pgvector:pg17`)
```bash
docker compose up --build
```

---

## Testing, Quality & Actual Measured Results

Run locally:
```bash
# Backend tests + coverage
uv --directory apps/api run pytest --cov=app.services --cov-report=term-missing -v
uv --directory apps/api run ruff check app tests
uv --directory apps/api run mypy app

# 32-pair AI evaluation pipeline
uv --directory apps/api run python ../../evals/run_evals.py

# Local latency benchmark (non-LLM endpoints)
uv --directory apps/api run python ../../tests/load/local_benchmark.py

# Frontend checks
npm --prefix apps/web run typecheck
npm --prefix apps/web run lint
npm --prefix apps/web run build

# End-to-end (with app running on localhost:3000 & API on localhost:8000)
npx playwright test --config=tests/e2e/playwright.config.ts

# k6 load test (requires k6 installed)
k6 run -e BASE_URL=http://localhost:8000 tests/load/k6_load_test.js
```

### Measured Backend & Eval Results (Recorded Honestly)
- **Pytest**: `34 passed, 0 failed` (Windows, Python 3.12.13, SQLite async isolated fixtures)
- **Core Services Coverage (`app.services`)**: **91%** overall (target ≥ 80%)
  - `analytics_service.py`: 98% · `demo_seed.py`: 100% · `draft_service.py`: 93% · `gemini_adapter.py`: 89% · `job_service.py`: 95% · `matching_service.py`: 94% · `pdf_service.py`: 92% · `resume_service.py`: 81% · `skill_taxonomy.py`: 98%
- **AI Evaluation Suite (32 synthetic pairs, `deterministic-fallback-v1`)**:
  - Schema validity: **100.0%** (target ≥ 95%)
  - Ranking separation (+10 pts): **100.0%** (12/12)
  - Unknown-field honesty: **100.0%** (4/4)
  - Prompt-injection recall: **100.0%** (1/1 adversarial JD)
  - Parse latency `p50 / p95`: **4.744 ms / 17.683 ms**

### Measured Non-LLM API Latency Benchmark
*Environment: in-process ASGI (`httpx.ASGITransport`), SQLite WAL async, Windows Python 3.12, concurrency = 8, 400 total requests, 0 errors, throughput = 69.1 req/s (target: p95 < 500 ms).*

| Endpoint | Count | Avg (ms) | p50 (ms) | **p95 (ms)** | p99 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `GET /healthz` | 80 | 5.15 | 4.68 | **9.01** | 9.83 |
| `GET /v1/resumes` | 80 | 77.36 | 72.57 | **137.42** | 150.46 |
| `GET /v1/applications` | 80 | 118.20 | 112.08 | **190.24** | 207.57 |
| `GET /v1/analytics` | 80 | 155.10 | 145.33 | **225.02** | 247.56 |
| `GET /v1/jobs?page=1&page_size=20` | 80 | 217.31 | 219.43 | **321.50** | 355.83 |

*(Note: Live network + PostgreSQL/Supavisor + k6 benchmarks should be re-run after cloud deployment to replace in-process ASGI baselines.)*

---

## Security Considerations

- **Auth & Isolation**: Server-side JWT validation (Supabase JWKS ES256/RS256 or HS256 secret), `user_id`-scoped repository queries returning `404` on cross-user access, and PostgreSQL `FORCE ROW LEVEL SECURITY`.
- **Production Guardrails**: Startup validator forbids `AUTH_MODE=local_demo`, SQLite, or `ENABLE_DEMO_MODE=true` when `APP_ENV=production`.
- **Input & File Safety**: PDF magic-byte (`%PDF-`) validation, 5 MB limit, encrypted/image-only rejection, URL scheme allowlist (`http`/`https`), path-traversal-proof private storage.
- **Headers & Redaction**: `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, strict API CSP, sliding-window rate limits, structured JSON logs with regex secret/JWT/PII redaction.
- **AI Safety**: XML untrusted-data delimiting, prompt-injection detection flags, deterministic numeric scoring, fact-checking alerts for fabricated metrics/skills, consent gate (`ai_consent_granted`), human approval gate before exporting drafts.

---

## Known Limitations & Future Improvements

- **Local Environment**: Docker, Supabase CLI, `k6`, and live `GEMINI_API_KEY` were unavailable during local verification; PostgreSQL RLS SQL and Docker Compose are verified in GitHub Actions CI (`pgvector/pgvector:pg17`).
- **Rate Limiter**: Currently in-memory; swap to Redis sorted sets for horizontally scaled multi-replica deployments.
- **Token Storage**: Local dev frontend stores access/refresh tokens in `localStorage`; production Supabase Auth deployments should migrate to HTTP-only SameSite cookies via `@supabase/ssr`.
- **Future Work**: Live screenshots in `docs/screenshots/`, Playwright run in CI against Docker Compose stack, background job queue for OCR/scanned PDFs, and live Gemini evaluation benchmark comparison table.

## Deployment

See [docs/deployment_guide.md](docs/deployment_guide.md) for Vercel, container backend, and Supabase free-tier setup instructions.
