# HR stage 2: statutory returns and P9 — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** For a month with approved payroll, give the company upload files for KRA PAYE, Housing Levy, NSSF and SHIF plus a summary of what is due; for a year, give P9s as PDF and by email.

**Architecture:** Nothing about a return is stored. One function, `month_figures`, sums a month's approved payroll lines per employee; each return is a small pure module mapping those rows to file rows; the P9 reuses `month_figures` twelve times. Two new tabs on the Payroll page call a handful of new routes under `/api/payroll`.

**Tech Stack:** FastAPI, SQLAlchemy 2, Alembic (raw SQL migrations), openpyxl, reportlab via `app/reports/pdf.py`, React + Mantine + TanStack Query, Vitest, pytest.

**Spec:** `docs/superpowers/specs/2026-12-23-hr-stage-2-returns-p9-design.md` (approved 2026-12-23). Parent: `docs/superpowers/specs/2026-12-21-hr-payroll-design.md`.

## Global Constraints

- Money is `Decimal`, never float; round half-up to the cent with the calculator's helpers (`app/payroll/calc.py`).
- Every money figure comes from approved or paid runs' lines (`PayrollRun.status in ("approved", "paid")`), all kinds, `PayrollLine.skipped` false. Drafts never count.
- Basic pay = line items with `source == "basic"`. Statutory base = basic + items with `kind == "earning"` and `taxable`. `line.gross` is not the base.
- Statutory item codes on a line: `NSSF`, `SHIF`, `LEVY` (kind `statutory`), `NSSF_ER`, `LEVY_ER` (kind `employer`); reliefs are in `line.snapshot["reliefs"]` as `{"personal", "insurance"}` money strings.
- All new routes sit on the existing `router` in `app/payroll/router.py` (HR switch via `require_hr`): read routes use `PayView`, the email route `PayApprove`.
- Errors are `DomainError(status, code)`; every new code gets a sentence in `frontend/src/pages/auth/errors.ts`.
- New company-scoped columns need no new RLS policy (existing tables). No new tables.
- UI: tabs not pages, compact numbered tables, one fact per column, no "KSh" in cells, confirm before writes (owner preference).
- CSV for KRA: no header row, `\r\n` line ends, UTF-8 without BOM, amounts as plain `1234.50` (no thousands separator), blanks as empty fields.
- Layout status: NSSF and Housing Levy `confirmed = True`; PAYE, PAYE (disabled) and SHIF `confirmed = False`.
- Machine: run pytest in the foreground in batches (low memory); never `python - <<EOF`; Git Bash may be broken, PowerShell works; do not start dev servers with `--reload`.
- Commit after each task on `feat/hr-stage-2`. Never push, merge or deploy.

## Review Focus

1. An employee paid in a regular run and a supplementary run of the same month appears once per file, with summed figures. Test in Task 1.
2. An employee with pay but no KRA PIN / NSSF number / ID number is missing from the file but still counted in `employees` and `amount_due`, with a warning carrying their amount. Tests in Tasks 2 and 3.
3. A disability-exempt employee whose certificate expired is on sheet B, not sheet C. Test in Task 3.
4. A low earner whose PAYE was floored to zero shows the true band tax under "Tax charged", not PAYE plus reliefs. Test in Task 4.
5. A text cell starting with `=`, `+`, `-` or `@` (a name typed that way) must not become a formula in the NSSF/SHIF workbook or the CSVs. Test in Task 2.

---

### Task 1: Month figures and company statutory numbers

**Files:**
- Create: `backend/alembic/versions/0032_statutory_numbers_p9_email.py`
- Create: `backend/app/payroll/returns/__init__.py`, `backend/app/payroll/returns/figures.py`
- Modify: `backend/app/models/company.py`, `backend/app/models/email.py`, `backend/app/company/router.py` and its schemas
- Test: `backend/tests/test_returns_figures.py`, additions to `backend/tests/test_company_properties.py`

**Interfaces — Produces:**
```python
# app/payroll/returns/figures.py
@dataclass(frozen=True)
class EmployeeMonth:
    employee_id: int
    number: str | None; full_name: str; kra_pin: str | None; id_number: str | None
    nssf_number: str | None; sha_number: str | None
    disability_exempt: bool; secondary_employment: bool
    basic: Decimal; base: Decimal          # base = basic + taxable earnings
    gross: Decimal; taxable: Decimal; paye: Decimal
    nssf: Decimal; shif: Decimal; levy: Decimal
    employer_nssf: Decimal; employer_levy: Decimal
    pension: Decimal                        # deductions with reduces_taxable
    personal_relief: Decimal; insurance_relief: Decimal

@dataclass(frozen=True)
class MonthFigures:
    year: int; month: int
    rows: tuple[EmployeeMonth, ...]         # ordered by employee number
    last_approved_at: datetime | None
    has_draft: bool
    rate_id: int | None                     # statutory_rate_id of the month's regular run

def month_figures(db: Session, year: int, month: int) -> MonthFigures | None  # None: no approved run
```
Identity fields come from the snapshot of the employee's line in the highest-`sequence` approved run that has them.

- [ ] **Step 1: migration 0032** — `companies` gets `kra_pin`, `nssf_employer_number`, `sha_employer_code` (text, null); `email_outbox` gets `p9_employee_id bigint null`, `p9_year smallint null` with a CHECK that both are null or both set. Downgrade drops them. Add the model fields.
- [ ] **Step 2: failing tests** in `test_returns_figures.py` using `hr_helpers`: `test_none_without_approved_run`; `test_sums_regular_and_supplementary_once_per_employee` (one row, figures equal the sum of both lines); `test_base_excludes_non_taxable_earnings` (a non-taxable 2,000 mileage item: `gross - base == 2000`); `test_skipped_line_and_draft_run_ignored_and_has_draft_true`; `test_identity_from_latest_approved_run`.
- [ ] **Step 3: implement `month_figures`**; run the tests.
- [ ] **Step 4: company settings.** `CompanySettingsIn`/`Out` gain the three fields; in `PUT /api/company` they keep the stored value when omitted from the body (use `model_fields_set`, like the format and late-penalty fields); `kra_pin` is upper-cased and must match `^[A-Z]\d{9}[A-Z]$`, else 422 `invalid_kra_pin`; empty string stores null. Tests: `test_statutory_numbers_saved_and_returned`, `test_statutory_numbers_kept_when_omitted`, `test_invalid_kra_pin_rejected`.
- [ ] **Step 5:** run `tests/test_returns_figures.py tests/test_company_properties.py tests/test_hr_schema.py`; commit `feat(hr): month figures for returns, company statutory numbers`.

### Task 2: Confirmed returns (NSSF, Housing Levy), overview and file routes

**Files:**
- Create: `backend/app/payroll/returns/common.py`, `nssf.py`, `housing_levy.py`, `service.py`
- Modify: `backend/app/payroll/router.py`, `frontend/src/pages/auth/errors.ts`
- Test: `backend/tests/test_returns_files.py`

**Interfaces — Consumes:** `month_figures`, `EmployeeMonth`. **Produces:**
```python
# common.py
@dataclass(frozen=True)
class Warning: return_key: str; employee_id: int; employee_number: str | None; name: str; code: str; amount: Decimal | None
@dataclass(frozen=True)
class Built: columns: tuple[str, ...]; rows: list[list]; warnings: list[Warning]; employees: int; amount_due: Decimal
def safe_text(v: str | None) -> str      # strips; prefixes ' when the first char is = + - @
def csv_bytes(rows) -> bytes             # no header, \r\n, plain decimals
def xlsx_bytes(columns, rows, text_cols: int) -> bytes   # openpyxl, one sheet, header + data, first text_cols columns as text cells, no styling
# each return module
KEY: str; LABEL: str; CONFIRMED: bool; EXT: str; COLUMNS: tuple[str, ...]
def build(fig: MonthFigures) -> Built
def render(built: Built) -> bytes
# service.py
RETURNS: dict[str, module]               # ordered: paye, paye_disabled, housing_levy, nssf, shif (Task 3 adds the others)
def overview(db, company: Company, year, month) -> dict   # shape of GET /returns
def due_date(year, month) -> date        # the 9th of the following month
def filename(company_name, key, year, month, ext) -> str  # pdf.safe_name based
```
- NSSF `COLUMNS = ("PAYROLL NUMBER","SURNAME","OTHER NAMES","ID NO","KRA PIN","NSSF NO","GROSS PAY","VOLUNTARY")`, xlsx, `text_cols=6`. Surname = last word of the name, other names = the rest (one word: both). Text cells keep only letters, digits and spaces. `GROSS PAY` = `base`, `VOLUNTARY` = 0. Row only if `base > 0`. No NSSF number: left out, warning `nssf_number_missing` with amount `nssf + employer_nssf`. Length not 9–10: kept, warning `nssf_number_length`. `amount_due` = sum of `nssf + employer_nssf` over everyone with `base > 0`.
- Housing Levy: CSV columns ID number, name, KRA PIN, `base`, `basic`. No KRA PIN: left out, warning `kra_pin_missing` with amount `levy + employer_levy`. `amount_due` = sum of `levy + employer_levy`.

**Routes** (declare `/returns/summary` in Task 3 before `/returns/{key}/file`):
- `GET /returns?year&month` → `{year, month, due_date, last_approved_at, has_draft, returns: [{key, label, confirmed, employees, amount_due, file_ext, rows_in_file}], warnings: [{return, employee_id, employee_number, name, code, amount}], company_numbers_missing: ["kra_pin", ...]}`; 404 `no_approved_payroll`.
- `GET /returns/{key}/file?year&month` → attachment with `filename(...)`; unknown key 404 `unknown_return`; no rows 404 `nothing_to_file`; audits `payroll.return.downloaded` with `{year, month, key}`.

- [ ] **Step 1: failing tests** — `test_nssf_header_is_the_official_template` (first row equals `COLUMNS` exactly; reopen with openpyxl); `test_nssf_cells_a_to_f_are_text_and_gross_is_number`; `test_nssf_name_split_and_special_characters` ("Mary-Anne O'Kello" → surname `OKello`, other names `MaryAnne`); `test_nssf_missing_number_left_out_but_counted`; `test_housing_levy_csv_has_no_header_and_five_columns`; `test_housing_levy_no_pin_left_out_with_amount`; `test_formula_looking_name_is_neutralised` (name `=SUM(A1)` in both files); `test_overview_shape_and_due_date` (December 2026 → 2027-01-09); `test_no_approved_payroll_404`; `test_nothing_to_file_404`; `test_download_is_audited`; `test_needs_payroll_view`; `test_other_company_sees_nothing`.
- [ ] **Step 2: implement**; run; add error sentences for `no_approved_payroll`, `nothing_to_file`, `unknown_return`.
- [ ] **Step 3:** commit `feat(hr): NSSF and Housing Levy return files`.

### Task 3: Unconfirmed returns (PAYE, SHIF) and the summary PDF

**Files:**
- Create: `backend/app/payroll/returns/paye.py`, `shif.py`, `summary_pdf.py`
- Modify: `backend/app/payroll/returns/service.py`, `backend/app/payroll/router.py`
- Test: `backend/tests/test_returns_paye_shif.py`

**PAYE layout** — one ordered list of `(heading, source)` in `paye.py`; `source` is an `EmployeeMonth` attribute name, a callable, a fixed value, or `None` (blank: the workbook computes it). The module docstring says: columns 1–6 confirmed from KRA's PAYE guide (22 Dec 2023); the rest is the best-known post-2024 layout, unconfirmed.

Sheet B (`paye`, everyone not `disability_exempt`), 38 columns in this order:
`PIN of Employee`=kra_pin · `Name of Employee`=full_name · `Residential Status`="Resident" · `Type of Employee`="Primary Employee" / "Secondary Employee" · `Basic Salary`=basic · `Housing Allowance`=0 · `Transport Allowance`=0 · `Leave Pay`=0 · `Over Time Allowance`=0 · `Director's Fee`=0 · `Lump Sum Payment if any`=0 · `Other Allowance`=base − basic · `Total Cash Pay`=blank · `Value of Car Benefit`=blank · `Other Non Cash Benefits`=0 · `Total Non Cash Pay`=blank · `Global Income`=blank · `Type of Housing`="Benefit not given" · `Rent of House/Market Value`=blank · `Computed Rent of House`=blank · `Rent Recovered from Employee`=blank · `Net Value of Housing`=blank · `Total Gross Pay`=blank · `30% of Cash Pay`=blank · `Actual Contribution`=nssf + pension · `Permissible Limit`=blank · `Mortgage Interest`=0 · `Affordable Housing Levy`=levy · `Social Health Insurance Fund`=shif · `Post Retirement Medical Fund`=0 · `Deposit on Home Ownership Saving Plan`=0 · `Amount of Benefit`=blank · `Taxable Pay`=blank · `Tax Payable`=blank · `Monthly Personal Relief`=personal_relief · `Amount of Insurance Relief`=insurance_relief · `PAYE Tax`=blank · `Self Assessed PAYE Tax`=paye.

Sheet C (`paye_disabled`, `disability_exempt` true): the same list with `Exemption Certificate No` inserted after `Type of Employee`, read from `Employee.disability_cert_number` today.

- Row when `base > 0` (zero PAYE still gets a row). No KRA PIN: left out, warning `kra_pin_missing` with amount `paye`. Sheet C with no certificate number: kept, warning `disability_cert_missing`. `amount_due` = sum of `paye` (each sheet its own).
- SHIF: xlsx, `COLUMNS = ("PAYROLL NUMBER","FIRSTNAME","LASTNAME","IDENTITY TYPE","ID NO","KRA PIN","SHA NO","CONTRIBUTION AMOUNT","PHONE")`, `text_cols=7`, then amount as number, phone as text. First name = first word, last name = the rest (one word: both). Identity type "National ID". Phone from `Employee.phone` today. No ID number: left out, warning `id_number_missing` with amount `shif`; no SHA number: kept, warning `sha_number_missing`. `amount_due` = sum of `shif`.
- `overview` adds a warning `draft_run_not_included` (no employee) when `has_draft`.

**Summary PDF** — `GET /returns/summary?year&month` (`PayView`), declared before `/returns/{key}/file`; audited as a download with key `summary`. Built with `pdf.Report`: subtitle lines for the month, the three company numbers ("not set" when null), "Payroll last approved on …", "Due by 9 <Month> <Year>. If the 9th falls on a weekend or public holiday, pay earlier."; a table Return / Employees / Employee share / Employer share / Amount due with a bold total (PAYE's two sheets as one row; Housing Levy and NSSF show both shares; SHIF employee only); a warnings table (Return, Employee, Issue, Amount); a closing line "Layouts not yet confirmed against an official template: KRA PAYE, SHIF."

- [ ] **Step 1: failing tests** — `test_paye_sheet_b_has_38_columns_in_order` (assert the headings tuple literally); `test_paye_first_six_values`; `test_paye_blank_columns_are_empty_fields`; `test_expired_certificate_goes_to_sheet_b`; `test_disabled_employee_on_sheet_c_with_certificate_number`; `test_zero_paye_employee_still_has_a_row`; `test_paye_no_pin_left_out_with_paye_amount`; `test_secondary_employee_type`; `test_shif_header_and_missing_id_left_out`; `test_overview_marks_paye_and_shif_unconfirmed`; `test_draft_supplementary_warns`; `test_summary_pdf_downloads_and_totals_match_overview` (assert `%PDF` and that the service's summary totals equal the overview's `amount_due` sum).
- [ ] **Step 2: implement**; run this file and `tests/test_returns_files.py`.
- [ ] **Step 3:** commit `feat(hr): PAYE and SHIF return files, monthly returns summary`.

### Task 4: P9

**Files:**
- Create: `backend/app/payroll/p9.py`, `backend/app/payroll/p9_pdf.py`
- Modify: `backend/app/payroll/router.py`, `backend/app/jobs/email_outbox.py`, `backend/app/emailer.py` (the sender's `send` accepts `p9_employee_id`, `p9_year`), `backend/app/payroll/calc.py` (expose `band_tax(base, rules)` as a public name for `_band_tax`), `frontend/src/pages/auth/errors.ts`
- Test: `backend/tests/test_p9.py`

**Interfaces — Produces:**
```python
@dataclass(frozen=True)
class P9Row:
    label: str                      # "Brought forward", "January" … "December"
    basic: Decimal | None; gross: Decimal | None
    pension: Decimal | None; pension_limit: Decimal | None
    levy: Decimal | None; shif: Decimal | None; nssf: Decimal | None
    deductions: Decimal | None      # pension allowed (min of actual and limit) + levy + shif + nssf
    chargeable: Decimal | None; tax_charged: Decimal | None
    personal_relief: Decimal | None; insurance_relief: Decimal | None; paye: Decimal | None
@dataclass(frozen=True)
class P9: employee_id: int; number: str | None; name: str; kra_pin: str | None; year: int; rows: tuple[P9Row, ...]; totals: P9Row
def p9_list(db, year) -> list[dict]          # {employee_id, number, name, gross, chargeable, paye}, by number
def p9_for(db, employee_id, year) -> P9      # DomainError(404, "no_p9") when no approved pay and no opening row
def p9_attachment(db, employee_id, year, company_id) -> tuple[str, bytes] | None
```
- Chargeable pay for a month = summed `taxable`, less the rates' `disability_exemption` for a disability-exempt employee, not below zero. Tax charged = `band_tax(chargeable, rules)` rounded to the cent, or `chargeable × top band rate` for secondary employment; rules are the month's `rate_id` row (via `app/payroll/rules.py`). `pension_limit` = that row's `pension_cap`.
- Months with no pay: zeros. "Brought forward" row only when an `EmployeeOpeningYtd` row exists for the year; it fills gross, chargeable (`taxable`), pension, levy, shif, nssf, insurance relief and paye, the rest `None` (printed blank). Totals add what is not `None`.
- Columns printed, in order: Month · Basic salary · Benefits non-cash (0) · Value of quarters (0) · Total gross pay · Pension actual · Pension limit · Housing Levy · SHIF · NSSF · Owner-occupied interest (0) · Total deductions · Chargeable pay · Tax charged · Personal relief · Insurance relief · PAYE tax. A4 landscape, one employee per page; header employer name + KRA PIN, employee name, PIN, number, year; footer note "This card records pay and tax deducted in the year. Keep it for your own tax return."

**Routes:** `GET /p9?year` (list); `GET /p9/all?year` (one PDF, 404 `no_p9` when empty) declared before `GET /p9/{employee_id}?year`; `POST /p9/email?year&resend=false` (`PayApprove`) → `{queued, skipped, skipped_no_email, sending_later}` like `email_payslips` (same `SEND_NOW`, address from `Employee.email`), skipping an employee who already has a non-failed outbox row for `(p9_employee_id, p9_year)` unless `resend`; audited `payroll.p9.emailed`; downloads audited `payroll.p9.downloaded`. File names `P9-{year}-{number}.pdf`, `P9-{year}-all.pdf`.

**Outbox job:** `_attachments` gains a branch for `p9_employee_id` using `p9_attachment`; when it returns `None` the row fails with `last_error = "p9_unavailable"`, mirroring the payslip branch.

- [ ] **Step 1: failing tests** — `test_twelve_month_rows_and_totals`; `test_tax_charged_is_band_tax_for_low_earner` (basic 20,000: PAYE 0 on the line, tax charged equals the band tax, not personal relief); `test_disabled_chargeable_is_after_exemption`; `test_supplementary_run_adds_into_its_month`; `test_brought_forward_row_and_blank_cells`; `test_leaver_still_has_p9`; `test_no_p9_404`; `test_list_sorted_by_number`; `test_all_route_not_swallowed_by_employee_route`; `test_pdf_single_and_all` (`%PDF`); `test_email_queues_once_and_resend`; `test_email_skips_missing_address`; `test_outbox_attaches_p9` and `test_outbox_p9_unavailable_fails_row`; `test_email_needs_payroll_approve`.
- [ ] **Step 2: implement**; run `tests/test_p9.py tests/test_payslips.py tests/test_payroll_calc.py`.
- [ ] **Step 3:** commit `feat(hr): P9 tax deduction cards, PDF and email`.

### Task 5: Returns tab and company statutory numbers (frontend)

**Files:**
- Create: `frontend/src/pages/payroll/ReturnsTab.tsx` (+ `.test.tsx`), `frontend/src/pages/payroll/returns.ts` (queries, download helper reuse)
- Modify: `frontend/src/pages/payroll/PayrollRunsPage.tsx` (tabs `runs` | `returns` | `p9`, kept in `?tab=`; the P9 panel renders a placeholder component file `P9Tab.tsx` that Task 6 fills), `frontend/src/pages/settings/CompanySettingsPage.tsx`, `frontend/src/api/types.ts`, `frontend/src/pages/auth/errors.ts`
- Test: also extend `PayrollRunsPage.test.tsx` and the company settings test

**Behaviour:**
- Returns tab: month picker defaulting to the latest month among approved/paid runs from the runs list (none: an empty state "Approve a payroll to see its returns"). Above the table: "Due by 9 January 2027" and "Payroll last approved on …". Numbered table: Return · Employees · Amount due · Layout · download icon button. Layout cell is empty when confirmed, else a small "Unconfirmed" badge with tooltip "Check this file against your template before filing". Download disabled with a tooltip when `rows_in_file` is 0. "Download summary" button. A warnings list grouped by return, each line naming the employee as a link to `/hr/employees/{id}` and showing the amount to add by hand where there is one. An alert listing missing company numbers with a link to Company settings.
- Reuse the app's existing authenticated download helper (as the payment-list and report downloads do); show `friendlyError` on failure.
- Company settings: a "Statutory numbers" group (KRA PIN, NSSF employer number, SHA employer code), rendered only when the company has HR on; `invalid_kra_pin` shown on the field.

- [ ] **Step 1: failing tests** — `shows the returns of the latest approved month`; `marks PAYE and SHIF unconfirmed`; `disables download when nothing is in the file`; `lists a warning with the employee link and amount`; `shows the missing company numbers alert`; `empty state without approved payroll`; `keeps the tab in the URL`; settings: `saves statutory numbers`, `hides the group when HR is off`.
- [ ] **Step 2: implement**; run `npx vitest run src/pages/payroll src/pages/settings` and `npx tsc -b`.
- [ ] **Step 3:** commit `feat(hr): Returns tab and company statutory numbers`.

### Task 6: P9 tab (frontend)

**Files:**
- Modify: `frontend/src/pages/payroll/P9Tab.tsx` (+ create `.test.tsx`), `frontend/src/pages/payroll/returns.ts`, `frontend/src/api/types.ts`

**Behaviour:** year picker (default: the current year, or the latest year with approved runs); numbered table Employee no. · Name · Gross · Chargeable pay · PAYE · download icon; "Download all"; "Email P9s" visible only with `payroll.approve`, behind a confirm dialog, then a notification "Queued N, skipped M already sent, K without an email address"; empty state when the list is empty.

- [ ] **Step 1: failing tests** — `lists employees with year totals`; `email asks for confirmation then reports the counts`; `hides Email P9s without payroll.approve`; `empty state`.
- [ ] **Step 2: implement**; run `npx vitest run src/pages/payroll` and `npx tsc -b`.
- [ ] **Step 3:** commit `feat(hr): P9 tab`.

### Task 7: Demo data, full suites, walkthrough

**Files:** `backend/scripts/seed_demo.py` (give the demo HR company the three statutory numbers; idempotent), `docs/screenshots/hr-06-returns.png`, `hr-07-p9.png`

- [ ] **Step 1:** seed change; run the seed twice and confirm the second run changes nothing.
- [ ] **Step 2:** full backend suite in three foreground batches and the full frontend suite, `tsc -b`, production build. Record the counts.
- [ ] **Step 3:** signed-in walkthrough on the local app with the demo logins from `backend/.env` (never print them): open Returns for the latest approved month, download every file and the summary, open the NSSF and SHIF workbooks with openpyxl and the CSVs as text and check row counts and totals against the overview; open P9, download one and all. Take the two screenshots. Stop the servers you started, by process id.
- [ ] **Step 4:** commit `chore(hr): demo statutory numbers and stage 2 screenshots`.
