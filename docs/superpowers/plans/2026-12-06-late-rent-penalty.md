# Late Rent Penalty Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Automatically charge a company-set percentage of a month's unpaid rent when it is still unpaid after the rent due day; admins can waive it. Plus: the new TenMS logos in the app.

**Architecture:** Settings on `companies`; a `late_penalties` table (one row per late invoice, UNIQUE) plus a ledger `charge` entry; a pure calculation + per-company apply function in `app/billing/penalties.py`; an hourly in-process job runner (`app/jobs/`) started from FastAPI `lifespan`; reports count net penalties as billed.

**Tech Stack:** FastAPI, SQLAlchemy 2, Postgres RLS, Alembic (raw SQL migrations), pytest; React 19 + Mantine + TanStack Query, Vitest.

**Spec:** `docs/superpowers/specs/2026-12-06-late-rent-penalty-design.md`

## Global Constraints

- Rate: percent, `0 < rate <= 50`, 2 decimals; null = penalties off.
- Base: `unpaid_rent = min(rent, max(0, balance_at_deadline - other_charges))`; `balance_at_deadline` = sum of the tenancy's ledger entries with `entry_date <= invoice.due_on`; `rent` = sum of the invoice's `rent` lines; `other_charges` = sum of the invoice's non-`rent` lines (water etc. — within the month rent counts as paid first, so the unpaid remainder is attributed to the other charges first). Penalty = `money(unpaid_rent * rate / 100)` (`app.billing.service.money`, cents). Skip when 0.
- Eligible invoice: `kind='monthly'`, status in (`open`,`closed`), `number` not null, `due_on < today`, `due_on >= company.late_penalty_since`, no `late_penalties` row; tenancy has no issued (`open`/`closed`) `final` invoice and (`end_date` is null or `end_date > due_on`); company `status='active'` and `late_penalty_rate` not null.
- Ledger charge: `entry_type='charge'`, `category='late_penalty'`, `entry_date = due_on + 1 day`, `invoice_id` = late invoice, description `f"Late payment penalty — {number} ({rate}% of KES {base})"` with rate printed without trailing zeros (`10%`, `7.5%`) and base `f"{base:,.2f}"`.
- Waive: `adjustment`, category `late_penalty`, amount `-penalty`, `entry_date = clock.today()`; **company admins only**; 409 `penalty_already_waived`.
- Audit actions: `late_penalty.charged` (actor null), `late_penalty.waived`.
- Dates: `app.clock.today()` (Africa/Nairobi) everywhere; tests monkeypatch it.
- Ledger stays append-only (no UPDATE on `ledger_entries`).

## Review Focus

1. Re-running the job (same day, next hour, two workers) never charges twice → `test_rerun_charges_once` + `test_unique_invoice_constraint` (Task 2).
2. Switching penalties on mid-history never charges old months → `test_skips_invoices_due_before_since` (Task 2).
3. Tenant in credit / fully paid by the due day pays nothing; arrears beyond rent never raise the base above rent → `test_no_penalty_when_paid_or_credit`, `test_base_capped_at_rent` (Task 2).
4. Payment dated after the due day doesn't prevent the penalty; payment dated on the due day does → `test_payment_on_due_day_counts` (Task 2).
5. A failing company doesn't stop the others; another company's data is never touched → `test_one_company_failure_isolated` (Task 3), `test_waive_other_company_404` (Task 4).

---

### Task 1: Penalty settings (migration, model, API, settings UI)

**Files:**
- Create: `backend/alembic/versions/0015_late_penalties.py`
- Modify: `backend/app/models/company.py`, `backend/app/models/billing.py` (add `LatePenalty`), `backend/app/models/__init__.py`, `backend/app/company/router.py`
- Modify: `frontend/src/api/types.ts`, `frontend/src/pages/settings/CompanySettingsPage.tsx`
- Test: `backend/tests/test_penalties.py` (new), `frontend/src/pages/settings/CompanySettingsPage.test.tsx` (create if absent)

**Interfaces:**
- Produces: `Company.late_penalty_rate: Decimal | None`, `Company.late_penalty_since: date | None`; model `LatePenalty` (`id, company_id, tenancy_id, invoice_id, rate, base_amount, amount, ledger_entry_id, waived_at, waived_by, waive_reason, waive_entry_id, created_at`); API field `late_penalty_rate: str | None` ("10.00") on `GET/PUT /api/company`, read-only `late_penalty_since: date | None` on the response.

Migration 0015 (raw SQL like 0013):
- `ALTER TABLE companies ADD COLUMN late_penalty_rate numeric(5,2) CHECK (late_penalty_rate > 0 AND late_penalty_rate <= 50), ADD COLUMN late_penalty_since date`.
- `CREATE TABLE late_penalties` with the columns above; `invoice_id bigint NOT NULL UNIQUE`; composite FKs `(tenancy_id, company_id) → tenancies`, `(invoice_id, tenancy_id, company_id) → invoices(id, tenancy_id, company_id)`; `ledger_entry_id`/`waive_entry_id` `REFERENCES ledger_entries(id)`; `waived_by REFERENCES users(id)`; RLS policy `company_id = app_company_id()` plus a RESTRICTIVE `app_tenant_id() IS NULL` policy (staff-only, like 0012); `GRANT SELECT, INSERT, UPDATE ON late_penalties TO tenms_app; GRANT SELECT ON late_penalties TO tenms_platform`.
- downgrade drops table and columns.

- [ ] **Step 1: Failing tests** in `test_penalties.py` (reuse the `acme`/`fixed_today` fixture pattern from `tests/test_billing.py`; move shared helpers there only if a helper module already exists, else copy the minimal fixture):
  - `test_settings_rate_roundtrip`: admin `PUT /api/company` with existing settings + `late_penalty_rate: "10"` → 200, response `late_penalty_rate == "10.00"`, `late_penalty_since == "2026-10-01"` (frozen today). PUT again with `"5"` → since unchanged. PUT with `null` → rate null, since null.
  - `test_settings_rate_validation`: `"0"`, `"50.01"`, `"-1"` → 422; `"50"` → 200.
  - `test_staff_cannot_set_rate`: company_staff PUT → 403.
- [ ] **Step 2:** `cd backend && .venv/Scripts/python -m pytest tests/test_penalties.py -q` → FAIL.
- [ ] **Step 3:** Migration + models; `CompanySettingsIn.late_penalty_rate: Decimal | None = Field(default=None, gt=0, le=50, max_digits=5, decimal_places=2)`; in `update_company`, set `late_penalty_since = clock.today()` when rate goes null→value, `None` when value→null (include both in the audit data). `CompanyOut` serialises the rate as `"10.00"` and adds `late_penalty_since`.
- [ ] **Step 4:** `alembic upgrade head` on dev, run tests → PASS.
- [ ] **Step 5: Frontend.** Settings page section "Late payment penalty": a Switch "Charge a late payment penalty" and a NumberInput "Penalty rate (%)" (shown when on, 0.01–50). Helper text: `Charged automatically the day after the due day (the {ordinal(due_day)}) on rent still unpaid. Only months due after you switch this on are charged.` (`ordinal`: 1st, 2nd, 3rd, 4th … 21st, 22nd, 23rd; reuse an existing helper if `frontend/src/format.ts` has one). Payload sends `late_penalty_rate: on ? toMoneyString(rate) : null`. Test: toggling on + entering 10 sends `late_penalty_rate: "10.00"`; off sends `null`. Run `npx vitest run src/pages/settings` → PASS; `npx tsc -b` clean.
- [ ] **Step 6: Commit** `feat: late payment penalty settings`.

### Task 2: Penalty calculation and charging

**Files:**
- Create: `backend/app/billing/penalties.py`
- Modify: `backend/app/billing/service.py` (`void_invoice` waives the penalty)
- Test: `backend/tests/test_penalties.py`

**Interfaces:**
- Consumes: Task 1 models.
- Produces:
  - `unpaid_rent(rent: Decimal, other_charges: Decimal, balance_at_deadline: Decimal) -> Decimal`
  - `penalty_amount(unpaid: Decimal, rate: Decimal) -> Decimal`
  - `apply_late_penalties(db: Session, company_id: int, today: date) -> list[LatePenalty]` — caller has set RLS context for `company_id`; locks each tenancy (`service.lock_tenancies`) before re-checking "no penalty yet" and inserting; returns new rows.
  - `waive_penalty(db: Session, penalty: LatePenalty, *, reason: str, actor_user_id: int | None) -> LatePenalty` — 409 `penalty_already_waived`.

- [ ] **Step 1: Failing tests** (all set rate 10 with since ≤ the invoice due date unless stated; build invoices with a billing run via the API like `_issue_run` in test_billing; advance `CLOCK["today"]`; call `apply_late_penalties` inside `AppSession` + `set_context`):
  - `test_unpaid_rent_rule`: `unpaid_rent(20000, 0, 25000) == 20000`; `(20000, 0, 3000) == 3000`; `(20000, 0, 0) == 0`; `(20000, 0, -500) == 0`; `(20000, 900, 900) == 0`; `(20000, 900, 1900) == 1000`. `penalty_amount(Decimal("3333.33"), Decimal("7.5")) == Decimal("250.00")`.
  - `test_charges_full_rent_when_nothing_paid`: rent 19000, no payment, day after due → one penalty 1900.00; ledger row `charge/late_penalty`, `entry_date == due_on + 1`, description `Late payment penalty — {number} (10% of KES 19,000.00)`; audit `late_penalty.charged`.
  - `test_partial_payment`: pay 15000 on/before due → penalty 400.00.
  - `test_no_penalty_when_paid_or_credit`: paid 19000 → none; paid 25000 → none.
  - `test_old_arrears_paid_first`: previous month unpaid 3000, this month pays 19000 before due → penalty 300.00 (owner's oldest-first rule).
  - `test_base_capped_at_rent`: arrears 50000 + rent 19000 unpaid → penalty 1900.00.
  - `test_water_not_in_base`: invoice with rent 19000 + water 900; tenant pays 19000 by the due day (balance 900) → no penalty; pays 18000 (balance 1900) → penalty 100.00.
  - `test_payment_on_due_day_counts`: payment dated due_on clears it; dated due_on+1 doesn't.
  - `test_not_before_due_passed`: today == due_on → nothing.
  - `test_rerun_charges_once`: run twice → one row.
  - `test_unique_invoice_constraint`: inserting a second `late_penalties` row for the same invoice raises IntegrityError.
  - `test_catch_up_after_downtime`: today = due_on + 40 days, two late months → two penalties, each dated its own `due_on + 1`.
  - `test_skips_invoices_due_before_since`: since = after first invoice's due → only the later one charged.
  - `test_skips_void_move_in_final_and_ended`: void monthly, move_in invoice, tenancy with issued final invoice, tenancy `end_date <= due_on` → none.
  - `test_skips_when_off_or_company_not_active`.
  - `test_late_issued_invoice_uses_its_due_on`: run issued late gets `due_on = billed_on + 7`; no penalty until that has passed.
  - `test_waive`: waive → adjustment −amount, category late_penalty, row `waived_*` set, `waive_entry_id` set, audit `late_penalty.waived`; second waive → 409 `penalty_already_waived`; balance back to pre-penalty.
  - `test_void_waives_penalty`: open invoice with penalty and no payments → void → penalty waived with reason `Invoice voided`.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** Implement in `penalties.py`. Find candidates with one query over `Invoice` joined to `Tenancy` with the Global Constraints filters (NOT EXISTS `late_penalties`, NOT EXISTS issued final invoice), ordered by `due_on, id`. Per candidate: lock tenancy, re-check no penalty, compute `balance_at_deadline` (ledger sum, `entry_date <= due_on`) and rent, insert ledger entry then `LatePenalty`, audit. `void_invoice`: after posting reversals, if an unwaived penalty exists for the invoice call `waive_penalty(..., reason="Invoice voided")`.
- [ ] **Step 4:** run → PASS; full `pytest -q` still green.
- [ ] **Step 5: Commit** `feat: charge late rent penalties`.

### Task 3: Hourly job runner

**Files:**
- Create: `backend/app/jobs/__init__.py`, `backend/app/jobs/runner.py`, `backend/app/jobs/late_penalties.py`
- Modify: `backend/app/main.py` (lifespan), `backend/app/config.py` (`jobs_enabled: bool = True`), `backend/.env.example`
- Test: `backend/tests/test_jobs.py`

**Interfaces:**
- Consumes: `penalties.apply_late_penalties`.
- Produces: `run_late_penalties(today: date) -> int` (total charged); `JOBS: list[Callable[[date], object]]`; `run_due_jobs(today: date) -> None` (takes `pg_try_advisory_lock(7351001)` on a platform-engine connection, skips if not acquired, runs each job, logs exceptions, unlocks); `lifespan` starts an asyncio task calling `run_due_jobs(clock.today())` via `asyncio.to_thread` 60 s after startup and then every 3600 s, only when `settings.jobs_enabled and settings.env != "test"`; cancelled on shutdown.
- `run_late_penalties`: list `Company.id` where `status='active' AND late_penalty_rate IS NOT NULL` via `PlatformSession`; for each, its own `AppSession` + `set_context(company_id=…, user_id=None)` + `apply_late_penalties` + commit; an exception rolls back that company only, is logged with `logger.exception`, and the loop continues.

- [ ] **Step 1: Failing tests:** `test_run_late_penalties_across_companies` (two companies on, one off → only the two charged; returns total); `test_one_company_failure_isolated` (monkeypatch `apply_late_penalties` to raise for company A → B still charged); `test_advisory_lock_skips_when_held` (hold the lock on another connection → `run_due_jobs` runs no job); `test_jobs_not_started_in_test_env` (TestClient startup creates no task — assert the module-level task handle is None).
- [ ] **Step 2:** run → FAIL. **Step 3:** implement. **Step 4:** run → PASS; start the dev server and confirm the log line `jobs: late_penalties charged N` after ~60 s (set `JOBS_ENABLED=true`).
- [ ] **Step 5: Commit** `feat: hourly background jobs; late penalties job`.

### Task 4: Waive endpoint, statement display, admin-only action

**Files:**
- Modify: `backend/app/billing/router.py` (or `app/tenants/router.py` next to the ledger route), `backend/app/tenants/schemas.py` (`LedgerEntryOut`), `backend/app/tenants/router.py` (`tenancy_ledger`), `backend/tests/test_isolation.py`
- Modify: `frontend/src/api/types.ts`, `frontend/src/pages/tenants/TenancyRecords.tsx`
- Test: `backend/tests/test_penalties.py`, `frontend/src/pages/tenants/StatementTab.test.tsx`

**Interfaces:**
- Produces: `POST /api/penalties/{penalty_id}/waive` body `{reason: str (1–200, stripped)}` → 200 `{id, amount, waived_at, waive_reason}`; guard `require_role("company_admin")`; 404 for unknown/other company. `LedgerEntryOut` gains `penalty_id: int | None` and `penalty_waived: bool` (set on the penalty's charge entry only, via a lookup of `late_penalties` by `ledger_entry_id`).

- [ ] **Step 1: Failing tests:** `test_waive_endpoint_admin_only` (staff → 403, admin → 200, again → 409); `test_waive_other_company_404`; `test_ledger_shows_penalty_id` (charge entry has `penalty_id`, `penalty_waived` false → true after waive). Add `("POST", "/api/penalties/{penalty_id}/waive", {"reason": "x"})` to `COMPANY_SCOPED_ROUTES` with a fixture penalty for company B. Frontend: statement row with `penalty_id` shows a "Waive" button for admins only; clicking opens a modal with a required Reason, submit posts `{reason}` and refetches `['tenancy', id, 'ledger']`; a waived penalty shows a "Waived" badge and no button.
- [ ] **Step 2:** run → FAIL. **Step 3:** implement (admin check in the UI uses the pattern `me?.companies.find((c) => c.id === me.active_company_id)?.role === 'company_admin'`). **Step 4:** backend + `npx vitest run` + `npx tsc -b` → PASS.
- [ ] **Step 5: Commit** `feat: admins can waive a late penalty from the statement`.

### Task 5: Reports count penalties as billed

**Files:** Modify `backend/app/reports/service.py` (`billed_by_month`). Test: `backend/tests/test_reports_more.py`.

**Interfaces:** `billed_by_month` signature unchanged; it adds, per (month of `entry_date`, property), the sum of ledger entries with `category='late_penalty'` (charges and waive adjustments, so net) to the invoice-line totals. Reports don't break billed down by category, so no new column.

- [ ] **Step 1: Failing test** `test_penalty_counts_as_billed_in_its_month`: penalty 1900 dated Nov 7 → collections report November billed rises by 1900; after waive (Nov 20) → back to the original.
- [ ] **Step 2:** FAIL. **Step 3:** implement. **Step 4:** full `pytest -q` → PASS.
- [ ] **Step 5: Commit** `feat: late penalties count as billed in reports`.

### Task 6: TenMS logos

**Files:**
- Source: `docs/TenMsLogo1.png` (navy — for light backgrounds), `docs/TenMsLogo2.png` (teal/amber/white — for dark backgrounds); both 2048² RGBA with transparent background.
- Create: `frontend/src/assets/logo-light-bg.png`, `frontend/src/assets/logo-dark-bg.png` (cropped to content, 512 px tall max, optimised < 100 KB), `frontend/src/components/BrandLogo.tsx`, `frontend/public/favicon.png` (64², icon part of the navy logo); Modify `frontend/index.html` (favicon), `frontend/src/pages/auth/AuthShell.tsx`, `frontend/src/layout/BackOfficeShell.tsx`, `frontend/src/layout/PortalShell.tsx`.

**Interfaces:** `BrandLogo({ surface?: 'light' | 'dark' | 'auto', height?: number })` — `auto` follows Mantine's computed colour scheme (`useComputedColorScheme`); `light` surface → navy logo, `dark` surface → colour logo; `alt="TenMS"`. Use `surface` matching the actual background (the sidebar rail is dark in both schemes → `dark`).

- [ ] **Step 1:** Resize/crop with Pillow from the backend venv (`Image.getbbox()` on alpha, `thumbnail`, `optimize=True`); keep the originals in `docs/`.
- [ ] **Step 2: Failing test** `BrandLogo.test.tsx`: light scheme → `img` src contains `logo-light-bg`; dark → `logo-dark-bg`; `surface="dark"` in light scheme → `logo-dark-bg`.
- [ ] **Step 3:** Implement and place: auth screen above the form, sidebar top in place of the text wordmark, portal header, favicon. **Step 4:** vitest + tsc → PASS; screenshot login and dashboard in both schemes.
- [ ] **Step 5: Commit** `feat: TenMS logo in light and dark mode`.
