# TenMS Plan 2 — Core operations (tenants → billing → payments → portal)

Date: 2026-12-05. Spec: `docs/superpowers/specs/2026-12-04-tenms-design.md` (read §6–§10).
Builds on Plan 1 (branch `feat/foundation`). Goal: a company can run its whole monthly cycle
and tenants can use the portal. Executed task-by-task by subagents; each task ends green
(`backend: .venv/Scripts/python -m pytest -q` + `.venv/Scripts/ruff check .`;
`frontend: npx vitest run && npx tsc -b && npm run lint`) and with one commit.

## Conventions (all tasks)
- Follow existing patterns: `app/properties/router.py` (routers, `Ctx` deps, `_audit`, 404 via RLS),
  `alembic/versions/0001_foundation.py` (raw SQL migration with RLS + grants),
  `tests/test_company_properties.py` / `tests/factories.py` (API tests), `tests/test_rls.py`
  (the catalog guard: every company-scoped table must be listed in the per-table isolation test).
- Money: `numeric(12,2)` / `Decimal`; serialise as strings in JSON (as `default_rent` already is).
- Business dates use Africa/Nairobi (`zoneinfo.ZoneInfo("Africa/Nairobi")`); add `app/clock.py`
  with `today() -> date` (monkeypatchable in tests).
- Every money-affecting action writes `audit_log`.
- Error codes are snake_case strings in `{"detail": code}`; add friendly text for new codes to
  `frontend/src/pages/auth/errors.ts`.
- Frontend: Mantine 9, TanStack Query, `api()` from `src/api/client.ts`, types in
  `src/api/types.ts`, `formatKsh` from `src/format.ts`. Pages under `src/pages/<area>/`.

## Schema (migration `0002_operations.py`)
All tables: `id bigint GENERATED ALWAYS AS IDENTITY`, `company_id bigint NOT NULL REFERENCES
companies(id)`, `created_at`, RLS `FOR ALL USING/WITH CHECK (company_id = app_company_id()
AND tenant_visible(...))` — see "Tenant restriction". Composite FKs `(x_id, company_id)` like
units→properties so cross-company references are impossible (add `UNIQUE (id, company_id)` on
referenced tables incl. `units`).

- `companies` add: `invoice_number_format text NOT NULL DEFAULT 'INV{n}KE'`,
  `next_invoice_number bigint NOT NULL DEFAULT 1001`, `account_number_format text NOT NULL
  DEFAULT 'A{n}'`, `next_account_number bigint NOT NULL DEFAULT 1001`.
  Allocation: `UPDATE companies SET next_x = next_x + 1 WHERE id = app_company_id()
  RETURNING next_x - 1` (row lock ⇒ no duplicates). `{n}` is the only placeholder.
- `tenants`: title, full_name NOT NULL, email (lowercased, nullable), phone, id_number,
  emergency_name, emergency_phone, `user_id bigint REFERENCES users(id)` nullable.
  Unique `(company_id, email)` where email not null.
- `tenancies`: tenant_id, unit_id, start_date, end_date null, monthly_rent, deposit_amount,
  account_number text NOT NULL, status `active|ended`, `UNIQUE (company_id, account_number)`,
  partial unique `(unit_id) WHERE status='active'`.
- `tenancy_charges`: tenancy_id, category `internet|service_charge|power|garbage|other`,
  name text, amount numeric. (Recurring monthly charges.)
- `meter_readings`: unit_id, reading_date date, value numeric(12,2) ≥ 0, entered_by bigint
  users, `UNIQUE (unit_id, reading_date)`.
- `billing_runs`: period date (1st of billed month), status `draft|issued`, created_by,
  issued_at, issued_by; `UNIQUE (company_id, period)`.
- `invoices`: tenancy_id, billing_run_id null, kind `move_in|monthly|final`, number text null
  until issued (`UNIQUE (company_id, number)`), period date, billed_on date, due_on date,
  status `draft|open|closed|void`, balance_bf numeric (snapshot at issue), void_reason,
  issued_at.
- `invoice_lines`: invoice_id, category (`rent|water|power|internet|service_charge|garbage|
  deposit|damages|other`), description, quantity numeric null, rate numeric null, amount,
  meta jsonb (water: `{prev_value, prev_date, curr_value, curr_date, reading_id}`).
- `payments`: tenancy_id null, invoice_id null, amount > 0, paid_at timestamptz, method
  `mpesa|bank|cash|other`, reference text null, account_ref text null (raw account typed by
  payer), payer_name, payer_phone, source `manual|statement|daraja|import`, status
  `matched|unmatched|reversed`, reversal_reason, entered_by null, statement_import_id null.
  Partial unique `(company_id, upper(reference)) WHERE reference IS NOT NULL` (duplicate guard).
- `ledger_entries`: tenancy_id, entry_date date, entry_type `charge|payment|adjustment|refund|
  opening_balance|deposit_held`, category text, amount numeric (signed: + increases what the
  tenant owes, − reduces it), description, invoice_id null, payment_id null, created_by.
- `statement_imports`: filename, uploaded_by, status `preview|committed`, rows jsonb,
  committed_at.
- `daraja_configs` (Task 9): shortcode, consumer_key_enc, consumer_secret_enc, callback_token
  unique, environment `sandbox|production`, registered_at. `daraja_callbacks`: raw jsonb,
  received_at, processed_at, error, payment_id.

### Tenant restriction
Add `app_tenant_id()` (from `app.tenant_id`, like `app_company_id()`). Policies on tenants,
tenancies, tenancy_charges, invoices, invoice_lines, payments, ledger_entries, meter_readings
also require `app_tenant_id() IS NULL OR <row belongs to that tenant>` (direct `tenant_id` on
tenants; via tenancy for the rest; meter_readings via units the tenant has/had a tenancy on).
`set_context` gains `tenant_id: int | None = None`. Staff requests leave it empty; portal
requests set it, so a tenant can never read another tenant's rows even with a bug in API code.
Tenants cannot write (portal endpoints are GET only; policies may stay FOR ALL since the API
never writes as tenant — but add an RLS test proving reads are restricted).

Grants: same pattern as 0001 (SELECT/INSERT/UPDATE to tenms_app; SELECT to tenms_platform).
No DELETE except `tenancy_charges`, `invoice_lines` (draft editing) — grant DELETE on those two.

## Money rules (spec §8 — the contract)
- Tenancy balance = `sum(ledger_entries.amount)`. Nothing else.
- Issuing an invoice: assign number; `balance_bf` = tenancy balance *before* posting this
  invoice's lines; post one `charge` ledger entry per line (category = line category,
  invoice_id set); status `open`; previous `open` invoice of that tenancy → `closed`.
  Invoice total = balance_bf + sum(lines). amount_paid = sum(matched payments with
  invoice_id = this). balance_due = total − amount_paid.
- Recording a matched payment: `invoice_id` = tenancy's current `open` invoice (null if none),
  ledger `payment` entry with amount = −payment.amount, category `payment`.
- Reversal: status `reversed`, reason required, ledger `adjustment` +amount, category
  `payment_reversal`; audited. Payments are never deleted.
- Void: only `open` invoice with no matched payments: status `void`, post reversing
  `adjustment` entries (−line amounts, category `void`), re-open the previously closed invoice
  of that tenancy if it was closed by this one.
- Deposit held per tenancy = deposit charged (category deposit) covered by payments − applied
  − refunded; R1 approximation: `min(deposit charged, total payments) − deposit applied −
  refunds` (document it in code).
- "Total invoiced" = sum of new charges only, never balance_bf.

## Tasks

### Task 1 — Schema 0002, models, RLS tests
Migration, SQLAlchemy models (`app/models/tenancy.py`, `billing.py`, `payments.py`), export from
`app/models/__init__.py`, `app_tenant_id`, `set_context(..., tenant_id=None)`, `app/clock.py`.
Extend `tests/test_rls.py` per-table isolation to every new table and add a tenant-restriction
test (tenant A1 sees own tenancy/invoice, not tenant A2's in same company). Update
`tests/conftest.py` clean_db truncation list. Commit `feat(db): operations schema with tenant RLS`.

### Task 2 — Tenants, tenancies, move-in invoice
`app/tenants/` router:
- `GET /api/tenants?q=&status=active|ended|all` → list with current unit/property, account
  number, balance. `POST /api/tenants/enrol` body: tenant fields + `unit_id, start_date,
  monthly_rent (default unit.default_rent), deposit_amount, account_number (optional — else
  allocated), charges: [{category,name,amount}], opening_reading (optional value), invite:
  bool` → creates tenant (or reuses by email in company), tenancy, charges, opening meter
  reading (dated start_date), and **issues a move-in invoice** (spec §8.5): deposit line +
  rent and each recurring charge pro-rated `(days_in_month - start_day + 1)/days_in_month`
  rounded to 2dp (or full if company `move_in_charge_mode='full'`); if a billing run for the
  next month is already `issued`, also add full next-month rent+charges lines. Errors:
  `unit_occupied` 409, `duplicate_account_number` 409, `unit_not_found` 404.
  If invite: create a `tenant` role invitation (reuse staff invitation code in
  `app/staff/router.py`; accepting links `tenants.user_id` by email).
- `GET /api/tenants/{id}` detail (profile + tenancies with charges, balance, deposit held).
  `PATCH /api/tenants/{id}` profile. `PATCH /api/tenancies/{id}` (rent, charges replace-all —
  affects future invoices only). `POST /api/tenancies/{id}/end` body `{end_date,
  final_reading?, apply_deposit: bool}` → final invoice (kind final: water from final reading,
  no rent pro-rating), optional deposit application (ledger `adjustment` category
  `deposit_applied` = −min(deposit held, balance)), status ended. `POST
  /api/tenancies/{id}/refund {amount, reason}` → ledger `refund` with +amount (money paid back to
  the tenant moves a credit balance back toward zero), audited.
- `GET /api/tenancies/{id}/ledger` (entries with running balance), `/invoices`, `/payments`,
  `/readings`. `POST /api/tenants/{id}/invite` (resend).
- Shared service `app/billing/service.py`: `allocate_invoice_number`, `allocate_account_number`,
  `tenancy_balance`, `issue_invoice(db, invoice)`, `create_invoice(...)` — used by Tasks 2–4.
- Unit vacancy: `UnitOut` gains `occupied: bool`, `tenant_name`, `tenancy_id` (property detail
  page); `PropertyOut` gains `occupied_count`.
Tests: enrol pro-rated (start 2026-11-16, rent 19000, 30-day month → 15/30 → 9500.00), full
mode, unit occupied 409, account number allocation format `A1001`, duplicate account 409,
ledger/balance after move-in, end tenancy + deposit application, isolation (other company's
unit id → 404). Commit `feat: tenants, tenancies and move-in invoices`.

### Task 3 — Meter readings, billing runs, invoices, PDF
- `GET /api/properties/{id}/readings-grid?date=` → per active unit: unit, tenant, meter no,
  previous reading (value,date), current reading for date if any, average consumption,
  flags (`lower_than_previous`, `unusual_jump` = consumption > 3× avg of last 3 periods).
  `POST /api/readings/bulk {reading_date, readings:[{unit_id,value}]}` upsert per (unit,date)
  — reject a value lower than previous (`reading_below_previous` 422 with unit id) unless
  `allow_lower: true`. `GET /api/units/{id}/readings`.
- Billing runs: `POST /api/billing-runs {period}` (period = first of month; default next month
  from `clock.today()`) → creates draft invoices for every active tenancy started before the
  period that has no invoice for that period yet. Lines: rent, each recurring charge, water =
  (latest reading ≤ today not yet billed − previous reading) × rate (property override →
  company default), with meta; no new reading ⇒ water 0 + flag `no_reading`. `409
  run_exists`. `GET /api/billing-runs`, `GET /api/billing-runs/{id}` (invoices with tenant,
  unit, property, lines, flags, totals per property). Draft line editing: `POST
  /api/invoices/{id}/lines`, `PATCH /api/invoice-lines/{id}`, `DELETE /api/invoice-lines/{id}`
  (draft only, else 409 `invoice_not_draft`). `POST /api/billing-runs/{id}/issue` → issue
  every draft invoice (service), run status issued, email each tenant with an email
  ("Invoice INV… issued", link to portal) via `app/emailer.py`. Due date = period month's
  `due_day`; billed_on = today.
- Invoices: `GET /api/invoices?status=&period=&property_id=&q=` (number, tenant, unit,
  property, period, total charges, balance_bf, total, paid, balance_due, status), `GET
  /api/invoices/{id}` (with lines + payments), `POST /api/invoices/{id}/void {reason}`
  (rules above; `409 invoice_has_payments`), `GET /api/invoices/{id}/pdf` → `application/pdf`.
- PDF with **reportlab** (add to dependencies): layout of `invoice Steve.pdf` (spec §10
  Invoice PDF) incl. Code128 barcode of invoice number (`reportlab.graphics.barcode`), company
  logo if present, printed timestamp. `app/billing/pdf.py: render_invoice_pdf(data) -> bytes`.
Tests: worked example from spec §8.1 (Nov: 23,600 total, pay 20,300 → Dec B/F 3,300, Dec total
25,460 with 2 m³ water at 180), no-reading flag, run_exists, line editing only on draft, void
rules, PDF starts with `%PDF`, readings lower-than-previous rejected. Commit
`feat: meter readings, billing runs, invoices and PDF`.

### Task 4 — Payments, suspense, statements, dashboard, reports
- `GET /api/payments?status=&q=&from=&to=`; `POST /api/payments {tenancy_id, amount, paid_at,
  method, reference?, payer_name?, payer_phone?}` (matched; `409 duplicate_reference`);
  `POST /api/payments/{id}/assign {tenancy_id}` (unmatched → matched; invoice = tenancy's open
  invoice at assignment); `POST /api/payments/{id}/reverse {reason}`.
- Statement upload: `POST /api/statements` multipart file (CSV or XLSX, ≤ 5 MB; add
  `openpyxl`) → parse M-Pesa PayBill statement export (header row located by scanning for
  "Receipt No"; columns Receipt No., Completion Time, Details, Transaction Status, Paid In,
  A/C No. / Account No., Other Party Info → payer phone/name). Only Completed rows with Paid In
  > 0. Each row → `matched` (account no ↔ tenancy.account_number, case-insensitive,
  stripped), `unmatched`, `duplicate` (reference exists), `invalid` (with reason). Store as
  `statement_imports` preview → response with rows + counts. `POST
  /api/statements/{id}/commit` → creates payments (source statement; unmatched → suspense).
  Ship a sample file `backend/tests/data/mpesa_statement_sample.csv` and test against it.
- Email tenant on payment received (if tenant has email).
- Dashboard `GET /api/dashboard` → `{collected_this_month, billed_this_month (new charges,
  excl. deposit), arrears_total (sum of positive balances of active tenancies), occupancy
  {occupied, total}, unmatched_payments, next_billing_date, recent_payments[5],
  collections_by_month[6] {month, billed, collected}}`.
- Reports: `GET /api/reports/arrears` (tenant, unit, property, balance, aging buckets 0–30,
  31–60, 61–90, 90+ by oldest-unpaid-first allocation; deposit excluded), `/collections?from=&to=`
  (by month × property: billed, collected), `/occupancy` (per property). Each supports
  `?format=csv` returning `text/csv`.
Tests for each incl. duplicate guard across manual+statement, reversal ledger, aging buckets.
Commit `feat: payments, statement import, dashboard and reports`.

### Task 5 — Tenant portal API
Role `tenant` memberships. `app/portal/router.py` with a `get_tenant_context` dependency:
company context + membership role tenant + `tenants.user_id = user` → `set_context(...,
tenant_id=t.id)`. Endpoints (GET): `/api/portal/overview` (profile, tenancies with property,
unit, rent, since, paybill, account number; balance; open invoices; recent payments),
`/api/portal/invoices` (summary cards: total invoiced = new charges only, total paid,
outstanding; rows: number, period, rent, water, internet, service, other, total, paid,
balance, status), `/api/portal/invoices/{id}` (+ `/pdf`), `/api/portal/payments` (date,
property, for month, amount, reference, invoice number; total & count),
`/api/portal/water` (readings with consumption; total consumption).
Staff routes must reject tenant role (they already use `require_role(admin, staff)`); `/auth/me`
memberships include tenant role so the frontend can route. Accepting a tenant invitation links
`tenants.user_id`. Tests: tenant sees only own data; other tenant's invoice id → 404; staff
endpoints → 403 for tenant. Commit `feat: tenant portal API`.

### Task 6 — Frontend: tenants & properties occupancy
Nav: Dashboard, Properties, Tenants, Meter readings, Billing, Invoices, Payments, Reports,
Settings. Tenants list (search, status filter, balance column coloured), Enrol tenant page
(stepper: tenant details → unit & terms incl. recurring charges & deposit → opening reading &
invite → review showing move-in invoice preview computed client-side), Tenant detail with tabs
Details / Tenancy (charges edit, end tenancy modal, refund) / Statement (ledger with running
balance) / Invoices / Payments / Water. Property detail units table shows occupancy + tenant
link. Tests for enrol form submit payload and list rendering. Commit.

### Task 7 — Frontend: readings, billing, invoices
Meter readings page: property select + date → editable grid (NumberInput per unit, prev
reading, consumption, flags as badges), save bulk. Billing page: runs history, "Generate run"
(period picker), run review (totals per property, flags, expandable invoices with draft line
add/edit/delete), Issue with confirm. Invoices page: filters, table, detail drawer/page with
lines, payments, Download PDF (`/api/invoices/{id}/pdf` link), Void with reason. Tests. Commit.

### Task 8 — Frontend: payments, dashboard, reports, settings additions
Payments page tabs: All / Suspense (unmatched with Assign) ; Record payment modal (tenant
search by name/account); Upload statement → preview table with status badges + counts →
Commit; Reverse with reason. Dashboard: stat cards + collections bar chart (Mantine Charts) +
recent payments. Reports page: Arrears / Collections / Occupancy tabs with CSV download.
Company settings: invoice number format, account number format, paybill, token paybill.
Tests. Commit.

### Task 9 — Frontend: tenant portal
When the active membership role is `tenant`, route to `/portal` with its own shell (top nav:
Overview, Invoices, Payments, Water; company switcher; logout; colour scheme). Pages per spec
§10 Tenant portal, mobile-friendly. Invoice detail modal + Download PDF. Water: AreaChart of
consumption + table. Tests. Commit.

### Task 10 — Import existing portfolio (spec §8.6)
Backend `app/imports/`: `GET /api/imports/template.csv` (one sheet, columns: property,
location, unit, unit_type, default_rent, meter_number, tenant_title, tenant_name, email, phone,
id_number, start_date, monthly_rent, deposit_held, opening_balance, last_reading,
last_reading_date, account_number, internet, service_charge, garbage). `POST /api/imports`
(CSV/XLSX) → validate every row (per-row errors), preview; `POST /api/imports/{id}/commit`
(all-or-nothing; posts `opening_balance` and `deposit_held` ledger entries, readings, no
invoices); `POST /api/imports/{id}/rollback` allowed while no invoice/payment touches its
tenancies. Track created ids in the import row. Frontend Import page under Settings. Commit.

### Task 11 — M-Pesa Daraja C2B (optional per company)
Settings › M-Pesa (admin): shortcode, consumer key/secret (encrypted with Fernet,
`TENMS_SECRET_KEY` env; add `cryptography`), environment; "Register URLs" calls Daraja
`/mpesa/c2b/v1/registerurl` via httpx (skip in tests by monkeypatching). Public
`POST /api/mpesa/{token}/validation` (accept) and `/confirmation`: log raw callback first,
then create payment (source daraja, dedupe by TransID, match by BillRefNumber), CSRF-exempt.
Runs on the platform role only to resolve token → company, then app role with context.
Commit.

### Task 12 — UI polish (impeccable) and end-to-end check
Run the `impeccable` skill over the back office and portal; then an end-to-end API smoke
script `backend/scripts/smoke_e2e.py` exercising signup → approve → property → enrol → readings
→ run → issue → payment → statement → portal. Commit.
