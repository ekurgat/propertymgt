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
  --superuser-url postgresql://postgres:<password>@localhost:5433/postgres

# 4. Tests
cd backend && .venv/Scripts/python -m pytest -v
```

See `backend/.env.example` for the settings the backend reads.
