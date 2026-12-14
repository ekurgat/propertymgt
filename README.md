# TenMS

Multi-company property management SaaS: FastAPI + PostgreSQL backend, React frontend.

## Prerequisites

- Docker Desktop
- Python 3.13
- Node 22

## Getting started

```bash
# 1. Database (set TENMS_PG_SUPERUSER_PASSWORD in a root .env first)
docker compose up -d

# 2. Backend environment
python -m venv backend/.venv
backend/.venv/Scripts/python -m pip install -e "backend[dev]"

# 3. Create roles + databases; writes backend/.env on first run (safe to re-run)
backend/.venv/Scripts/python backend/scripts/bootstrap_db.py \
  --superuser-url postgresql://postgres:<password>@127.0.0.1:5433/postgres

# 4. Tests
cd backend && .venv/Scripts/python -m pytest -v
```

See `backend/.env.example` for the settings the backend reads.

## Deploying to Vercel

One Vercel project serves both halves (`vercel.json`): the frontend build (`frontend/dist`)
as static files, and the FastAPI app as one Python function (`api/index.py`) that every
`/api/*` request is rewritten to. Its dependencies are in the root `requirements.txt`; keep
that list in step with `backend/pyproject.toml`.

A serverless host has no disk and no long-running process, so production sets:

| Variable | Value |
| --- | --- |
| `ENV` | `prod` |
| `DATABASE_URL`, `OWNER_DATABASE_URL`, `PLATFORM_DATABASE_URL` | the three roles on a hosted PostgreSQL (direct, non-pooled connections: the jobs use session advisory locks) |
| `JWT_SECRET`, `TENMS_SECRET_KEY` | generated secrets (see `backend/.env.example`) |
| `FRONTEND_BASE_URL`, `PUBLIC_BASE_URL` | the site's https URL |
| `STORAGE_BACKEND` | `db` (uploads go to the `stored_files` table) |
| `JOBS_ENABLED` | `false` (no jobs loop) |
| `CRON_SECRET` | a random string; Vercel Cron sends it to `GET /api/cron/jobs`, which runs the jobs |
| `EMAIL_BACKEND`, `SMTP_*` | `smtp` and the mail server, once there is one |

Migrations are not run by the deploy: run `alembic upgrade head` against the hosted database
(with `OWNER_DATABASE_URL`) before deploying code that needs them.

Limits to know: Vercel caps a request body at 4.5 MB, so a tenancy agreement larger than
that is refused by the platform before it reaches the app; the cron in `vercel.json` runs
once a day (the Hobby plan's limit), so late penalties, platform billing and email retries
run daily rather than hourly.
