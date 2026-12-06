# Late rent penalty — design

Date: 2026-12-06. Status: approved by owner 2026-12-06.

## Intent

When a tenant has not paid a month's rent by the company's rent due day, TenMS automatically
charges a late penalty: a company-set percentage (e.g. 5% or 10%) of that month's **unpaid rent**.
It encourages on-time payment without staff having to remember to charge it.

## Decisions (owner)

1. Penalty base = **this month's unpaid rent** (never more than the month's rent; not water or
   other charges). Payments **clear the oldest debt first** (owner's choice, stricter): a tenant who
   pays this month's rent on time but still owes older money is penalised on the part of this
   month's rent their payments did not reach. Because an unpaid penalty is also an older debt, it
   can make the next month's rent count as unpaid — accepted by the owner.
2. **One rule per company**: one on/off switch and one rate. No tiers.
3. Deadline = the company's existing **rent due day** (`companies.due_day`), via each invoice's
   `due_on` (so the existing 7-day issue grace still protects late-issued invoices).
4. Applied **automatically**; staff can waive (reverse) a penalty.
5. Trigger = a **timer inside the backend** (approach A below).

## Goals / non-goals / anti-goals

- Goals: correct, once-only penalty per late monthly invoice; visible on the tenant's statement,
  next invoice (as balance b/f) and portal; waivable with a reason; audited.
- Non-goals: tiered/stepped penalties; per-property or per-tenancy rates; penalties on move-in or
  final invoices; SMS/email notice of the penalty; a penalty charged on a penalty directly
  (the base is always capped at the month's rent).
- Anti-goals (failure even if it "works"): charging twice for one invoice; penalising history from
  before the company switched penalties on; penalising a tenant whose balance at the deadline was
  zero or in credit; one company's job touching another company's data.

## Approaches (trigger)

| | Approach | Trade-off |
|---|---|---|
| **A (chosen)** | In-process timer in the FastAPI app (started in `lifespan`) | No deploy setup; catches up after downtime; also hosts the email-retry follow-up. Must be safe with several workers. |
| B | Separate CLI run by cron / Task Scheduler | Clean, but each deployment must remember to schedule it — silent failure if not. |
| C | Run lazily when staff use the app | No timer, but late or missed when nobody logs in. |

Owner picked A.

## Design

### Settings (companies table, migration 0015)
- `late_penalty_rate numeric(5,2) null` — percent, `0 < rate <= 50`; null = off.
- `late_penalty_since date null` — set to today when penalties are switched on (or the rate goes
  from null to a value); cleared when switched off. Only invoices with `due_on >= late_penalty_since`
  are eligible, so switching on never penalises past months.
- Company settings API/UI: a "Late payment penalty" section — switch + rate (%), with helper text
  "Charged automatically the day after the rent due day (the Nth) on rent still unpaid."

### What counts as late, and how much
For each eligible invoice (kind `monthly`, status `open` or `closed`, not `void`, issued,
`due_on < today`, `due_on >= late_penalty_since`, no existing penalty; and — our call — the
tenancy has no issued final invoice and did not end on or before `due_on`, and the company is
active, not suspended or pending):
- `balance_at_deadline` = sum of the tenancy's ledger entries with `entry_date <= due_on`.
- `rent` = sum of the invoice's `rent` lines.
- `other` = sum of the invoice's non-rent lines; `unpaid_rent = min(rent, max(0, balance_at_deadline - other))`. Payments settle the oldest debts first
  (owner's decision; same rule as arrears aging), so this month's charges are the last to be
  covered; within the month, rent is treated as paid before water/other charges — our call
  (tenant-favourable).
- `penalty = money(unpaid_rent × rate / 100)`; skip if 0.

### Recording
- New table `late_penalties` (company-scoped, RLS like other tenant data):
  `id, company_id, tenancy_id, invoice_id (UNIQUE), rate, base_amount, amount, ledger_entry_id,
  waived_at, waived_by, waive_reason, created_at`. The UNIQUE on `invoice_id` is the
  once-only guarantee.
- Ledger: one `charge` entry, category `late_penalty`, `entry_date` = `due_on + 1 day`,
  description "Late payment penalty — {invoice number} ({rate}% of KES {base})",
  `invoice_id` = the late invoice (so it appears against that invoice).
- Audit `late_penalty.charged`.
- The charge is not added as an invoice line (issued invoices are immutable); it flows into the
  next invoice's balance b/f and the statement.
- Reports (our call): today "billed" figures come from invoice lines only, so penalties would be
  collected but never billed (collection rate > 100%). Unwaived penalties are added to
  billed totals in the month of the penalty charge's `entry_date` (a waiver, or the void of
  the invoice, removes it from that month rather than posting a negative later; no report breaks billed down by
  category today, so no new column); arrears aging and statements
  pick them up from the ledger already. Rent roll is unchanged.

### Waiving
- `POST /api/penalties/{id}/waive {reason}` (**company admins only** — owner's decision; staff get 403): posts an `adjustment`
  entry, category `late_penalty`, amount = −penalty, sets `waived_*`, audits
  `late_penalty.waived`. Idempotent (409 `penalty_already_waived`).
- Tenant detail page: penalties show in the ledger/statement with a "Waive" action, shown to
  admins only.
- Voiding the late invoice also waives its penalty (reason "Invoice voided") — our call.

### The timer
- `app/jobs/` with a small runner started in `lifespan`: every hour, run each registered job.
  First job: `apply_late_penalties(today)`. Email retry is a later job on the same runner — not
  built here.
- Multi-worker safety: each run takes a Postgres advisory lock (`pg_try_advisory_lock`) and skips
  if held; the UNIQUE index is the backstop.
- Companies with penalties on are listed with the platform (BYPASSRLS) session; the work for each
  company runs in an app session with `set_context(company_id=...)` and its own transaction, so
  one company's failure doesn't block the others and RLS still applies. Errors are logged.
- Uses `clock.today()` (Africa/Nairobi) so tests can freeze time.
- Disabled when `ENV=test` (tests call the job function directly); setting `JOBS_ENABLED`.

### Tests (pytest)
- No penalty when balance at deadline ≤ 0; full and partial unpaid rent; water arrears don't
  raise the base; rate rounding; once-only on re-run; catch-up after downtime; skips invoices due
  before `late_penalty_since`; skips void, move-in, final; late-issued invoice uses its later
  `due_on`; waive posts the reversal and is idempotent; void waives; company isolation;
  settings validation. Frontend: settings section and waive action.

## Known risk (accepted)
A payment recorded late by staff but dated on/before the due date does not undo a penalty that
was already charged — staff waive it. M-Pesa payments arrive in real time, so this is limited to
manual entries.

## Left to the builder
Exact UI copy and placement; hourly vs. other interval; report column labels.
