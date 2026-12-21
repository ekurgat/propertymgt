# HR & Payroll — Stage 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A company with HR switched on can keep an employee register on a salary scale, run monthly (and supplementary) payrolls with correct Kenyan statutory deductions, recover loans and advances, issue payslips (preview, email, print-all), get M-Pesa/bank/cash payment lists and mark people paid.

**Architecture:** New backend package `app/hr` (employees, grades, loans, import) and `app/payroll` (pure calculator, runs, payslip PDF, payment lists, reports), one migration 0027 with company-scoped RLS tables plus the platform-wide `statutory_rates` table. The calculator is a pure function with no DB access; runs snapshot everything they used so approved payrolls never change. Frontend adds an "HR & Payroll" nav group (Employees, Payroll), a Salary scale settings tab, a platform Statutory rates page and an HR on/off switch on the platform Companies page.

**Tech Stack:** FastAPI, SQLAlchemy 2, Alembic (raw SQL migrations), PostgreSQL RLS, reportlab, openpyxl (already used by exports), React + Mantine + TanStack Query, Vitest, pytest.

**Spec:** `docs/superpowers/specs/2026-12-21-hr-payroll-design.md` (stage 1 sections + "Calls made after the builder check" + "Owner rulings after the builder check"). Read it before starting any task.

## Global Constraints
- Migration revision `0027`, `down_revision = "0026"`. Raw SQL in a `SCHEMA` string like `0019_move_out_charges.py`.
- Every company table: `company_id bigint NOT NULL REFERENCES companies(id)`, `ENABLE ROW LEVEL SECURITY`, policy `<t>_all` (`company_id = app_company_id()`), RESTRICTIVE `<t>_staff_only` (`app_tenant_id() IS NULL`), grants to `tenms_app` (and `SELECT` to `tenms_platform`). Composite FKs `(x_id, company_id)` as in 0019.
- Money `numeric(12,2)`; amounts in API JSON are strings with 2 dp (existing convention, e.g. `"3000.00"`). Rates `numeric(7,5)`.
- IDs are auto-numbered integers. Employee numbers `EMP{n}` from `companies.employee_number_format` / `next_employee_number` (default `'EMP{n}'`, 1001).
- Every write: `write_audit(...)` (app/audit.py) with action prefix `hr.` or `payroll.`; frontend wraps every write in `confirmAction` (frontend/src/ui/confirm.tsx).
- Every PDF opens in `PdfPreviewModal` before download. Tables use `DataTable` (numbered, nowrap, no KSh in cells). Detail pages use tabs, not new pages.
- When `companies.hr_enabled` is false every `/api/hr/*` and `/api/payroll/*` route returns 404 `hr_not_enabled` and the nav group is hidden.
- Permissions (new catalogue group `"HR & Payroll"`): `hr.view`, `hr.manage`, `payroll.view`, `payroll.run`, `payroll.approve`. None added to `DEFAULT_STAFF_PERMISSIONS`. (`leave.manage` is stage 3: do not add.)
- Salary fields (pay history, recurring items, loans, payroll) are returned only to holders of `payroll.view`; `hr.view` alone gets employee records with those fields omitted.
- Rounding: each statutory amount and PAYE rounded half-up to 2 dp; taxable pay never rounded before PAYE.
- Seed statutory row (effective 2026-02-01) values exactly as in the spec "Platform-wide statutory rules" section, plus: pension cap 30,000/month, insurance relief rate 0.15, insurance relief cap 5,000/month.
- Run backend tests from `backend/` with `.venv/Scripts/python -m pytest`; frontend with `npm test -- --run` from `frontend/`. Docker DB `tenms-db` must be up.

## Review Focus
1. **Employee joins or leaves mid-month** → basic pro-rated by calendar days in the month; an employee who exited before the month starts is not on the run. (Test in Task 7.)
2. **Loan instalment larger than remaining balance, or net would go negative** → recovery capped at the balance; if net < 0 the run refuses with 409 `net_negative` naming the employee, rather than saving a negative payslip. (Tests in Tasks 4 and 7.)
3. **Rates changed after a payroll was approved** → that payroll, its payslip PDF and totals are unchanged; the statutory row it used can no longer be edited (409 `rate_in_use`). (Tests in Tasks 3 and 7.)
4. **Staff user with `hr.view` but not `payroll.view`** → sees employees but no salary, loan or payroll figures anywhere (list, detail, search, exports). (Test in Task 5.)
5. **Supplementary run after the regular one is paid** → PAYE/NSSF/SHIF/Levy on the supplementary run equal (combined-month figure − already deducted), never double personal relief or double NSSF cap. (Test in Task 4 and Task 7.)

---

### Task 1: Migration 0027 and models

**Files:**
- Create: `backend/alembic/versions/0027_hr_payroll.py`
- Create: `backend/app/models/hr.py` (Employee, PayGrade, EmployeePayHistory, EmployeeRecurringItem, EmployeeLoan, EmployeeOpeningYtd, StatutoryRate, PayrollRun, PayrollLine, PayrollLineItem)
- Modify: `backend/app/models/__init__.py` (export them), `backend/app/models/company.py` (`hr_enabled`, `employee_number_format`, `next_employee_number`), `backend/app/models/email.py` (`payroll_line_id`)
- Test: `backend/tests/test_hr_schema.py`

**Interfaces:**
- Produces tables (columns per spec "Stage 1 — data" plus):
  - `statutory_rates` (platform-wide, no company_id): `id, effective_from date UNIQUE, paye_bands jsonb` (list of `{"upto": "24000.00"|null, "rate": "0.10"}`), `personal_relief, disability_exemption, nssf_rate, nssf_lel, nssf_uel, shif_rate, shif_min, shif_cap NULL, levy_employee_rate, levy_employer_rate, pension_cap, insurance_relief_rate, insurance_relief_cap, nssf_deductible bool, shif_deductible bool, levy_deductible bool, notes, created_by, created_at`. Policy: app role `SELECT` (policy `USING (true)`), platform role `SELECT, INSERT, UPDATE`. Migration inserts the seed row.
  - `employees` incl. `secondary_employment bool default false`, `pay_method CHECK IN ('mpesa','bank','cash')`, `status CHECK IN ('active','exited')`, `employment_type CHECK IN ('permanent','contract','casual')`, `user_id bigint NULL REFERENCES users(id)` (unused until stage 4), unique `(company_id, number)`, partial uniques on KRA PIN and ID number.
  - `employee_pay_history`: `pay_basis CHECK IN ('gross','net')`, `amount` (gross basic, or agreed net when `net`), `effective_from date` (first of a month), unique `(employee_id, effective_from)`.
  - `employee_recurring_items`: `kind CHECK IN ('earning','deduction','relief')`, `taxable bool` (earnings), `reduces_taxable bool` (deductions, e.g. pension), `relief_type CHECK IN ('insurance') NULL`, `from_month date`, `to_month date NULL`.
  - `employee_loans`: `kind CHECK IN ('loan','advance')`, `principal`, `instalment`, `opening_recovered numeric default 0` (for imported balances), `start_month date`, `status CHECK IN ('active','cleared','written_off')`.
  - `employee_opening_ytd`: `employee_id, tax_year smallint, gross, taxable, paye, nssf, shif, levy, pension, insurance_relief`, unique `(employee_id, tax_year)`.
  - `payroll_runs`: `year, month, kind CHECK IN ('regular','supplementary'), sequence smallint, status CHECK IN ('draft','approved','paid'), statutory_rate_id, totals jsonb NULL, approved_by, approved_at, created_by`; partial unique `(company_id, year, month) WHERE kind='regular'`; unique `(company_id, year, month, sequence)`.
  - `payroll_lines`: `run_id, employee_id, snapshot jsonb, days_in_month, days_worked, gross, taxable, paye, net, skipped bool, paid_at, paid_by, payment_ref`; unique `(run_id, employee_id)`.
  - `payroll_line_items`: `line_id, kind CHECK IN ('earning','deduction','relief','statutory','employer'), code text, name, amount, taxable bool, reduces_taxable bool, source CHECK IN ('basic','recurring','loan','advance','manual','statutory'), loan_id NULL, recurring_item_id NULL`.
  - `employee_imports`: `filename, uploaded_by, status CHECK IN ('preview','committed'), rows jsonb, created_ids jsonb NULL, committed_at` (mirrors `portfolio_imports`).
  - `email_outbox.payroll_line_id bigint NULL` (app INSERT column grant extended).
- SQLAlchemy models mirror the columns (types as in `models/billing.py`).

- [ ] **Step 1: Write failing tests** in `test_hr_schema.py`:
  - `test_statutory_seed_row`: `select effective_from, personal_relief, nssf_uel, shif_min from statutory_rates` → `(date(2026,2,1), Decimal("2400.00"), Decimal("108000.00"), Decimal("300.00"))`.
  - `test_hr_tables_isolated`: two companies, insert an employee in each with the owner engine, then as company A's app session `select count(*) from employees` == 1 (pattern: `tests/test_rls.py`).
  - `test_one_regular_run_per_month`: second `regular` run for the same month raises IntegrityError; a `supplementary` run for the same month with sequence 2 succeeds.
- [ ] **Step 2:** Run `.venv/Scripts/python -m pytest tests/test_hr_schema.py -v` → FAIL (no table).
- [ ] **Step 3:** Write the migration and models. `downgrade` drops the tables, the new columns and the outbox column.
- [ ] **Step 4:** Run the test file and `tests/test_migrations.py` → PASS (round-trip may skip, as today).
- [ ] **Step 5:** Commit `feat(hr): schema for employees, statutory rates and payroll (0027)`.

### Task 2: Switch, permissions and HR context dependency

**Files:**
- Modify: `backend/app/auth/permissions.py`, `backend/app/auth/router.py` (`CompanyOut.hr_enabled: bool`), `backend/app/platform/router.py` (`POST /api/platform/companies/{id}/hr` body `{"enabled": bool}`; `PlatformCompanyOut.hr_enabled`)
- Create: `backend/app/hr/__init__.py`, `backend/app/hr/deps.py`
- Test: `backend/tests/test_hr_access.py`

**Interfaces:**
- Produces `require_hr(*permissions: str)` in `app/hr/deps.py`: a dependency like `require_perm` that first loads `Company.hr_enabled` for `ctx.company_id` and raises `DomainError(404, "hr_not_enabled")` when false; returns `CompanyContext`. Also `can(ctx, "payroll.view") -> bool` helper using the same permission lookup as `require_perm` (reuse `_permissions` in `auth/deps.py`; expose it as `permissions_of(ctx) -> frozenset[str]` there).
- Frontend `PermissionKey` gains the 5 keys (Task 11).

- [ ] **Step 1: Failing tests:** platform admin toggles HR on (`200`, audit `platform.hr_enabled`); `/auth/me` company entry has `hr_enabled: true`; a staff user without HR perms gets 403 from a probe route `GET /api/hr/employees` (route arrives in Task 5 — for this task assert via a tiny test-only router registered in the test with `require_hr("hr.view")`); company with HR off gets 404 `hr_not_enabled` even as admin; the roles catalogue `GET /api/roles/catalogue` lists group "HR & Payroll" with the 5 keys.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run `tests/test_hr_access.py tests/test_roles.py tests/test_auth.py` → PASS.
- [ ] **Step 5:** Commit `feat(hr): per-company HR switch and payroll permissions`.

### Task 3: Statutory rates (platform)

**Files:**
- Create: `backend/app/payroll/__init__.py`, `backend/app/payroll/rules.py`, `backend/app/payroll/rates_router.py`
- Modify: `backend/app/main.py` (include router)
- Test: `backend/tests/test_statutory_rates.py`

**Interfaces:**
- Produces in `rules.py`:
  ```python
  @dataclass(frozen=True)
  class Band: upto: Decimal | None; rate: Decimal
  @dataclass(frozen=True)
  class Rules:
      id: int; effective_from: date; bands: tuple[Band, ...]; personal_relief: Decimal
      disability_exemption: Decimal; nssf_rate: Decimal; nssf_lel: Decimal; nssf_uel: Decimal
      shif_rate: Decimal; shif_min: Decimal; shif_cap: Decimal | None
      levy_employee_rate: Decimal; levy_employer_rate: Decimal; pension_cap: Decimal
      insurance_relief_rate: Decimal; insurance_relief_cap: Decimal
      nssf_deductible: bool; shif_deductible: bool; levy_deductible: bool
  def rules_for(db: Session, year: int, month: int) -> Rules   # 422 no_statutory_rates if none
  def rules_by_id(db: Session, rate_id: int) -> Rules
  ```
- Routes (platform admin, `PlatformDb`): `GET /api/platform/statutory-rates`, `POST` (new row; 409 `effective_date_taken`), `PUT /{id}` (409 `rate_in_use` when any `payroll_runs` with status ≠ draft references it). Read for company users: `GET /api/payroll/rates/current` (`require_hr("payroll.view")`). Validation: bands ascending, exactly one open (null `upto`) band and it is last, rates 0–1.

- [ ] **Step 1: Failing tests:** list returns the seed; create 2026-07-01 row → `rules_for(db, 2026, 7).id` is the new row and `rules_for(db, 2026, 6)` the seed; `rules_for(db, 2026, 1)` → 422 `no_statutory_rates`; bands without open last band → 422; PUT on a row used by an approved run → 409 `rate_in_use` (insert the run with the owner engine); non-platform user → 403.
- [ ] **Step 2–4:** Run → FAIL; implement; run → PASS.
- [ ] **Step 5:** Commit `feat(payroll): platform statutory rates with effective dates`.

### Task 4: The payslip calculator (pure)

**Files:**
- Create: `backend/app/payroll/calc.py`
- Test: `backend/tests/test_payroll_calc.py` (no DB fixtures)

**Interfaces:**
- Consumes `Rules`, `Band` (Task 3).
- Produces:
  ```python
  @dataclass(frozen=True)
  class Item:
      kind: Literal["earning", "deduction", "relief"]; code: str; name: str; amount: Decimal
      taxable: bool = True; reduces_taxable: bool = False
      relief_type: Literal["insurance"] | None = None
      source: str = "manual"; loan_id: int | None = None; recurring_item_id: int | None = None
  @dataclass(frozen=True)
  class Prior:            # what earlier approved runs of the same month already used
      items: tuple[Item, ...]; basic: Decimal; paye: Decimal; nssf: Decimal; shif: Decimal
      levy: Decimal
  @dataclass(frozen=True)
  class PayInput:
      basic: Decimal; items: tuple[Item, ...]; disabled: bool; secondary: bool
      prior: Prior | None = None
  @dataclass(frozen=True)
  class PayResult:
      gross: Decimal; taxable: Decimal; nssf: Decimal; shif: Decimal; levy: Decimal
      paye: Decimal; personal_relief: Decimal; insurance_relief: Decimal
      employer_nssf: Decimal; employer_levy: Decimal; total_deductions: Decimal; net: Decimal
  def compute(inp: PayInput, rules: Rules) -> PayResult
  def gross_up(target_net: Decimal, items: tuple[Item, ...], disabled: bool, secondary: bool,
               rules: Rules, prior: Prior | None = None) -> Decimal   # returns basic
  def prorate(amount: Decimal, days_worked: int, days_in_month: int) -> Decimal
  ```
- Rules of the calculation (the order matters):
  1. gross = basic + taxable and non-taxable earnings (non-taxable earnings add to net but not to taxable pay).
  2. NSSF = rate × min(pensionable, LEL) + rate × max(min(pensionable, UEL) − LEL, 0), pensionable = gross of taxable earnings + basic. Employer NSSF = same.
  3. SHIF = max(round(gross × rate), shif_min), capped at `shif_cap` if set. Levy = round(gross × employee rate); employer levy = round(gross × employer rate).
  4. taxable = (basic + taxable earnings) − (NSSF if deductible) − (SHIF if deductible) − (Levy if deductible) − min(sum of `reduces_taxable` deductions, pension_cap).
  5. base = max(taxable − disability_exemption, 0) if disabled else taxable.
  6. secondary: PAYE = round(base × top band rate), no reliefs. Otherwise tax by bands on base, minus personal relief, minus insurance relief = min(round(sum of insurance relief items × rate), cap); PAYE = max(round(result), 0).
  7. total_deductions = NSSF + SHIF + Levy + PAYE + all deduction items; net = gross − total_deductions.
  8. With `prior`: compute on the combined month (prior.basic + basic, prior.items + items), then each of NSSF, SHIF, Levy, PAYE for this run = combined − prior's amount (floored at 0); gross/net are this run's own.
- `gross_up`: bisection on basic in cents between target_net and 3 × target_net + 1,000,000 until `compute(...).net == target_net` (or the lowest basic whose net ≥ target, to the cent).

- [ ] **Step 1: Failing tests** (seed rules built in a fixture `seed_rules()` matching the migration seed):
  - `test_30k`: basic 30,000 → nssf 1800.00, shif 825.00, levy 450.00, taxable 26925.00, paye 731.25, net 26193.75, employer_nssf 1800.00, employer_levy 450.00.
  - `test_150k_nssf_cap`: 150,000 → nssf 6480.00, shif 4125.00, levy 2250.00, taxable 137145.00, paye 33526.85, net 103618.15.
  - `test_low_pay_shif_minimum_and_no_negative_paye`: 8,000 → nssf 480.00, shif 300.00, levy 120.00, paye 0.00, net 7100.00.
  - `test_disabled_exemption`: 200,000, disabled → taxable 185020.00, paye 2889.35, net 182130.65.
  - `test_secondary_employment`: 30,000, secondary → paye 9423.75, net 17501.25.
  - `test_pension_and_insurance_relief`: basic 100,000; deduction item pension 10,000 `reduces_taxable=True`; relief item insurance premium 4,000 → nssf 6000.00, taxable 79750.00, paye 15708.35, net 64041.65.
  - `test_non_taxable_earning`: basic 30,000 + non-taxable "Mileage" 2,000 → paye 731.25 unchanged from test_30k, shif 880.00 (2.75% of 32,000), net = 32000 − deductions.
  - `test_gross_up`: `gross_up(Decimal("26193.75"), (), False, False, rules)` == `Decimal("30000.00")`.
  - `test_supplementary_combined`: prior = result of 30,000 regular; supplementary bonus earning 10,000 → paye == paye(40,000 combined) − 731.25, nssf == nssf(40,000) − 1800.00, personal relief not applied twice.
  - `test_prorate`: `prorate(Decimal("31000"), 10, 31)` == `Decimal("10000.00")`.
- [ ] **Step 2–4:** Run → FAIL; implement; run → PASS.
- [ ] **Step 5:** Commit `feat(payroll): pure payslip calculator with statutory deductions`.

### Task 5: Salary scale and employees API

**Files:**
- Create: `backend/app/hr/schemas.py`, `backend/app/hr/router.py`, `backend/app/hr/service.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_hr_employees.py`

**Interfaces:**
- Routes (all `require_hr`):
  - Grades: `GET/POST /api/hr/grades`, `PATCH/DELETE /api/hr/grades/{id}` (`hr.manage` to write; delete refused 409 `grade_in_use`). `steps` optional list of amounts; `min_basic ≤ max_basic`.
  - Employees: `GET /api/hr/employees?status=&property_id=` (`hr.view`), `POST` (`hr.manage`, allocates number via `companies.next_employee_number` under `SELECT ... FOR UPDATE`), `GET/PATCH /api/hr/employees/{id}`, `POST /api/hr/employees/{id}/exit` (`{end_date, reason}`).
  - Pay: `GET/POST /api/hr/employees/{id}/pay` (`payroll.view` / `payroll.run`): add a pay history row (`effective_from` first of a month, `pay_basis`, `amount`, `grade_id`, `step`, `reason`); 422 `amount_outside_grade` when the grade has bounds and amount is outside them (gross basis only).
  - Recurring items: `GET/POST /api/hr/employees/{id}/items`, `PATCH/DELETE /api/hr/items/{id}` (`payroll.view` / `payroll.run`).
- Produces `service.current_pay(db, employee_id, year, month) -> EmployeePayHistory | None` and `service.items_for(db, employee_id, year, month) -> list[EmployeeRecurringItem]` for Task 7.
- `EmployeeOut` has `basic: str | None` and `pay_basis: str | None`, filled only when the caller holds `payroll.view`.
- Validation: KRA PIN `^[AP]\d{9}[A-Z]$` (uppercase stored); M-Pesa number normalised to `2547XXXXXXXX`/`2541XXXXXXXX` (reuse phone normaliser from tenants if present, else add one in `hr/service.py`); `pay_method=mpesa` needs a phone, `bank` needs bank name + account number. Duplicate PIN/ID → 409 `kra_pin_taken` / `id_number_taken`.

- [ ] **Step 1: Failing tests:** create grade + employee → number `EMP1001`, then `EMP1002`; PIN lowercase input stored upper; invalid PIN 422; mpesa without phone 422; duplicate PIN 409; pay row outside grade 422; **Review Focus 4:** staff role with only `hr.view` lists employees with `basic` null and gets 403 on `/pay` and `/items`; exit sets status `exited`; every write audited (`hr.employee.created`, `hr.pay.added`, ...).
- [ ] **Step 2–4:** Run → FAIL; implement; run → PASS.
- [ ] **Step 5:** Commit `feat(hr): salary scale, employee register and pay history API`.

### Task 6: Loans and advances

**Files:**
- Create: `backend/app/hr/loans.py` (router + service)
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_hr_loans.py`

**Interfaces:**
- Routes: `GET/POST /api/hr/employees/{id}/loans` (`payroll.view` / `payroll.run`), `POST /api/hr/loans/{id}/write-off` (`payroll.approve`). Advance: `instalment` forced to `principal`.
- Produces `loans.balance(db, loan_id) -> Decimal` = principal − opening_recovered − sum of `payroll_line_items.amount` where `loan_id` = it and the run status ≠ draft; `loans.due_for(db, employee_id, year, month) -> list[tuple[EmployeeLoan, Decimal]]` — active loans with `start_month ≤ month`, amount = min(instalment, balance), balance > 0. Loan status becomes `cleared` when balance hits 0 at approval (Task 7 calls `loans.settle_after_approval(db, run_id)`).
- `LoanOut` includes `balance` and `recovered`.

- [ ] **Step 1: Failing tests:** loan 10,000 instalment 3,000 → due 3,000; after balance 1,000 (seed recoveries via owner engine on an approved run) due is 1,000 (**Review Focus 2**); advance due in full; start_month in future → not due; write-off sets status, no longer due; balance excludes draft runs.
- [ ] **Step 2–4:** Run → FAIL; implement; run → PASS.
- [ ] **Step 5:** Commit `feat(hr): loans and salary advances with balances`.

### Task 7: Payroll runs

**Files:**
- Create: `backend/app/payroll/runs.py` (service), `backend/app/payroll/router.py`, `backend/app/payroll/schemas.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_payroll_runs.py`

**Interfaces:**
- Consumes `rules_for` (T3), `compute`, `gross_up`, `prorate`, `Item`, `Prior` (T4), `current_pay`, `items_for` (T5), `due_for`, `settle_after_approval` (T6).
- Routes (prefix `/api/payroll`):
  - `GET /runs` (`payroll.view`), `POST /runs` `{year, month, kind}` (`payroll.run`): regular → 409 `run_exists` if one exists; supplementary → 409 `regular_not_approved` unless the regular run of the month is approved/paid, sequence = max + 1, starts with no lines.
  - `GET /runs/{id}` with lines (+items), totals.
  - `POST /runs/{id}/refresh` (draft only; rebuilds regular lines from current data, keeps manual items and skips).
  - `POST /runs/{id}/lines` `{employee_id}` (supplementary: add an employee), `PATCH /lines/{id}` `{skipped}`, `POST /lines/{id}/items` `{kind, name, amount, taxable, reduces_taxable, relief_type}` (manual), `DELETE /line-items/{id}` (manual only), `PATCH /line-items/{id}` `{amount}` (loan/advance override for this month, ≤ balance).
  - `POST /runs/{id}/approve` (`payroll.approve`): 409 `net_negative` with `{employee_id}` detail if any line net < 0; freezes; writes totals; calls `settle_after_approval`. `POST /runs/{id}/reopen` (`payroll.approve`): only `approved` with no paid lines and no later supplementary run of the month; 409 `run_has_payments`.
- Line build (regular): employees with start_date ≤ last day of month and (end_date null or ≥ first day); `days_worked` from overlap; basic = `prorate(...)` of pay amount; net-basis: basic = `gross_up(agreed_net prorated, ...)`; items from recurring items + `due_for` loans (source `loan`/`advance`) + manual. Snapshot jsonb: name, number, KRA PIN, NSSF no, SHA no, ID no, pay_method + destination fields, grade name, disability flag, secondary flag, property name.
- Line storage: statutory results stored as `payroll_line_items` with kind `statutory` (codes `NSSF`, `SHIF`, `LEVY`, `PAYE`) and `employer` (`NSSF_ER`, `LEVY_ER`); `gross/taxable/paye/net` columns set. All recomputed whenever a line's items change (draft only).
- Supplementary `prior` = sums from the month's earlier approved runs for that employee.
- Every draft change → 409 `run_locked` once approved.
- `LineOut.low_net_warning: bool` = net < gross / 3 (Employment Act rule of thumb; warning only, shown in the UI, never blocks).

- [ ] **Step 1: Failing tests:** create regular run for 2026-11 with three employees (one joined 2026-11-16 → days_worked 15/30, basic prorated; one exited 2026-10-31 → absent) (**Review Focus 1**); line for 30,000 employee matches Task 4 test_30k figures; loan due appears as deduction; manual allowance recomputes PAYE; skip removes from totals; second regular → 409; approve → loan balances updated, cleared loans `cleared`; edits after approve → 409 `run_locked`; a line with deductions above gross → approve 409 `net_negative` (**Review Focus 2**); supplementary before approval → 409, after → seq 2, add employee + bonus item, PAYE equals combined-minus-prior (**Review Focus 5**); after a new statutory row is added for the same month, the approved run's figures and `statutory_rate_id` are unchanged (**Review Focus 3**); reopen refused once a line is paid (paid via Task 9 route — in this task set `paid_at` with the owner engine).
- [ ] **Step 2–4:** Run → FAIL; implement; run → PASS.
- [ ] **Step 5:** Commit `feat(payroll): monthly and supplementary payroll runs`.

### Task 8: Payslips — PDF, print-all, email

**Files:**
- Create: `backend/app/payroll/payslip_pdf.py`
- Modify: `backend/app/payroll/router.py`, `backend/app/jobs/email_outbox.py` (`_attachments` handles `payroll_line_id`), `backend/app/emailer.py` (`OutboxSender.send(..., payroll_line_id: int | None = None)`)
- Test: `backend/tests/test_payslips.py`

**Interfaces:**
- `render_payslip_pdf(data: dict) -> bytes`, `render_payslips_pdf(datas: list[dict], per_page: Literal[1, 2]) -> bytes`, `payslip_data(db, line_id) -> dict` (company profile + logo like `billing/pdf.py`; employee snapshot; earnings; deductions; statutory; employer contributions block; loan balances after this run; net; pay method). Filenames `Payslip-{EMP}-{YYYY-MM}.pdf`, `Payslips-{YYYY-MM}[-S{seq}].pdf`.
- Routes (`payroll.view`, approved/paid runs only else 409 `run_not_approved`): `GET /payroll/lines/{id}/payslip`, `GET /payroll/runs/{id}/payslips?per_page=1|2&pay_method=&property_id=`, `POST /payroll/runs/{id}/email-payslips` (`payroll.approve`) → queues one outbox row per line whose snapshot has an email, returns `{queued, skipped_no_email}`; the PDF is rendered at send time (like platform invoices).
- [ ] **Step 1: Failing tests:** PDF bytes start with `%PDF` and the extracted text (use the helper the billing tests use) contains employee name, `26,193.75`, `PAYE`; print-all with 3 lines and `per_page=2` has 2 pages; filter `pay_method=cash` includes only cash employees; draft run → 409; email queues N rows with `payroll_line_id`, `skipped_no_email` counts the rest; outbox delivery attaches `Payslip-…pdf`.
- [ ] **Step 2–4:** Run → FAIL; implement; run → PASS.
- [ ] **Step 5:** Commit `feat(payroll): payslip PDFs, print-all and email`.

### Task 9: Payment lists and mark paid

**Files:**
- Create: `backend/app/payroll/payments.py`
- Modify: `backend/app/payroll/router.py`
- Test: `backend/tests/test_payroll_payments.py`

**Interfaces:**
- `GET /api/payroll/runs/{id}/payment-list?method=mpesa|bank|cash&format=csv|xlsx|pdf` (`payroll.view`, approved/paid only). Columns, from the line snapshot and net:
  - mpesa: `Name, Phone, Amount` (phone `2547…`) — keep the column list in one constant `MPESA_COLUMNS` so the client's template can be swapped in later.
  - bank: `Name, Bank, Branch, Account number, Account name, Amount`.
  - cash: `No., Employee no., Name, Amount, Signature` (PDF intended for signing).
  Skipped lines and zero-net lines excluded. Reuse `exports/router.py` `_xlsx`/`_pdf` builders.
- `POST /api/payroll/runs/{id}/mark-paid` `{method?: str, line_ids?: int[], reference?: str}` (`payroll.approve`): sets `paid_at/paid_by/payment_ref` on unpaid lines; run → `paid` when every non-skipped line is paid. Audited.
- [ ] **Step 1: Failing tests:** csv for mpesa contains only mpesa employees with correct net; xlsx opens with openpyxl and sums correctly; mark-paid by method marks only those lines; when all paid run status `paid`; draft run → 409.
- [ ] **Step 2–4:** Run → FAIL; implement; run → PASS.
- [ ] **Step 5:** Commit `feat(payroll): payment lists by method and mark paid`.

### Task 10: Employee import with opening balances, and payroll reports

**Files:**
- Create: `backend/app/hr/imports.py`, `backend/app/payroll/reports.py`
- Modify: `backend/app/hr/router.py`, `backend/app/payroll/router.py`
- Test: `backend/tests/test_hr_import.py`, `backend/tests/test_payroll_reports.py`

**Interfaces:**
- Import (`hr.manage` + `payroll.run`): `GET /api/hr/import/template` (CSV), `POST /api/hr/import/preview` (CSV/XLSX upload, reuse `imports/service.parse`), `POST /api/hr/import/{id}/commit`. Template columns: `Full name, ID number, KRA PIN, NSSF number, SHA number, Phone, Email, Job title, Department, Property, Employment type, Start date, Pay method, M-Pesa number, Bank, Branch, Account number, Account name, Pay basis, Amount, Grade, Disabled, Disability cert no, Secondary employment, YTD year, YTD gross, YTD taxable, YTD PAYE, YTD NSSF, YTD SHIF, YTD levy, Loan principal, Loan instalment, Loan recovered, Advance outstanding`. Preview stores the parsed rows with per-row errors in `employee_imports` (Task 1; same shape and status flow as `portfolio_imports`, see `app/imports/router.py`) and returns them; commit is all-or-nothing (409 `import_has_errors` if any row has errors) and creates employees, a pay history row effective the first of the later of the start month and the current month, opening YTD, loan (`opening_recovered`) and advance rows, recording `created_ids`. No rollback in stage 1.
- Reports (`payroll.view`): `GET /api/payroll/reports/summary?year=` (per month: headcount, gross, each statutory, employer contributions, net), `GET /api/payroll/reports/by-property?year=&month=`, `GET /api/payroll/reports/loans` (open balances). Each also as PDF (`?format=pdf`) via `reports/pdf.py` helpers.
- [ ] **Step 1: Failing tests:** template header equals the list above; preview flags bad PIN and unknown property per row; commit creates employees with numbers, opening YTD and loan balance (`balance` = principal − recovered); summary after one approved run equals the run totals; by-property groups unassigned staff under "Head office".
- [ ] **Step 2–4:** Run → FAIL; implement; run → PASS.
- [ ] **Step 5:** Commit `feat(hr): employee import with opening balances; payroll reports`.

### Task 11: Frontend — plumbing, nav, Employees

**Files:**
- Modify: `frontend/src/api/types.ts` (types for all Task 2–10 payloads; `PermissionKey` + 5 keys; `CompanyOut.hr_enabled`), `frontend/src/layout/BackOfficeShell.tsx` (RailGroup "HR & Payroll": Employees `/hr/employees` perm `hr.view`, Payroll `/payroll` perm `payroll.view`; shown only when active company `hr_enabled`), `frontend/src/App.tsx` (routes, `RequirePerm`), `SHELL_PREFIXES` += `/hr`, `/payroll`
- Create: `frontend/src/pages/hr/EmployeesPage.tsx`, `EmployeeDetailPage.tsx` (tabs: Details, Pay, Items, Loans), `EmployeeFormModal.tsx`, `hrQueries.ts`, tests `EmployeesPage.test.tsx`, `EmployeeDetailPage.test.tsx`
- **Interfaces:** consumes the routes of Tasks 5–6. Produces `hrQueries.ts` query keys `['hr','employees',filters]`, `['hr','employee',id]`, used by Task 12.
- [ ] **Step 1: Failing tests:** list renders numbered rows with Number, Name, Job title, Property, Pay method, Status (and Basic only when `can('payroll.view')`); nav group hidden when `hr_enabled` false; "Add employee" submits after confirm; detail Pay tab hidden without `payroll.view`; Loans tab shows balance.
- [ ] **Step 2–4:** `npm test -- --run src/pages/hr` → FAIL; implement (follow `pages/tenants/TenantDetailPage.tsx` layout: `tenms-dense`, `PageHeader lead`, `.tenms-meta`); → PASS.
- [ ] **Step 5:** Commit `feat(hr): employees screens`.

### Task 12: Frontend — Payroll screens

**Files:**
- Create: `frontend/src/pages/payroll/PayrollRunsPage.tsx`, `PayrollRunPage.tsx` (tabs: Lines, Payslips, Payments), `LineItemsModal.tsx`, `payrollQueries.ts`, tests alongside.
- **Interfaces:** consumes Tasks 7–9 routes; payslip and print-all PDFs through `PdfPreviewModal`; payment lists through `apiBlob`.
- [ ] **Step 1: Failing tests:** runs list shows month, kind, status, headcount, net total; "New payroll" for a month; run page lines table columns: #, Employee, Days, Basic, Gross, NSSF, SHIF, Levy, PAYE, Deductions, Net (no KSh); editing a line's items opens the modal and refetches; Approve asks to confirm and shows `net_negative` error naming the employee; Payslips tab "Print all" opens preview with per-page and pay-method choices; "Email payslips" shows `queued`/`skipped_no_email`; Payments tab per-method download buttons and "Mark paid" per method.
- [ ] **Step 2–4:** → FAIL; implement; → PASS.
- [ ] **Step 5:** Commit `feat(payroll): payroll run screens`.

### Task 13: Frontend — Salary scale, HR import, platform rates and switch, reports

**Files:**
- Create: `frontend/src/pages/settings/SalaryScaleTab.tsx` (rendered as a tab on the Company settings page when HR is on), `frontend/src/pages/hr/EmployeeImportPage.tsx` (a tab on Employees page, mirroring `settings/ImportPage.tsx`), `frontend/src/pages/platform/StatutoryRatesPage.tsx` (route `/platform/statutory`, nav item "Statutory rates"), tests alongside.
- Modify: `frontend/src/pages/platform/CompaniesPage.tsx` (HR on/off switch per company with confirm), `frontend/src/pages/reports/*` (three payroll reports listed only with `payroll.view` and HR on, each with PDF preview).
- [ ] **Step 1: Failing tests:** grade add/edit/delete with confirm; statutory page lists rows, add row form validates open last band, edit disabled with "in use" when the API returns 409; companies page switch calls `/platform/companies/{id}/hr`; reports list shows payroll reports only when allowed.
- [ ] **Step 2–4:** → FAIL; implement; → PASS.
- [ ] **Step 5:** Commit `feat(hr): salary scale, import, statutory rates and payroll reports screens`.

### Task 14: Whole-stage verification

- [ ] **Step 1:** `cd backend; .venv/Scripts/python -m pytest -q` → all pass.
- [ ] **Step 2:** `cd frontend; npm test -- --run; npm run build` → pass, no type errors.
- [ ] **Step 3:** Seed demo: extend `backend/seed_demo.py` to switch HR on for Kilima Homes and add 4 employees (one per pay method, one disabled, one with a loan). Run it against the dev DB.
- [ ] **Step 4:** Run the app (uvicorn + vite, see memory gotchas), as the demo admin: create the current month's payroll, approve, open a payslip preview, print all (2 per page), download each payment list, mark M-Pesa paid. Screenshot the run page and a payslip into `docs/screenshots/`.
- [ ] **Step 5:** Commit `chore(hr): demo seed and screenshots for HR & payroll stage 1`.
