# TenMS — Design (Release 1)

Date: 2026-12-04
Status: Draft for approval

## 1. Intent

TenMS is a multi-company property management platform (software-as-a-service) for
Kenyan property managers. Each management company signs up, enrols its tenants into
units, bills them monthly (rent, water, internet, service charge, etc.) and tracks every
shilling paid — by M-Pesa, bank or cash. Tenants get a self-service portal showing what
they owe, what they've paid and their water usage.

It is modelled on an existing product ("Onias", by Palasy Ltd — screenshots and a sample
invoice are in `Property manager - Onias.docx` and `invoice Steve.pdf` in the project
root). TenMS is our own system: same problem, similar tenant experience, but with a
manager back office (not shown in the reference), multi-company support, and fixes to
weaknesses noticed in the reference (see §9).

**Why:** the owner wants their own product to offer to property management companies.

## 2. Goals, non-goals, anti-goals

### Goals (Release 1)
- Companies can sign up and, once approved by the platform owner, run their whole
  monthly billing cycle in TenMS.
- Staff can set up properties and units, enrol tenants, record meter readings, generate
  and issue monthly invoices, and record payments.
- Payments arrive three ways: manual entry, M-Pesa statement upload, and automatic
  M-Pesa (Daraja C2B) for companies that connect their PayBill.
- Every tenant's balance is always correct and explainable line by line.
- Tenants can log in and see overview, invoices (with PDF), payments and water usage.

### Non-goals (Release 1 — planned for later)
- Maintenance requests, vehicles, tenant documents & verification, chat.
- Charging companies a subscription for using TenMS.
- Landlord/owner payouts and owner statements (managing on behalf of third-party
  landlords), full double-entry accounting, tax.
- Native mobile apps (the web app must work well on phones).
- Prepaid electricity token sales (only display the company's token PayBill on invoices).
- Bank PayBill collections (e.g. Equity, KCB) and bank-statement parsing — owner's
  decision: later. Such payments are entered manually in R1.

### Anti-goals (failure even if it "works")
- **Any company seeing another company's data.** Isolation is non-negotiable.
- A payment lost, counted twice, or applied to the wrong tenant without a trail.
- A tenant seeing a balance that staff can't explain from the ledger.
- Totals that double-count carried-forward balances (the reference's "Total invoiced"
  appears to do this).

## 3. Constraints
- Stack (owner's decision): **React + Mantine** frontend, **FastAPI** (Python) backend,
  **PostgreSQL** database.
- Currency KES; amounts stored exactly (`numeric(12,2)`), never floats.
- Timezone Africa/Nairobi for all business dates (billing day, due day).
- M-Pesa Daraja requires each company to obtain its own credentials from Safaricom; the
  system must be fully usable without them.

## 4. Approaches considered

### 4.1 Product shape
| Option | Summary | Verdict |
|---|---|---|
| A. Single company | One company's own portfolio | Rejected — owner intends to sell it |
| **B. Multi-company SaaS** | Many companies, each isolated, own branding/PayBill/settings | **Chosen by owner** |
| C. Single now, company-tagged | Cheap path to B later | Rejected in favour of B outright |

### 4.2 How payments enter the system
| Option | Summary | Verdict |
|---|---|---|
| A. Automatic only (Daraja) | Instant, but blocks companies until Safaricom approves | Rejected alone |
| B. Staff-recorded only | Manual entry + statement upload | Rejected alone — lags reality |
| **C. Both** | B as the base for everyone; A as an add-on per company | **Chosen by owner** |

### 4.3 Keeping companies' data apart (PostgreSQL)
| Option | Summary | Verdict |
|---|---|---|
| **A. Shared tables + `company_id` + Row-Level Security** | One schema; Postgres enforces isolation | **Chosen by owner** |
| B. Schema per company | Strong but migrations ×N, hard cross-company reporting | Rejected |
| C. Database per company | Strongest, most expensive to operate | Rejected (possible later for a single large client) |

## 5. Users and roles

| Role | Scope | Can |
|---|---|---|
| Platform owner (`platform_admin`) | All companies | Approve/suspend companies, view platform stats, impersonate-read for support (audited) |
| Company admin (`company_admin`) | One company | Everything in the company incl. settings, staff, M-Pesa integration |
| Company staff (`company_staff`) | One company | Properties, tenants, readings, invoices, payments; not settings/staff/integration |
| Tenant (`tenant`) | Own tenancies | Read own profile, tenancies, invoices, payments, water; download invoice PDFs |

A user account (email, password) is global; a person may hold roles in more than one
company (e.g. a tenant renting from two companies). If so, the UI shows a company switcher.
*(Builder's call made by designer: global user + per-company memberships.)*

## 6. Domain model (Release 1)

Every table below except `users` and `companies` carries `company_id` and is protected by
RLS (§7).

- **Company** — name, logo, contact details (email, P.O. Box, address — shown on
  invoices), status (`pending`, `active`, `suspended`), settings:
  - default water rate (KSh/m³), billing day (default 27), due day (default 6),
  - invoice number format, account-number format,
  - M-Pesa PayBill number, electricity token PayBill (display only),
  - optional Daraja integration (§8.3).
- **Membership** — user ↔ company ↔ role.
- **Property** — name, address/location; optional water-rate override.
- **Unit** — property, unit number/label, type (e.g. bedsitter, one_bedroom,
  two_bedroom), default rent, water meter number, status (vacant/occupied, derived).
- **Tenant (profile)** — per company: title, full name, email, phone, ID/passport number,
  emergency contact name & phone; linked to a user once they accept the invitation.
- **Tenancy** — tenant ↔ unit, start date, end date (null while active), monthly rent,
  deposit amount, recurring charges (internet, service charge, power, other named
  amounts), **account number** (unique within company; this is what tenants type as the
  M-Pesa "Account No."), status (`active`, `ended`).
- **Meter reading** — unit/meter, reading date, reading value, entered by. Consumption =
  this reading − previous reading. A unit's opening reading is captured at move-in.
- **Ledger entry** — the source of truth for money. Per tenancy: date, type
  (`charge` or `payment` or `adjustment`), category (rent, water, power, internet,
  service_charge, deposit, damages, other, payment, credit_note), amount (signed),
  reference to the invoice or payment that created it.
- **Invoice** — per tenancy per month: number (company format, e.g. `INV84004KE`), month
  billed, date billed, due date, status (`draft`, `open`, `closed`, `void`),
  balance brought forward (snapshot), lines (new charges), total, amount paid,
  balance due.
- **Payment** — tenancy (nullable while unmatched), amount, paid-at, method (`mpesa`,
  `bank`, `cash`, `other`), external reference (M-Pesa receipt no., e.g.
  `UKHFS2WS1T`), payer phone/name, source (`manual`, `statement`, `daraja`), status
  (`matched`, `unmatched`, `reversed`), entered by.
- **Statement import** — uploaded file, rows with parse result and match status.
- **Audit log** — who did what to which record, when (all money-affecting actions and
  all platform-admin access to company data).

## 7. Multi-company isolation (Row-Level Security)

- **Primary keys are auto-numbered** (`bigint GENERATED ALWAYS AS IDENTITY`) — owner's
  decision.
- Every company-scoped table has `company_id bigint NOT NULL` and an RLS policy
  `company_id = current_setting('app.company_id')::bigint`.
- The API connects as a database role that **does not own the tables and lacks
  BYPASSRLS**. Each request runs in a transaction that first runs
  `SET LOCAL app.company_id = '<id from the authenticated session>'`.
- Tenant users get an additional restriction to their own tenant profile
  (`app.tenant_id`), enforced in RLS as well, not just in API code.
- Platform-owner cross-company views use a separate, narrowly-scoped DB role and
  endpoints, and every access is audited.
- Required automated tests: for every company-scoped table and every list/detail
  endpoint, a user of company X gets nothing from company Y — including by guessing IDs.
- IDs in URLs are the auto-numbered keys. Guessing another company's ID returns
  "not found" because RLS hides the row; the isolation tests above must cover this.
  Public-facing references (invoice numbers, account numbers) use the company's own
  formats, never raw IDs.

## 8. Money flow

### 8.1 Billing cycle
1. **Meter readings** — before billing day, staff enter readings for each metered unit
   (bulk-entry grid per property, showing previous reading and flagging unusual jumps,
   e.g. more than 3× the unit's average or a reading lower than the previous one).
2. **Generate** — on the billing day (scheduled job, Africa/Nairobi) or on demand, TenMS
   creates **draft** invoices for next month for every active tenancy. Water uses the
   latest reading period × rate (property override → company default). Units without a
   new reading are flagged and billed 0 water unless staff enter one.
3. **Review & issue** — staff review the draft run (totals per property, flags), edit or
   add one-off lines (deposit, damages, other), then **issue**. Issuing posts the charges
   to the ledger, assigns invoice numbers, sets status `open`, and notifies tenants
   (email; SMS if configured).
4. The previous month's invoice for that tenancy is marked `closed` — its unpaid amount
   now appears as **Balance B/F** on the new one.

Worked example from the reference (unit 508): November invoice = B/F 0 + rent 19,000 +
water 1,800 (10 m³ × 180) + internet 2,000 + service 800 = 23,600; paid 20,300 → 3,300
carried to December. December = B/F 3,300 + 19,000 + 360 + 2,000 + 800 = 25,460.

**Balance B/F is informational on the invoice; it is not a new charge.** Reports of
"total invoiced" sum only new charges, so carried balances are never double-counted.

### 8.2 Payments and allocation
- A tenancy's balance = sum of its ledger entries. That is the only definition.
- **What an invoice shows (designer's call, matches the reference):** an invoice is a
  monthly statement. Total = Balance B/F + new charges. "Amount paid" = payments received
  for that tenancy from the invoice's issue until the next invoice is issued; "Balance
  due" = Total − Amount paid, and becomes the next invoice's B/F. Once closed, an
  invoice's figures never change. Each payment belongs to exactly one invoice — the one
  current when it was received — which is what the portal's "for month / invoice"
  column shows.
- Separately, for **arrears aging reports only**, payments are notionally applied to the
  oldest unpaid charges first (computed, not shown on invoices).
- Overpayment leaves a credit that appears as a negative B/F on the next invoice.
- An invoice can be voided only while no payment has been received against it.
- Partial payments are normal (the reference tenant routinely pays in 2 instalments).
- **Duplicate guard:** external reference is unique per company across all sources. The
  same M-Pesa receipt arriving via Daraja and then via statement upload is recognised and
  not counted twice.
- Payments are never deleted. Mistakes are fixed by **reversing** (with a reason) and,
  if needed, re-entering — both audited.
- **Unmatched payments** (account number doesn't match any tenancy) land in a
  "Suspense" queue where staff assign them to a tenancy.

### 8.3 How payments arrive
1. **Manual entry** — staff pick tenancy, amount, date, method, reference.
2. **Statement upload** — staff upload the M-Pesa PayBill statement export (bank
   statements are out of scope for R1). TenMS parses rows, matches by account number, skips duplicates by
   receipt number, and shows a preview (matched / unmatched / duplicate) before
   committing.
3. **Daraja C2B (optional per company)** — company admin enters shortcode, consumer key,
   consumer secret (stored encrypted). TenMS registers confirmation/validation URLs for
   that shortcode. Each confirmation callback (TransID, amount, BillRefNumber = account
   number, MSISDN, time) becomes a payment, matched by account number, deduplicated by
   TransID. Callback URLs include an unguessable per-company token; callbacks are logged
   raw before processing so nothing is lost if processing fails.

### 8.4 Move-out
Staff end a tenancy with a move-out date and final meter reading. TenMS produces a final
invoice (pro-rating not required in R1 — staff can adjust lines). The deposit can be
applied against the balance (ledger credit) and/or refunded (ledger type `refund`).
The unit becomes vacant.

### 8.5 Move-in (owner's decision)
Enrolling a tenant immediately issues a **move-in invoice**: deposit + rent and recurring
charges for the rest of the move-in month, **pro-rated by days** (days remaining
including move-in day ÷ days in month). A company setting can switch this to charge the
**full first month** instead. If move-in falls after that month's billing run has
already been issued, the move-in invoice also includes the next month's charges so the
tenant joins the normal cycle. Move-in invoices use the normal numbering and become the
B/F source for the next monthly invoice.

### 8.6 Onboarding existing tenants (owner's decision: in Release 1)
Companies can import their current portfolio from spreadsheets (CSV/Excel templates
provided by TenMS): properties, units, tenants, tenancies, and per tenancy an **opening
balance** (arrears positive, credit negative), **deposit already held**, **last meter
reading** with date, and an **existing account number** (kept as-is if unique in the
company; otherwise rejected). Import is preview-then-commit: every row validated, errors
shown per row, nothing written until the whole file is valid; a committed import can be
rolled back until any invoice or payment has touched its tenancies. Opening balances post
as ledger type `opening_balance`; deposits held post as `deposit_held` (no charge, no
payment) so reports and deposit-held figures are correct from day one. The first monthly
invoice shows the opening balance as B/F.

### 8.7 Deposits (designer's call)
The deposit is billed as a `deposit` line (as in the reference) and counts toward the
balance until paid. Reports always show deposits separately from rent and utilities:
"collected vs billed" and arrears exclude the deposit category unless asked for, and each
tenancy shows "deposit held" (deposit charged and covered by payments, minus amounts
applied or refunded). Ledger types are `charge`, `payment`, `adjustment`, `refund`,
`opening_balance`, `deposit_held`.

## 9. Deliberate differences from the reference
- **Tenant login uses their own password**, set via an emailed/SMS'd invitation link —
  not the ID/passport number, which is not secret.
- "Total invoiced" never includes carried-forward balances (see §8.1).
- Staff review a draft before invoices go to tenants.

## 10. Screens (Release 1)

### Public
- Sign-in (email + password, forgot password), accept-invitation / set-password,
  company sign-up (→ pending approval).

### Company back office (admin & staff)
- **Dashboard** — collected this month vs billed, arrears total, occupancy, unmatched
  payments count, next billing date.
- **Properties & units** — list, create/edit, unit list with occupancy and current tenant.
- **Import** — download templates, upload, preview with per-row errors, commit, roll back.
- **Tenants** — list/search; enrol (create tenant profile + tenancy + opening reading +
  send invite); tenant detail page with tabs: details, tenancy, ledger/statement,
  invoices, payments, water.
- **Meter readings** — per-property bulk entry grid.
- **Billing runs** — generate, review draft, issue; history of runs.
- **Invoices** — list/search/filter by status/month/property; detail; PDF; void (with
  reason, only before any payment is applied).
- **Payments** — list/search; record payment; upload statement; Suspense queue; reverse.
- **Reports** — arrears by tenant, collections by month/property, occupancy. CSV export.
- **Settings** (admin only) — company profile & logo, billing settings, rates, invoice
  and account-number formats, staff users, M-Pesa/Daraja integration, notification
  settings.

### Tenant portal (mirrors the reference)
- **Overview** — welcome banner; cards: tenancies, balance, open invoices; "your details";
  tenancy card (property, unit, rent, since, PayBill, account number); open invoices;
  recent payments.
- **Invoices** — summary cards (total invoiced, total paid, outstanding), searchable table
  (rent, water, internet, service, total, paid), detail modal, Download PDF.
- **Payments** — total paid & count, searchable table (date, property, for month, amount,
  reference, invoice).
- **Water** — total consumption, consumption trend chart, readings table.
- Light/dark mode. Mobile-friendly.

### Platform owner
- Companies list (pending/active/suspended), approve/suspend, basic usage stats.

### Invoice PDF
Layout modelled on `invoice Steve.pdf`: company header & contact, invoice number and
status badge, Billed To (name, property & unit, email, phone), Invoice Details
(number, account no, month billed, due date, status), Charges table (Balance B/F, rent,
water with prev/curr reading, units and rate, power, internet, service charge, deposit,
damages), payment details (PayBill + account no, electricity token PayBill), totals
(total, paid, balance due), barcode of the invoice number, printed timestamp. Branded
per company.

## 11. Notifications (Release 1)
- Email: invitation, password reset, invoice issued (with PDF link), payment received.
- SMS (optional, company-configured provider credentials, e.g. Africa's Talking): invite,
  invoice issued, payment received.

## 12. Security
- Passwords hashed with Argon2; login rate-limited; password reset via expiring token.
- Session: short-lived access token + refresh token in httpOnly, Secure cookies; CSRF
  protection for cookie-authenticated writes.
- Daraja and SMS credentials encrypted at rest with a key held outside the database.
- File uploads (statements, logos) size/type-checked and stored outside the web root.
- All money-affecting actions audited.

## 13. Left to the builder
- Project layout, ORM/migration tooling (e.g. SQLAlchemy 2 + Alembic), task scheduler
  for billing-day jobs, PDF engine, charting library (Mantine Charts suggested),
  email/SMS provider adapters, hosting and deployment.
- Exact statement-file parser (must be built against a real M-Pesa statement export —
  obtain a sample).
- Invoice-number and account-number generation details, within company-configurable
  formats and per-company uniqueness.
- Visual design details beyond the reference screenshots.
