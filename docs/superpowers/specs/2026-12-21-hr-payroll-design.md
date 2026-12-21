# HR and Payroll — design

Owner request (2026-12-21): add HR and payroll management per company. A client property company asked for it and wants to run **all** its payroll in TenMS (office staff, caretakers, guards, cleaners). Staff are paid today by M-Pesa, cash and bank, and the company files PAYE, NSSF, SHIF and Housing Levy returns and issues P9s.

## Intent
Let a company keep its employee records, work out each month's pay with correct Kenyan statutory deductions, hand out payslips, get the lists it needs to pay people and file returns, track leave, and recover loans and advances, all inside TenMS, separated per company like the rest of the app.

## Goals
- Employee register with employment records (job, grade on the company's salary scale, disability exemption, statutory numbers, how paid).
- Monthly payroll: gross → NSSF, SHIF, Housing Levy, PAYE → other deductions (loans, advances, unpaid leave) → net. Review, adjust, approve, lock.
- Payslips: preview, PDF, email, and mass printing for staff without a login.
- Payment lists by method (M-Pesa bulk list, bank transfer list, cash list); staff mark people paid.
- Statutory return files (KRA PAYE, NSSF, SHIF, Housing Levy) and year-end P9s.
- Leave types, balances, requests and approval; unpaid leave reduces pay.
- Loans (instalments until cleared) and salary advances (recovered in the next payroll).
- Employee login: own payslips, P9s, leave balance and requests.

## Non-goals (for now)
- TenMS moving money (no M-Pesa B2C, no bank API). Owner ruling: work out pay and give lists.
- Contracts/document store, attendance, disciplinary records, recruitment, performance.
- HR sold as a separate product to non-property companies.
- Automatic filing on KRA/NSSF/SHA portals (we produce files; the company uploads them).

## Anti-goals
- Wrong tax. A payroll that is quietly off by a shilling is worse than none. Every calculation must be reproducible and tested against worked examples.
- Rates in code. Rates change by law (NSSF phase 4 in Feb 2026; PAYE threshold proposals pending). Changing a rate must never need a release.
- Old payroll changing. An approved payroll, its payslips and the P9 built from it never change when rates or employee details change later.
- Salary data leaking to staff who should not see it.

## Constraints (from the existing app)
- Stack and patterns as in `2026-12-04-tenms-design.md`: FastAPI + SQLAlchemy + Alembic (next migration 0027), Postgres with `company_id` + RLS on every company table (company policy + RESTRICTIVE staff-only policy, like `move_out_charges`), integer IDs, `Numeric(12,2)` money, reportlab PDFs, every PDF opens in a preview modal first, `confirmAction` before every write, audit log on every change, email via the encrypted outbox, background work in `app/jobs` hourly runner, table downloads on DataTables, compact numbered tables (see owner UI preferences).
- Permissions live in `backend/app/auth/permissions.py`; admins always hold all.
- Portal access today is `Membership.role == 'tenant'` + `get_tenant_context`; the employee portal follows the same pattern with a new membership role.

## Approaches (owner picked A, 2026-12-21)
- **A. Built into TenMS as an HR & Payroll section (chosen).** Shared DB, RLS, roles, PDFs, outbox. Statutory rates in one platform-wide, dated table maintained by the platform owner. Trade-off: we own tax correctness.
- B. Integrate an external Kenyan payroll API. Rejected: second vendor cost per client, split experience, against "manage all payroll using the system".
- C. Separate HR app sharing the login. Rejected: doubles deployment; no plan to sell HR alone.

## Delivery: four stages (owner ruling), each usable alone
1. Employees, salary scale, payroll run with statutory deductions, loans & advances, payslips (PDF, email, mass print), payment lists, mark paid.
2. Statutory return files and P9.
3. Leave.
4. Employee portal (login, payslips, P9, leave requests).

---

## Switching it on
- `companies.hr_enabled` (default false). Platform admin switches it on per company (platform company page). When off, the HR nav, routes and API return 404/hidden. Could later be priced as an add-on in platform billing (not in scope).

## Permissions (new catalogue group "HR & Payroll")
- `hr.view` — see employees and employment records (salary hidden unless `payroll.view`).
- `hr.manage` — add/edit employees, grades, loans, advances.
- `payroll.view` — see salaries, payroll runs, payslips, payment lists, returns.
- `payroll.run` — create/refresh payroll runs, edit lines.
- `payroll.approve` — approve (lock) and reopen a payroll, mark paid.
- `leave.manage` (stage 3) — record and approve leave for anyone.
None are in `DEFAULT_STAFF_PERMISSIONS`.

## Platform-wide statutory rules (stage 1)
Table `statutory_rates` (not company-scoped; platform admin edits at /platform/statutory; readable by all signed-in back-office users):
- `effective_from` date (rule for a payroll month = latest row with `effective_from <= first day of month`), `notes`, `created_by`.
- PAYE bands (JSON list of `{upto, rate}`, last band open), personal relief (monthly), disability exemption threshold (monthly).
- NSSF: rate (employee and employer each), lower earnings limit, upper earnings limit (Tier I up to LEL, Tier II LEL→UEL).
- SHIF: rate, minimum, cap (nullable).
- Housing Levy: employee rate, employer rate.
- Flags: which deductions reduce taxable pay (NSSF, SHIF, Housing Levy).
- A row cannot be edited once any approved payroll used it; correct by adding a newer row.

Seed row, **to be verified against KRA/NSSF/SHA before go-live** (secondary sources, Dec 2026): effective 2026-02-01; PAYE 0–24,000 10%, 24,000–32,333 25%, 32,333–500,000 30%, 500,000–800,000 32.5%, above 35%; personal relief 2,400; disability exemption 150,000; NSSF 6%/6%, LEL 9,000, UEL 108,000 (max 6,480 each side); SHIF 2.75%, min 300, no cap; Housing Levy 1.5% + 1.5%; NSSF, SHIF and Housing Levy all deductible before PAYE (since 27 Dec 2024). Check: KSh 30,000 basic, no other items → NSSF 1,800, SHIF 825, Levy 450, taxable 26,925, PAYE 731.25, net 26,193.75 (assumes LEL-tier split totals 6% of 30,000).

## Stage 1 — data
All company-scoped with RLS (staff-only restrictive policy; stage 4 adds an employee-self policy where noted).

- `pay_grades`: name, code, min_basic, max_basic, `steps` (nullable JSON list of fixed amounts), sort order. Unique (company_id, code).
- `employees`: auto number per company (`EMP{n}`, format and counter on `companies` like account numbers), full name, ID/passport number, KRA PIN, NSSF number, SHA number, phone, email, date of birth (optional), gender (optional), job title, department (free text), `property_id` (nullable — where they work), employment type (`permanent` | `contract` | `casual`), start date, end date + exit reason (nullable), status (`active` | `exited`), `disability_exempt` bool + certificate number + expiry (nullable), pay method (`mpesa` | `bank` | `cash`), M-Pesa number, bank name, branch, account number, account name, `user_id` (nullable, stage 4). Unique (company_id, KRA PIN) and (company_id, ID number) where not null.
- `employee_pay_history`: employee, effective_from, grade_id (nullable), step (nullable), basic salary, reason, created_by. Current basic = latest row ≤ payroll month. Raises add rows; never edit applied rows.
- `employee_recurring_items`: employee, kind (`earning` | `deduction`), name (e.g. House allowance, Transport, Union dues, Welfare), amount, taxable bool (earnings), from month, to month (nullable). Applied every payroll in range.
- `employee_loans`: employee, kind (`loan` | `advance`), principal, monthly instalment (advance: = principal), start month, status (`active` | `cleared` | `written_off`), notes. Balance = principal − sum of recoveries on approved payrolls. No interest in stage 1 (builder note: confirm with owner if needed later).
- `payroll_runs`: company, period (year, month), status (`draft` | `approved` | `paid`), `statutory_rate_id` used, totals snapshot, approved_by/at, created_by. Unique (company_id, year, month).
- `payroll_lines`: run, employee, snapshot of employee details used (name, PIN, NSSF/SHA numbers, pay method + destination, grade, disability flag), basic, then itemised `payroll_line_items` (kind `earning` | `deduction` | `statutory` | `employer`, code, name, amount, taxable flag, source: `recurring` | `loan` | `advance` | `unpaid_leave` | `manual` | `statutory`), gross, taxable pay, PAYE, net, `paid_at`, `paid_by`, `payment_ref`.

## Stage 1 — behaviour
- **Create payroll for a month** (`payroll.run`): one line per employee active at any point in the month; pro-rated basic for joiners/leavers by calendar days (builder: same pro-rating helper style as move-in). Items built from recurring items, active loans/advances due, manual items. Calculation is a pure function `compute_payslip(inputs, rules) -> result` with no DB access, unit-tested against worked examples including the 30,000 example, the NSSF cap, SHIF minimum, disability exemption, net-negative guard.
- **Draft editing**: add/remove manual earnings/deductions per line, skip an employee this month, override a loan instalment for this month, "Refresh" recomputes from current data. Net pay may not go below zero (409 `net_negative`); the builder may also warn under one-third of gross (Employment Act s.19 rule of thumb) — warning only.
- **Approve** (`payroll.approve`): locks run and lines, records loan/advance recoveries (loans clear when balance hits 0), keeps the statutory rate id. **Reopen** allowed only while nothing is marked paid; audited.
- **Payslips**: one PDF per employee (company logo + details, period, earnings, deductions, statutory, employer contributions shown separately, loan balances remaining, net, pay method). Preview modal → download. **Email payslips** queues outbox emails with the PDF attached to employees with an email. **Print all** returns one PDF of all payslips in the run (option: 1 or 2 per A4 page), filterable by pay method or property so guards' slips can be printed together.
- **Payment lists**: per run, per method — M-Pesa list (name, phone 2547XXXXXXXX, amount) as CSV/Excel matching the Safaricom bulk-payment upload columns (builder: confirm the exact template with the client's M-Pesa portal; keep the column mapping in one place), bank list (name, bank, branch, account, amount), cash list (name, amount, signature column) as PDF for signing. **Mark paid**: whole method list or single lines, optional reference; run becomes `paid` when all lines are paid.
- **Reports** (in Reports, needs `payroll.view`): payroll summary per month, payroll by property, loan balances.
- Screens: nav group "HR & Payroll" → Employees (list + detail with tabs: Details, Pay, Loans, later Leave), Payroll (months list, run detail with lines table and tabs Lines / Payslips / Payments), Settings tab for Salary scale (grades). Tabs, not new pages (owner preference).

## Stage 2 — statutory returns and P9
- Before building: get the official current templates (KRA Simplified PAYE Return Sheet B CSV and disabled-employee sheet; NSSF and SHA employer schedules; Housing Levy). Owner/client to supply or download; columns mapped in one module per return with a test fixture per template.
- Per approved run: KRA PAYE CSV (non-disabled and disabled employees split), NSSF schedule, SHIF schedule, Housing Levy schedule, each downloadable plus a PDF summary of totals due and the due date (9th of next month).
- P9: per employee per calendar year, built only from approved payroll lines; PDF per employee + print all + email; available to the employee in stage 4.

## Stage 3 — leave
- `leave_types` per company: name, paid bool, annual entitlement days (nullable), accrues monthly bool, carry-forward max days, requires document bool. Seeded: Annual 21 (accrues 1.75/month), Sick, Maternity 90, Paternity 14, Compassionate, Unpaid. Company can edit.
- `leave_requests`: employee, type, start, end, days (working days Mon–Sat by default — builder: confirm 5 or 6-day week per company setting), reason, status (`pending` | `approved` | `rejected` | `cancelled`), decided_by/at.
- Balances: entitlement accrued to date + carry-forward − approved days; shown on employee detail and (stage 4) portal.
- Approved unpaid leave in a month becomes an `unpaid_leave` deduction in that month's draft payroll: basic ÷ working days in month × days.
- Approvers: anyone with `leave.manage`. Requests from HR on behalf of an employee are allowed.

## Stage 4 — employee portal
- New membership role `employee`; `employees.user_id` links a user. "Invite to portal" on employee detail (email invitation, or starting password like Settings > Users) — mirrors tenant invites.
- Same login screen; a user who is both tenant and employee sees both areas (switcher in the portal shell).
- Portal pages: Payslips (approved runs only, preview + download), P9s, Leave (balance, request, cancel pending), My details (read-only; ask HR to change).
- RLS: employee context narrows to own `employees`, `payroll_lines` of approved runs, `leave_requests`.
- Email notifications: payslip available, leave decided.

## Calls made after the builder check (mine, not owner rulings)
- **Other tax reliefs.** Recurring and manual deduction items get a `reduces_taxable` flag (e.g. a registered pension/provident contribution, capped at the monthly limit stored on `statutory_rates`) and a `relief` kind that comes off PAYE (e.g. insurance relief at the rate and cap stored on `statutory_rates`). Employees get `secondary_employment` (no personal relief, PAYE at the top band rate). All appear on the payslip and P9 columns. Mortgage interest etc. handled the same way through those two kinds.
- **Going live mid-year.** Stage 1 includes a spreadsheet import of employees (like the tenant import) with opening year-to-date figures per employee (gross, taxable pay, PAYE, NSSF, SHIF, Levy, reliefs) and opening loan/advance balances. P9s add the opening figures. Stage 3 adds opening leave balances to the same import.

## Owner rulings after the builder check (2026-12-21)
- **Everyone is paid monthly.** No day-rate or weekly pay; `casual` is only an employment type label. Attendance stays out of scope.
- **Supplementary payrolls.** `payroll_runs` gets `kind` (`regular` | `supplementary`) and `sequence`; unique (company_id, year, month) applies to `regular` only, any number of supplementary runs per month (bonuses, leaver's final dues, corrections after payment). A supplementary run contains only the employees and items added to it. PAYE, NSSF, SHIF and Levy on a supplementary run are computed on the month's combined pay (all approved runs of that month + this one) minus what earlier runs of the month already deducted, so totals equal a single combined run. Returns and P9 sum all approved runs per month. A supplementary run can only be created once the month's regular run is approved.
- **Phone login for employees (stage 4).** Employees without email sign in with phone number + password that HR sets and hands over on paper (shown once, printable). Auth change: `users.email` becomes nullable, new unique normalised `users.login_phone`; login accepts email or phone; password reset by email only, otherwise HR resets it. No SMS codes now. Printed payslips remain available as agreed.
- **Agreed take-home pay.** `employee_pay_history.pay_basis` (`gross` | `net`). For `net`, `compute_payslip` solves for the basic that yields the agreed net given that month's other items and rules (monotonic search to the cent), and the payslip shows the resulting gross normally.

## Builder's calls
Copy, layout, exact error codes beyond those named, file names, rounding (round each statutory amount to 2 dp, PAYE to 2 dp; never round intermediate taxable pay), table columns, how the platform statutory screen looks.

## Open items needing the owner/client
- Official return templates (stage 2) and the client's M-Pesa bulk-payment template.
- Verify the seed statutory rates against official sources before the client's first live payroll.
