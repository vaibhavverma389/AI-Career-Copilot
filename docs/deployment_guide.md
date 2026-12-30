# Deployment Guide (Free-Tier Friendly — No Paid Resources Enabled Automatically)

> **Important**: Never provision paid resources or expose real service-role keys in frontend bundles.

## 1. Supabase (PostgreSQL + pgvector + Auth + Private Storage)
1. Create a free-tier Supabase project.
2. In the SQL Editor (or via Supabase CLI `supabase db push`), apply in order:
   - `supabase/migrations/202612300001_initial_schema.sql`
   - `supabase/migrations/202612300002_rls_and_storage.sql`
   - `supabase/seed.sql`
3. Verify RLS isolation using `supabase/tests/rls_isolation_test.sql`.
4. Confirm Storage bucket `resumes` is set to **Private**, max size `5 MB`, allowed MIME `application/pdf`.
5. (Optional) Enable Google OAuth under **Authentication → Providers → Google** and add your Vercel callback URL to **Redirect URLs**.
6. Copy `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWKS_URL`, and the pooled/direct Postgres `DATABASE_URL`.

## 2. FastAPI Backend (Container Hosting — Render / Fly.io / Railway / Cloud Run)
Build context: `apps/api/Dockerfile` (multi-stage, non-root `appuser`, port `8000`, `/healthz` health check).

Required production environment variables:
```env
APP_ENV=production
AUTH_MODE=supabase
ENABLE_DEMO_MODE=false
DATABASE_URL=postgresql+asyncpg://<user>:<pass>@<host>:5432/postgres
ALLOWED_ORIGINS=https://your-frontend.vercel.app
SUPABASE_URL=https://<project-ref>.supabase.co
SUPABASE_SERVICE_ROLE_KEY=<server-only-secret>
SUPABASE_JWKS_URL=https://<project-ref>.supabase.co/auth/v1/.well-known/jwks.json
SUPABASE_STORAGE_BUCKET=resumes
STORAGE_BACKEND=supabase
GEMINI_API_KEY=<server-only-gemini-key>
GEMINI_CHAT_MODEL=gemini-2.5-flash
GEMINI_EMBEDDING_MODEL=gemini-embedding-001
EMBEDDING_DIMENSION=768
```
> Production guardrails in `app/core/config.py` refuse startup if `AUTH_MODE=local_demo`, `DATABASE_URL` uses SQLite, or `ENABLE_DEMO_MODE=true`.

## 3. Next.js Frontend (Vercel)
1. Import repository on Vercel and set **Root Directory** to `apps/web`.
2. Configure environment variables:
   ```env
   NEXT_PUBLIC_API_BASE_URL=https://your-backend-host.example.com
   NEXT_PUBLIC_AUTH_MODE=supabase
   NEXT_PUBLIC_ENABLE_DEMO_MODE=false
   NEXT_PUBLIC_SUPABASE_URL=https://<project-ref>.supabase.co
   NEXT_PUBLIC_SUPABASE_ANON_KEY=<public-anon-key>
   ```
3. Framework preset: **Next.js** (automatic `npm run build`).
4. Ensure backend `ALLOWED_ORIGINS` matches your deployed Vercel origin exactly.

## 4. Local Docker Compose
```bash
cp .env.example .env
docker compose up --build
```
- Frontend: http://localhost:3000
- Backend OpenAPI Docs: http://localhost:8000/docs
- PostgreSQL + pgvector: `localhost:5432`
