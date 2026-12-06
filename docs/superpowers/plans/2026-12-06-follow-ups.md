# Plan 2 Follow-ups Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Close the deploy blockers and the worthwhile deferred follow-ups from `docs/superpowers/plans/2026-12-05-tenms-2-rulings.md` ("Deferred follow-ups").

**Architecture:** An ASGI-level byte counter for uploads; a transactional email outbox drained by the existing in-process job runner (`app/jobs/runner.py`); a batch of small targeted fixes; a migration round-trip test.

**Tech Stack:** FastAPI/Starlette ASGI, SQLAlchemy 2, Postgres RLS, Alembic raw-SQL migrations, pytest; React 19 + Mantine + React Router (BrowserRouter), Vitest.

**Spec:** `docs/superpowers/plans/2026-12-05-tenms-2-rulings.md` (follow-up list) and `docs/superpowers/specs/2026-12-04-tenms-design.md`. Decisions below were made by the controller (owner said "carry on").

## Global Constraints
- Upload limit stays `statements.MAX_BYTES + UPLOAD_ENVELOPE` for `UPLOAD_PATHS`; over-limit → 413 `{"detail": "file_too_large"}`.
- Email body is stored encrypted with `app.crypto.encrypt` and set to NULL once sent or finally failed. Never log bodies outside the dev console sender.
- An email queued by a request that rolls back is never sent.
- Email retry schedule after a failed attempt: 1, 5, 15, 60, 240 minutes; after 6 failed attempts status `failed` (logged at ERROR on `app.jobs`).
- Jobs keep using `app/jobs/runner.py`; each job has its own interval and advisory lock key.
- Don't touch the late-penalty code paths except where a task says so.

## Review Focus
1. A chunked upload with no Content-Length larger than the limit is refused before it is fully read → `test_chunked_upload_over_limit_413` (Task 1).
2. Two workers draining the outbox never send one email twice → `test_outbox_claim_skips_locked` (Task 2).
3. A password-reset email (no company context) is still queued and sent → `test_password_reset_email_queued_without_company` (Task 2).
4. Existing tests that read `ConsoleEmailSender.sent` after a request keep passing (emails still go right after commit) (Task 2).
5. Leaving the readings page with unsaved values asks first; saving then leaving does not (Task 3).

---

### Task 1: Byte-counting upload limit

**Files:** Modify `backend/app/main.py` (replace the `upload_limit` http middleware with a pure ASGI middleware class, e.g. `UploadLimitMiddleware` in new `backend/app/upload_limit.py`); Test: `backend/tests/test_upload_limit.py` (new).

**Interfaces:** `UploadLimitMiddleware(app, paths: set[str], limit: int)` — for `POST` to a path in `paths`: reject early (413) when Content-Length > limit (keep current behaviour); otherwise wrap `receive` to count body bytes and, once the count exceeds `limit`, stop reading and send 413 `file_too_large` (if the response hasn't started) — the downstream app must not get the rest of the body.

- [ ] Failing tests: `test_content_length_over_limit_413` (existing behaviour); `test_chunked_upload_over_limit_413` (send a generator body without Content-Length via httpx/TestClient, size limit+1 → 413, and the endpoint's handler was not reached — patch the limit small for the test); `test_upload_under_limit_ok` (normal statement upload still works, reuse an existing fixture from tests/test_payments.py or test_imports.py).
- [ ] Implement, run focused + full backend suite, commit `fix: enforce the upload size limit on streamed bodies`.

### Task 2: Transactional email outbox with retries

**Files:** Create `backend/alembic/versions/0016_email_outbox.py`, `backend/app/jobs/email_outbox.py`; Modify `backend/app/emailer.py`, `backend/app/models/` (new `EmailOutbox` model), `backend/app/jobs/runner.py` (per-job interval + lock key), the four call sites (`auth/router.py`, `billing/runs.py`, `payments/router.py`, `staff/router.py`) only as needed; Test: `backend/tests/test_email_outbox.py`.

**Interfaces / decisions:**
- Table `email_outbox(id bigint identity PK, company_id bigint NULL REFERENCES companies(id), to_addr text NOT NULL, subject text NOT NULL, body_enc text NULL, status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','sent','failed')), attempts int NOT NULL DEFAULT 0, next_attempt_at timestamptz NOT NULL DEFAULT now(), last_error text, created_at timestamptz NOT NULL DEFAULT now(), sent_at timestamptz)`; index on `(status, next_attempt_at)`. RLS enabled; `tenms_app` gets INSERT only, policy `WITH CHECK (company_id IS NULL OR company_id = app_company_id())`; `tenms_platform` gets SELECT, UPDATE. Add to tests/test_rls.py lists as the existing tests require.
- `get_after_commit_sender` keeps its name and signature but returns an `OutboxSender(db, sender, tasks)`: `send(to, subject, body)` inserts a row in the request's own session (so rollback = never sent) with `company_id` from the session's current `app.company_id` setting (NULL when empty), then schedules `deliver(outbox_id, sender)` as a background task (runs after commit). The request session must be reachable — add the DB session dependency to `get_after_commit_sender` (use the same function-scoped dependency the routers use).
- `deliver(outbox_id, sender) -> bool` (in `app/jobs/email_outbox.py`): platform session; claim the row with `SELECT … FOR UPDATE SKIP LOCKED` where status='pending'; decrypt, `sender.send`, on success status 'sent', `sent_at`, `body_enc=NULL`; on exception attempts+1, `last_error` (exception class + message, truncated 500), `next_attempt_at = now() + schedule[attempts-1]`, or status 'failed' + body NULL after 6 attempts. Commit per email.
- `drain_outbox(today) ` job: claim up to 50 due pending rows (`next_attempt_at <= now()`, SKIP LOCKED) and deliver each with `get_email_sender()`; log `jobs: email_outbox sent X failed Y`. Registered in the runner with a 60 s interval; penalties stay hourly. Runner: each job has `(fn, interval_seconds, lock_key)`; the loop wakes every 60 s and runs jobs whose interval has elapsed.
- Tests: `test_queued_email_sent_after_commit` (request → row sent, body NULL, ConsoleEmailSender got it); `test_rolled_back_request_sends_nothing`; `test_failed_send_retries_with_backoff` (fake sender raising → attempts 1, next_attempt_at ≈ +1 min; drain after time passes → sent); `test_gives_up_after_six_attempts` (status failed, body NULL); `test_outbox_claim_skips_locked` (row locked in another platform connection → drain skips it); `test_password_reset_email_queued_without_company` (company_id NULL row, sent); `test_body_encrypted_at_rest` (raw column ≠ body). All existing email-asserting tests must still pass unchanged or with minimal fixture changes.
- Commit `feat: transactional email outbox with retries`.

### Task 3: Small fixes batch

**Files:** as found; tests next to existing ones.
- (a) Billing run page (`frontend/src/pages/billing/BillingRunPage.tsx` ~145-170): a draft run that is not the latest must not offer Refresh (the API answers `run_not_latest`). Use what the run API already exposes (check `BillingRun` out schema for an `is_latest`/similar; if absent add `is_latest: bool` to the run detail response in `backend/app/billing/router.py`/schemas). For a non-latest draft with missing tenancies show: "Newer runs exist, so this run can't be refreshed. Late enrolments are billed in the latest run." Tests backend (field) + frontend (no Refresh button, message shown).
- (b) `put_mpesa` (`backend/app/mpesa/router.py:137`): load the config row `with_for_update()` before reading/changing it. Test: existing tests pass; add a unit check that the select uses FOR UPDATE only if cheap, otherwise note in report.
- (c) Meter readings page: warn before leaving with unsaved values. The app uses `BrowserRouter` (no data router, so `useBlocker` is unavailable): add a `beforeunload` handler while dirty, and intercept in-app navigation by guarding the page's own links/nav where practical; if full in-app blocking needs a data router, implement `beforeunload` + a visible "Unsaved readings" indicator and report the limitation. Test the dirty indicator and that beforeunload is registered only while dirty.
- (d) Portal overview (`backend/app/portal/router.py:176`): replace the per-tenancy `tenancy_balance` loop (and any other per-row queries in that function) with one grouped query. Test: existing portal tests pass; add a test asserting the number of SQL statements for a tenant with 3 tenancies is constant (use a SQLAlchemy `before_cursor_execute` counter) — compare 1 vs 3 tenancies.
- Commit `fix: follow-ups — run refresh banner, M-Pesa settings lock, unsaved readings warning, portal overview queries`.

### Task 4: Migration round-trip test

**Files:** Test `backend/tests/test_migrations.py` (new).
- Create a scratch database (name `tenms_migrate_test_<random>`) with the owner/superuser URL the test config already has (inspect `tests/conftest.py` for which URL can CREATE DATABASE; if none can, skip with a clear reason), run `alembic upgrade head`, `downgrade base`, `upgrade head` against it (empty DB), drop it in a finally. Mark it `@pytest.mark.slow` only if a marker already exists; otherwise plain.
- Fix any downgrade that fails on an empty database (report each).
- Commit `test: migrations upgrade, downgrade and re-upgrade cleanly`.
