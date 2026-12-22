# Expenses, Profit & Loss and Cashflow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let a company record what it spends and see a profit and loss report and a cashflow statement built from those expenses plus the billing, payment and payroll data TenMS already holds.

**Architecture:** One new company-scoped table `expenses` with its own module `app/expenses` (schemas, service, router). Both reports are pure read queries in a new `app/reports/finance.py`, exposed from the existing reports router; nothing is posted to a ledger. Frontend adds an Expenses tab to the Maintenance page and two tabs to Reports.

**Tech Stack:** FastAPI, SQLAlchemy 2, Alembic (raw SQL), PostgreSQL RLS, reportlab via `app/reports/pdf.py`; React, Mantine, TanStack Query, Vitest.

**Spec:** `docs/superpowers/specs/2026-12-22-expenses-and-financial-reports-design.md` — read it first; it is the authority wherever this plan is silent.

## Global Constraints

- Branch `feat/expenses-reports`. Commit after every task. Never push, merge or deploy.
- Migration is `backend/alembic/versions/0031_expenses.py`, `down_revision = "0030"`, raw SQL, reversible. Company table pattern copied from `0027_hr_payroll.py` `_company_policies()`: `company_id`, RLS policy `<t>_all` on `company_id = app_company_id()`, RESTRICTIVE `<t>_staff_only` on `app_tenant_id() IS NULL`, `GRANT SELECT, INSERT, UPDATE, DELETE ... TO tenms_app`, `GRANT SELECT ... TO tenms_platform`, composite FKs `(x_id, company_id)`.
- Every write goes through `require_perm`, writes an audit row with `app.audit.write_audit`, and is confirmed in the UI with `confirmAction` (`frontend/src/ui/confirm.tsx`).
- Money is `Decimal` in Python and a 2-decimal string in JSON (`MoneyOut` from `app.tenants.schemas`); in forms use `toMoneyString` from `frontend/src/format.ts` and validate with `Number(toMoneyString(v)) > 0` (commas must be accepted).
- UI: `DataTable` with numbered rows, one fact per column, no "KSh" in cells, tabs not new pages, compact (`tenms-dense`).
- Errors are `DomainError(status, "snake_code")`; every new code gets a sentence in `frontend/src/pages/auth/errors.ts`.
- Dates of timestamps are Nairobi dates, converted the way `app/reports/service.py` `collected_by_month` does.
- Every new route with a path parameter is added to `COMPANY_SCOPED_ROUTES` in `backend/tests/test_isolation.py`.
- Local test runs: the machine is short of memory. Run only the test files a task touches; the full suites run once, in Task 7, in batches.
- In Git Bash never use `python - <<EOF`; write a script file and run `.venv/Scripts/python file.py </dev/null`.

## Review Focus

1. An amount typed with commas ("12,500") in the expense form is accepted — Task 5 test.
2. A receipt that is not a PDF/JPG/PNG, or is over 4 MB, is refused with a named error and no expense is half-saved — Task 2 test.
3. A period whose `from` is after `to`, or longer than 366 days with month columns, returns 422 `invalid_period`, not a 500 — Task 3 test.
4. A company with HR off, no payroll and no expenses still gets both reports (all zeros, no division by zero in margin) — Tasks 3 and 4 tests.
5. An expense whose property was later archived still lists, edits and reports under that property — Task 2 test.

---

### Task 1: Schema, model and permissions

**Files:**
- Create: `backend/alembic/versions/0031_expenses.py`, `backend/app/models/expenses.py`
- Modify: `backend/app/models/__init__.py` (export `Expense`), `backend/app/models/company.py` (two columns), `backend/app/auth/permissions.py`, `frontend/src/api/types.ts` (`PermissionKey`)
- Test: `backend/tests/test_expenses_schema.py`

**Interfaces — Produces:**
- Table `expenses`: `id`, `company_id`, `expense_date date NOT NULL`, `category text NOT NULL` CHECK in (`repairs`, `supplies`, `utilities`, `security`, `cleaning`, `garbage`, `insurance`, `rates_licences`, `professional_fees`, `transport`, `office`, `bank_charges`, `other`, `statutory_remittance`, `staff_costs`), `description text NOT NULL`, `amount numeric(12,2) NOT NULL CHECK (amount > 0)`, `property_id bigint NULL`, `unit_id bigint NULL`, `maintenance_request_id bigint NULL`, `payee text`, `status text NOT NULL DEFAULT 'unpaid'` CHECK in (`paid`, `unpaid`), `paid_on date`, `pay_method text` CHECK in (`cash`, `mpesa`, `bank`, `other`), `reference text`, `receipt_key text`, `receipt_name text`, `voided_at timestamptz`, `void_reason text`, `created_by bigint REFERENCES users(id)`, `created_at`. CHECK `(status = 'paid') = (paid_on IS NOT NULL)`. Composite FKs to `properties`, `units`, `maintenance_requests` on `(id, company_id)` (add the `UNIQUE (id, company_id)` on `maintenance_requests` if it is missing). Indexes on `(company_id, expense_date)` and `(company_id, paid_on)`.
- `companies.opening_cash_balance numeric(14,2) NULL`, `companies.opening_cash_date date NULL`, CHECK both null or both set. Check how `tenms_app` is granted UPDATE on `companies` (column list or table) and extend it if it is a column list.
- `app.models.Expense` mirroring the table (style of `app/models/hr.py`).
- Permissions `expenses.view` ("View expenses") and `expenses.manage` ("Record expenses"), group "Maintenance", placed after `maintenance.manage`; `DEFAULT_STAFF_PERMISSIONS` also excludes keys starting `expenses.`.
- `PermissionKey` gains `'expenses.view' | 'expenses.manage'`.

- [ ] **Step 1: Write `test_expenses_schema.py`** — follow `tests/test_hr_schema.py`: (a) as `tenms_app` with company A's context, an expense of company B is invisible; (b) with a tenant context, zero rows; (c) inserting `status='paid'` with `paid_on` NULL raises; (d) `amount = 0` raises; (e) `"expenses.view" not in DEFAULT_STAFF_PERMISSIONS` and both keys are in `ALL_PERMISSIONS`.
- [ ] **Step 2: Run it** — `.venv/Scripts/python -m pytest tests/test_expenses_schema.py -q -p no:cacheprovider`. Expected: FAIL (relation "expenses" does not exist).
- [ ] **Step 3: Write the migration, the model and the permission entries.**
- [ ] **Step 4: Apply and round-trip** — `alembic upgrade head`, `alembic downgrade -1`, `alembic upgrade head`; all three exit 0. Re-run Step 2: PASS. Also run `tests/test_hr_access.py tests/test_roles.py` (whichever exists for the permission matrix): PASS.
- [ ] **Step 5: Commit** — `feat(expenses): expenses table, opening cash balance columns, permissions`.

---

### Task 2: Expenses API

**Files:**
- Create: `backend/app/expenses/__init__.py`, `schemas.py`, `service.py`, `router.py`
- Modify: `backend/app/main.py` (include router), `backend/tests/test_isolation.py`
- Test: `backend/tests/test_expenses.py`, helper `backend/tests/expense_helpers.py`

**Interfaces — Consumes:** `Expense`, the two permission keys (Task 1); `app.storage.write/read/delete`; the sniff-and-clean approach of `app/tenants/documents.py` (`_sniff`, `_clean_name`) — import those helpers rather than copy them (make them public names if needed).

**Interfaces — Produces:**
- `CATEGORIES: tuple[tuple[str, str], ...]` in `schemas.py` — (code, label) in the spec's order; `CASH_ONLY = {"statutory_remittance"}`.
- `ExpenseIn` (`expense_date`, `category`, `description`, `amount`, `property_id=None`, `unit_id=None`, `maintenance_request_id=None`, `payee=None`, `status="unpaid"`, `paid_on=None`, `pay_method=None`, `reference=None`), `ExpensePatch` (all optional), `PayIn` (`paid_on`, `pay_method`, `reference=None`), `VoidIn` (`reason`), `ExpenseOut` (all columns + `property_name`, `unit_label`, `request_title`, `has_receipt: bool`, `voided: bool`), `ExpenseList` (`rows: list[ExpenseOut]`, `total: MoneyOut`, `paid_total: MoneyOut`, `unpaid_total: MoneyOut`).
- Routes, prefix `/api/expenses`:
  - `GET ""` (`expenses.view`): query `date_from`, `date_to`, `property_id`, `category`, `state` in `paid|unpaid|voided|all` (default `all` = not voided), `maintenance_request_id`; newest first → `ExpenseList` (totals exclude voided).
  - `POST ""` 201, `PATCH "/{expense_id}"`, `POST "/{expense_id}/pay"`, `POST "/{expense_id}/void"` (`expenses.manage`) → `ExpenseOut`.
  - `PUT "/{expense_id}/receipt"` (multipart `file`), `GET "/{expense_id}/receipt"` (inline file), `DELETE "/{expense_id}/receipt"`.
  - `GET "/categories"` → `[{code, label, cash_only}]`, leaving out `staff_costs` when the company has `hr_enabled`.
- Error codes: `expense_not_found` 404, `expense_voided` 409 (any write to a voided one), `paid_on_required` 422, `paid_on_in_future` 422, `paid_fields_when_unpaid` 422, `property_not_found` 404, `unit_not_in_property` 422, `request_not_found` 404, `category_not_available` 422 (`staff_costs` while HR is on), `already_paid` 409, `receipt_type` 415, `receipt_too_large` 413 (limit 4 * 1024 * 1024 bytes).
- Rules: `maintenance_request_id` set and `property_id` omitted → property and unit copied from the request. Marking unpaid clears `paid_on`, `pay_method`, `reference`. Audit actions `expense.created`, `expense.updated`, `expense.paid`, `expense.voided`, `expense.receipt_added`, `expense.receipt_removed`. Replacing or removing a receipt deletes the old stored file; voiding keeps it.
- `tests/expense_helpers.py`: `expense_body(**kw) -> dict` (defaults: `expense_date="2026-11-10"`, `category="repairs"`, `description="Fix gate"`, `amount="1500"`), `make_expense(client, **kw) -> dict`.

- [ ] **Step 1: Write `test_expenses.py`**, reusing the world/admin fixtures style of `tests/test_hr_employees.py` plus a property/unit/maintenance request made through the API or factories. Tests, one behaviour each:
  - `test_create_list_and_totals` — two expenses (one paid 2,000 on 2026-11-12 by mpesa, one unpaid 1,500): list returns both, `total == "3500.00"`, `paid_total == "2000.00"`, `unpaid_total == "1500.00"`; audit `expense.created` twice.
  - `test_filters` — `date_from/date_to`, `category`, `property_id`, `state=paid|unpaid|voided`.
  - `test_paid_rules` — paid without `paid_on` → 422 `paid_on_required`; `paid_on` tomorrow → `paid_on_in_future`; unpaid with `pay_method` → `paid_fields_when_unpaid`.
  - `test_pay_then_void` — `/pay` sets the three fields; second `/pay` → 409 `already_paid`; `/void` with reason → `voided: true`, gone from `state=all`, present in `state=voided`; PATCH after void → 409 `expense_voided`.
  - `test_from_request_copies_property_and_unit`; `test_unit_must_belong_to_property` → 422.
  - `test_staff_costs_only_when_hr_off` — with `hr_enabled` true: POST `staff_costs` → 422 `category_not_available`, and `/categories` omits it; with it false both work.
  - `test_receipt_upload_view_replace_delete` — PDF bytes round-trip with `content-type: application/pdf`; a `.txt` body → 415 `receipt_type`; 4 MB + 1 byte → 413 `receipt_too_large` and `has_receipt` stays false.
  - `test_archived_property_still_lists` — archive the property after creating; the expense still lists with `property_name`, and PATCH of `description` succeeds.
  - `test_permissions` — a role with only `expenses.view` can GET, gets 403 on POST; the default Staff role gets 403 on GET.
- [ ] **Step 2: Run** `pytest tests/test_expenses.py -q -p no:cacheprovider`. Expected: FAIL (404s).
- [ ] **Step 3: Implement** schemas, service (`create`, `update`, `pay`, `void`, `rows`, receipt functions), router; register in `main.py`.
- [ ] **Step 4: Add the path-parameter routes to `test_isolation.py`**, run `pytest tests/test_expenses.py tests/test_isolation.py -q -p no:cacheprovider`. Expected: PASS.
- [ ] **Step 5: Commit** — `feat(expenses): record, pay, void and attach receipts to expenses`.

---

### Task 3: Profit and loss

**Files:**
- Create: `backend/app/reports/finance.py`
- Modify: `backend/app/reports/router.py` (endpoint + PDF)
- Test: `backend/tests/test_finance_pnl.py`

**Interfaces — Consumes:** `Expense`, `CATEGORIES`, `CASH_ONLY` (Task 2); `app.payroll.reports._final_runs`/`by_property` for the payroll basis (make what you reuse public); `app.reports.service` helpers `months`, `_in_property`.

**Interfaces — Produces:**
- `finance.Line` — dataclass `(code: str, label: str, amount: Decimal)`.
- `finance.profit_and_loss(db, first: date, last: date, property_id: int | None, *, hr_enabled: bool) -> dict` with keys `income: list[Line]`, `income_total`, `expenses: list[Line]`, `staff: list[Line]` (codes `salaries`, `employer_statutory`; empty when HR off), `costs_total`, `net`, `margin_pct: Decimal | None` (None when income is 0), `warnings: list[str]`. Lines with a zero amount are left out, except that totals always appear.
- Income line codes and labels, in this order: `rent` Rent, `water` Water, `power` Power, `internet` Internet, `service_charge` Service charge, `garbage` Garbage, `late_penalty` Late penalties, `damages` Damages and move-out charges, `other` Other income.
- `finance.check_period(first, last) -> None` raising `DomainError(422, "invalid_period")` when `first > last` or the span exceeds 366 days. Used by Task 4 too.
- `GET /api/reports/profit-loss` (`reports.view`): `date_from`, `date_to` (default: first and last day of the current Nairobi month), `property_id`, `format` json|csv|pdf. JSON model `ProfitLossOut` mirrors the dict with `MoneyOut` amounts. PDF: title "Profit and loss", subtitle = scope lines + period, one `pdf.Table` with section rows (Income, Costs) and bold totals; file name `profit-loss`.

**Rules the tests pin (all from the spec's "Profit and loss" section):**
- Income = `ledger_entries` with `entry_type in ('charge','adjustment')`, `entry_date` in the period, excluding categories `deposit`, `deposit_applied`, `payment_reversal`; property through tenancy → unit.
- An `adjustment` with category `void` is re-labelled to the categories of that invoice's lines (join `invoice_id` → `invoice_lines`, negative of each line's amount, deposit lines skipped), dated the void's `entry_date`.
- Costs = expenses not voided, `expense_date` in the period, category not in `CASH_ONLY`, paid or not.
- Staff = approved/paid payroll runs whose `(year, month)` 1st falls in `[first, last]`: gross, and employer NSSF + employer levy. With `property_id`, only lines whose snapshot `property_id` matches; head-office lines only when `property_id` is None.
- Warning "Staff costs were also typed as expenses in <Month YYYY>" for any month having both a payroll and a `staff_costs` expense.

- [ ] **Step 1: Write `test_finance_pnl.py`.** Build data through the API (a tenancy billed 20,000 rent + 1,000 water in November 2026, a 20,000 deposit on the move-in invoice, expenses, and for the payroll test an employee with a run approved for November). Tests:
  - `test_income_by_category_excludes_deposit` — `rent == "20000.00"`, `water == "1000.00"`, no deposit line, `income_total == "21000.00"`.
  - `test_expenses_paid_and_unpaid_count_but_not_voided_or_remittance` — repairs 1,500 unpaid + supplies 500 paid + voided 900 + `statutory_remittance` 3,000 → `costs_total == "2000.00"`.
  - `test_void_in_later_month_reduces_that_month_under_original_category` — invoice issued in November, voided with `clock` frozen in December: November unchanged; December shows `rent == "-20000.00"`; no line with code `void`.
  - `test_reversed_payment_is_not_income`.
  - `test_staff_cost_equals_payroll_summary` — `salaries + employer_statutory` equals gross + employer_nssf + employer_levy of `GET /api/payroll/reports/summary?year=2026` for November.
  - `test_property_filter_adds_up` — each property's `net` + the head-office remainder == whole-company `net`.
  - `test_empty_company_is_all_zero` — HR off, nothing recorded: totals `"0.00"`, `margin_pct is None`, `staff == []`.
  - `test_invalid_period` — `date_from` after `date_to` → 422 `invalid_period`; 400-day span → 422.
  - `test_pdf_and_csv` — `format=pdf` returns `application/pdf` containing "Profit and loss" and "Net profit" (use `_pdf_text` from `tests/test_billing.py`); `format=csv` has a header row and the totals.
  - `test_needs_reports_view` — 403 without it.
- [ ] **Step 2: Run** `pytest tests/test_finance_pnl.py -q -p no:cacheprovider`. Expected: FAIL (404).
- [ ] **Step 3: Implement `finance.profit_and_loss`, `check_period`, the endpoint and the PDF.**
- [ ] **Step 4: Run Step 2 again plus `tests/test_payroll_reports.py`.** Expected: PASS.
- [ ] **Step 5: Commit** — `feat(reports): profit and loss report`.

---

### Task 4: Cashflow statement and opening cash balance

**Files:**
- Modify: `backend/app/reports/finance.py`, `backend/app/reports/router.py`, `backend/app/company/router.py` (+ its schemas)
- Test: `backend/tests/test_finance_cashflow.py`

**Interfaces — Consumes:** `finance.Line`, `finance.check_period` (Task 3); `app.reports.service.collections`/`_collected_between` for the matched-payments basis; `app.reports.service.deposits` for the memo line.

**Interfaces — Produces:**
- `finance.cashflow(db, first: date, last: date, property_id: int | None, *, hr_enabled: bool, opening: tuple[Decimal, date] | None) -> dict` with keys `money_in: list[Line]` (codes `mpesa`, `bank`, `cash`, `other` labelled "Received from tenants: M-Pesa" etc., and `unallocated` "Received, not yet allocated" — whole company only), `in_total`, `money_out: list[Line]` (one per expense category with code `exp_<category>`, then `net_pay` "Net pay to staff", `staff_loans` "Staff loans and advances given", `refunds` "Refunds to tenants"), `out_total`, `net_movement`, `opening: Decimal | None`, `closing: Decimal | None`, `deposits_held: Decimal`, `notes: list[str]`.
- Opening: when the company has an opening balance dated on or before `first` and `property_id is None`, `opening = balance + net movement from that date to first − 1 day`; otherwise `None` with the note "Add an opening cash balance in Company settings to see opening and closing cash." (and, for a property filter, "Opening and closing cash are shown for the whole company only.").
- `GET /api/reports/cashflow` — same parameters and formats as profit-loss; model `CashflowOut`; PDF title "Cashflow statement", file name `cashflow`.
- Company update (`PUT /api/company`): accepts `opening_cash_balance: Decimal | None` (>= 0) and `opening_cash_date: date | None`; both or neither else 422 `opening_cash_incomplete`; company admins only (as the rest of that route); audited `company.opening_cash_set`. `CompanyOut` returns both.

**Rules the tests pin:**
- Money in: payments with `status = 'matched'` by Nairobi date of `paid_at`, by `method`; `status = 'unmatched'` in `unallocated`; `reversed` nowhere.
- Expenses paid: not voided, `status = 'paid'`, by `paid_on`, including `statutory_remittance`.
- Net pay: payroll lines with `paid_at` set and not skipped, by Nairobi date of `paid_at`, `net`.
- Staff loans: `employee_loans.principal` by `created_at` date, excluding `notes = 'Opening balance (import)'` and `opening_recovered > 0`.
- Refunds: `ledger_entries.entry_type = 'refund'` by `entry_date`, as a positive money-out amount.

- [ ] **Step 1: Write `test_finance_cashflow.py`:**
  - `test_received_matches_collections_report` — sum of the four method lines == sum of `GET /api/reports/collections` for the same dates; an unmatched payment of 700 shows only in `unallocated`.
  - `test_unpaid_expense_absent_until_paid_on_paid_date` — expense dated 2026-10-28, unpaid: absent from November; `/pay` with `paid_on=2026-11-03`: November `exp_repairs == amount`, October still without it.
  - `test_statutory_remittance_is_money_out`.
  - `test_net_pay_counts_when_marked_paid` — approved run: no `net_pay`; after mark-paid: equals the lines' net.
  - `test_refund_and_deposits_memo` — a refund of 2,000 appears in `refunds`; `deposits_held` equals the Deposits report "Held" total.
  - `test_imported_loans_are_not_money_out`.
  - `test_opening_and_closing` — opening balance 100,000 as at 2026-11-01; receipts 21,000 and paid expenses 2,000 in November; December report: `opening == "119000.00"`, `closing == opening + net_movement`; with a property filter `opening is None` and the note is present.
  - `test_no_opening_balance_note`; `test_opening_cash_needs_both_fields` → 422 `opening_cash_incomplete`; staff without `settings.company` cannot set it.
  - `test_empty_company_is_all_zero`; `test_invalid_period`; `test_pdf` (contains "Cashflow statement" and "Net cash movement").
- [ ] **Step 2: Run** `pytest tests/test_finance_cashflow.py -q -p no:cacheprovider`. Expected: FAIL.
- [ ] **Step 3: Implement** `finance.cashflow`, the endpoint, the PDF, the company fields.
- [ ] **Step 4: Run Step 2 again plus `tests/test_company.py` (or the file that covers `PUT /api/company`).** Expected: PASS.
- [ ] **Step 5: Commit** — `feat(reports): cashflow statement and opening cash balance`.

---

### Task 5: Expenses screens

**Files:**
- Create: `frontend/src/pages/maintenance/ExpensesTab.tsx`, `ExpenseFormModal.tsx`, `expenses.ts` (queries, labels), tests `ExpensesTab.test.tsx`
- Modify: `frontend/src/pages/maintenance/MaintenancePage.tsx` (+ its test), `frontend/src/api/types.ts`, `frontend/src/App.tsx` (route guard), `frontend/src/layout/BackOfficeShell.tsx` (nav item visible with either permission), `frontend/src/pages/auth/errors.ts`

**Interfaces — Consumes:** the Task 2 routes and shapes. **Produces:** types `Expense`, `ExpenseIn`, `ExpenseList`, `ExpenseCategory` in `api/types.ts`; `expensesQuery(filters)`, `expenseCategoriesQuery()`, `invalidateExpenses(qc)` in `expenses.ts`; `<ExpenseFormModal expense? defaults? onClose />` (`defaults` carries `property_id`, `unit_id`, `maintenance_request_id`) — Task 6 does not use these, the Maintenance page does.

**Behaviour:**
- Maintenance page becomes two tabs, **Requests** (the present content, unchanged) and **Expenses**, tab kept in the URL as `?tab=expenses`. Each tab shows only with its permission (`maintenance.view` / `expenses.view`); the route and the nav item open with either.
- Expenses tab: filters (period from/to defaulting to this month, property, category, state Paid / Not yet paid / Voided / All); `DataTable` columns #, Date, Category, Description, Property ("Whole company" when none), Payee, Amount, Status (`StatusBadge` paid / unpaid / voided), Paid on; a totals line (Total, Paid, Not yet paid); Download menu; **Add expense** for `expenses.manage`. Row actions: Edit, Mark paid (unpaid only), View receipt (when present), Void (asks for a reason).
- Form: Date, Category, Description, Amount, Property (clearable = whole company), Unit (only units of the chosen property), Payee, "Paid" switch revealing Paid on / Paid by / Reference, Receipt (optional file, PDF/JPG/PNG, 4 MB checked in the browser before upload). Picking `statutory_remittance` shows: "Counts in the cashflow only. It is already part of payroll cost in the profit and loss." On edit, send only changed fields (pattern: `changedFields` in `pages/hr/EmployeeFormModal.tsx`).
- `UpdateRequestModal` gets a "Costs" section (only with `expenses.view`): that request's expenses (Date, Description, Amount, Status), their total, and **Add expense** opening the form with the request, property and unit prefilled.

- [ ] **Step 1: Write `ExpensesTab.test.tsx`** (mock `api` as `pages/hr/EmployeesPage.test.tsx` does):
  - lists rows with the nine column headers and the three totals;
  - "Add expense" with amount typed as `12,500` posts `amount: '12500.00'`, `status: 'unpaid'` and no paid fields;
  - switching "Paid" on requires Paid on and posts `status: 'paid'`, `paid_on`, `pay_method`;
  - the remittance note appears when that category is chosen;
  - "Mark paid" posts to `/expenses/5/pay`; "Void" posts the reason to `/expenses/5/void`;
  - a 5 MB file is refused in the form with "The receipt must be 4 MB or smaller" and nothing is posted;
  - without `expenses.manage` there is no Add expense button and no row actions.
  Extend `MaintenancePage.test.tsx`: the Expenses tab is absent without `expenses.view`; the request modal shows Costs with the total.
- [ ] **Step 2: Run** `npx vitest run src/pages/maintenance`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `npx vitest run src/pages/maintenance src/layout` and `npx tsc -b`. Expected: PASS, exit 0.
- [ ] **Step 5: Commit** — `feat(expenses): expenses tab, form and request costs`.

---

### Task 6: Report tabs and the opening balance setting

**Files:**
- Create: `frontend/src/pages/reports/FinancialReports.tsx`, `FinancialReports.test.tsx`
- Modify: `frontend/src/pages/reports/ReportsPage.tsx`, `paths.ts`, `frontend/src/api/types.ts`, `frontend/src/pages/settings/CompanySettingsPage.tsx` (+ test), `errors.ts`

**Interfaces — Consumes:** `GET /api/reports/profit-loss`, `GET /api/reports/cashflow`, the two company fields (Tasks 3–4). **Produces:** types `ProfitLoss`, `Cashflow`, `FinanceLine`.

**Behaviour:**
- Reports gets a new group "Financial" with tabs `profit-loss` "Profit & loss" and `cashflow` "Cashflow", shown to anyone who can open Reports. Each: From / To date inputs with presets (This month, Last month, This quarter, This year), the page's existing property filter, `ReportActions` (PDF, CSV) built with the same query string.
- Statement layout: a two-column compact table (Line, Amount), rendered with `DataTable` (not numbered) so its Download menu gives CSV, Excel and PDF of the statement as the other lists do. Month columns and click-through to the Expenses tab are not in this first cut. P&L: heading row "Income", its lines, bold "Total income"; "Costs", expense lines, staff lines, bold "Total costs"; bold "Net profit" (or "Net loss" with the amount in brackets when negative); "Margin" as a percentage or a dash. Cashflow: "Money in" … "Total in"; "Money out" … "Total out"; bold "Net cash movement"; "Opening cash" and "Closing cash" when present; a memo row "Tenant deposits held at period end"; notes and warnings as dimmed text under the table.
- Company settings (admins): "Opening cash balance" and "As at" inputs in the Company tab, saved with the existing form; clearing both removes it.

- [ ] **Step 1: Write `FinancialReports.test.tsx`:** P&L renders the sections, "Total income", "Net profit" and a margin from a mocked payload; a negative `net` renders "Net loss" and "(1,200.00)"; changing the period refetches with `date_from`/`date_to`; cashflow shows Opening and Closing only when the payload has them and shows the note otherwise; the PDF link carries the same query string. Extend `ReportsPage.test.tsx` (tabs present) and `CompanySettingsPage.test.tsx` (saving sends both opening fields; one without the other shows "Enter both the balance and its date").
- [ ] **Step 2: Run** `npx vitest run src/pages/reports src/pages/settings`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run Step 2 again and `npx tsc -b`.** Expected: PASS, exit 0.
- [ ] **Step 5: Commit** — `feat(reports): profit and loss and cashflow tabs, opening cash setting`.

---

### Task 7: Demo data and verification

**Files:**
- Modify: `backend/scripts/seed_demo.py` (five Kilima Homes expenses across two properties in the current and previous month: one unpaid, one with `statutory_remittance`, one linked to a maintenance request; opening cash balance 250,000 as at the first of the previous month; idempotent like the rest of the script)
- Create: screenshots `docs/screenshots/fin-01-expenses.png`, `fin-02-profit-loss.png`, `fin-03-cashflow.png`

- [ ] **Step 1: Run the full backend suite in three batches** (`tests/test_*.py` sorted, split in thirds). Expected: all pass, 1 skipped.
- [ ] **Step 2: Run** `npx vitest run`, `npx tsc -b`, `npm run build`, `npx oxlint src`. Expected: pass, exit 0, warnings only.
- [ ] **Step 3: Seed the dev DB** (`alembic upgrade head`, then the seed script) and run it twice to prove it is idempotent.
- [ ] **Step 4: Headless walkthrough** against the local servers (pattern: `docs/user-manual-src/shots.mjs`): sign in as the demo admin, open the Expenses tab, add an expense, mark it paid, open both reports for the current month, download both PDFs. Check by hand that P&L net = income − costs and cashflow closing = opening + net movement. Save the three screenshots.
- [ ] **Step 5: Commit** — `chore(expenses): demo data and screenshots`.
