# Plan 2 follow-ups — rulings and what is still open

Plan: `2026-12-06-follow-ups.md`. Commits 29ce17d..f868988 on `feat/foundation`.
Final suites: backend 483 passed + 1 skipped, frontend 212 passed, tsc and ruff clean.

## Done
- Request body limits: statements/imports keep their cap, company logo has its own cap, every other request is capped at 1 MiB (pure ASGI, counts streamed bytes, 413 `file_too_large`). Closes the "reverse-proxy body limit" deploy blocker in the app itself; a proxy limit is still good practice.
- Email outbox (migrations 0016, 0017): emails are queued in the same transaction as the action, sent after commit, retried 1/5/15/60/240 min, given up after 6 attempts; bodies encrypted and wiped once sent/failed; sent/failed rows purged after 90 days. Delivery is at-least-once (a crash between SMTP send and commit can resend).
- Outside dev/test the server refuses to start unless `EMAIL_BACKEND=smtp` and `SMTP_HOST` are set.
- Billing run page: a stale (non-latest) draft with missing tenancies offers no Refresh, disables Issue and points to the latest run.
- M-Pesa settings save locks the row; meter readings page warns before closing the tab with unsaved values (in-app navigation is not blocked: the app uses BrowserRouter); portal overview uses grouped queries.

## Rulings
- Email is queued in the endpoint's own session; M-Pesa receipts are queued in the receipt's own company-scoped session (`bind_session`).
- Jobs must be idempotent: every worker process may run each job once per interval.

## Still open
- Migration round-trip test (`backend/tests/test_migrations.py`) skips locally: no database role can CREATE DATABASE. Run it once with `ALTER ROLE tenms_owner CREATEDB;` or `TEST_ADMIN_DATABASE_URL` set to a superuser URL. Until then the downgrades (incl. 0016/0017) are unverified.
- Minor, can wait: two admins saving M-Pesa settings for the first time at the same instant → one gets a 500 (retry works); no unmount test for the readings warning; no direct parity test for the grouped invoice totals.
