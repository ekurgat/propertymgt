# Expenses, Profit & Loss and Cashflow — design

Date: 2026-12-22. Status: approved by the owner 2026-12-22.

## Intent
Companies using TenMS own the buildings they run. They already bill and collect rent in TenMS but
have nowhere to record what they spend, so they cannot see whether a property makes money. This
adds expense capture and two management reports built from data TenMS already holds plus those
expenses.

## Goals
- Record costs the company incurs, from the Maintenance area, optionally against a maintenance
  request and a property.
- Profit and loss report: income billed less costs, for a period, per property or whole company.
- Cashflow statement: money received and paid out in a period.

## Non-goals
- Supplier accounts, part-payment of a bill, a "what we owe" ageing list (option 2, later).
- Double-entry ledger, chart of accounts, balance sheet, VAT or tax returns (option 3, rejected).
- Landlord/owner statements and commission (the company owns its buildings).
- Budgets, approvals of expenses, recurring expenses.

## Anti-goals
- A profit figure that includes tenants' deposits or money merely collected in advance as income.
- Staff costs counted twice (once from payroll, again as a typed expense).
- Reports that silently disagree with the existing Collections, Deposits and Payroll reports.

## Constraints
- Same stack and patterns as the rest of TenMS: company-scoped table with RLS + the RESTRICTIVE
  staff-only policy (as migration 0027), raw-SQL reversible Alembic migration, `require_perm`,
  audit log on every write, confirm before every write in the UI, DataTable with numbered rows,
  money as 2-decimal strings, no "KSh" in cells, tabs rather than new pages.
- Files go through `app/storage.py` (DB storage in production; Vercel caps a request at 4.5 MB).
- Reports follow `app/reports` (JSON + PDF + Excel through the existing `_out`/`pdf` helpers, the
  period and property filters of the existing report tabs).
- Money is exact (Decimal); no floats.

## Approaches considered
1. **Simple expense records (chosen by the owner 2026-12-22).** One row per expense with a paid /
   not-yet-paid state. Both reports are derived, nothing is posted. Cheap to build and to use;
   gives up supplier accounts and part-payments.
2. Supplier bills and payments. Adds suppliers, instalments, payables. More typing for staff;
   only worth it with many unpaid bills. Can be layered on option 1 later.
3. Full accounting ledger. Gives a balance sheet but turns TenMS into an accounting package.

## Expenses
New table `expenses` (company-scoped):
- `expense_date` (date incurred), `category`, `description`, `amount` (> 0), `property_id`
  (nullable = whole company), `unit_id` (nullable, must belong to the property),
  `maintenance_request_id` (nullable; when set, property/unit default from the request),
  `payee` (free text), `status` `paid` | `unpaid`, `paid_on` (date, required when paid, not in
  the future; may be before or after `expense_date`), `pay_method` `cash` | `mpesa` | `bank` | `other`
  (when paid), `reference` (free text), `receipt_key` (optional file: PDF or image), `voided_at` +
  `void_reason`, `created_by`.
- Categories (fixed list, labels in the UI): `repairs`, `supplies`, `utilities` (water, power,
  internet the company pays), `security`, `cleaning`, `garbage`, `insurance`, `rates_licences`,
  `professional_fees`, `transport`, `office`, `bank_charges`, `other`, and one special category
  `statutory_remittance` (PAYE, NSSF, SHIF, Housing Levy paid over to the authorities).
- `statutory_remittance` is **cash only**: it appears in the cashflow but never in the profit and
  loss, because those amounts are already inside payroll cost. The form says so when it is picked.
  There is deliberately no "salaries" category: staff pay comes from payroll. When the company
  has HR switched off there is an extra category `staff_costs` so wages can still be recorded;
  it is hidden from the form when HR is on. Existing `staff_costs` expenses stay in the reports
  as history if HR is switched on later; the P&L shows a warning for any month that has both
  them and a payroll. (My call.)
- An expense linked to a request may still have its property or unit changed. `paid_on` exists
  only while the expense is paid.
- Editing: any field while the expense is not voided. No hard delete: **Void** with a reason
  removes it from both reports and keeps it in the list under a "Voided" filter. (My call —
  matches invoices.)
- Mark paid: an unpaid expense gets `paid_on`, `pay_method`, `reference` in one small dialog.

### Screens
- Maintenance page gets an **Expenses** tab beside the requests list: filters (period, property,
  category, paid / unpaid / voided), table (#, Date, Category, Description, Property, Payee,
  Amount, Status, Paid on), totals row, Download menu, **Add expense**.
- A maintenance request's detail gets a small "Costs" section listing its expenses with a total
  and **Add expense** (property, unit and request prefilled).
- Add / edit dialog: the fields above; receipt upload optional (PDF, JPG, PNG, max 4 MB); view a
  receipt in the existing preview modal.

### Permissions
Two new keys in the catalogue, group "Maintenance": `expenses.view` (see the tab and costs) and
`expenses.manage` (add, edit, mark paid, void). The Maintenance page opens for a user with either
`maintenance.view` or `expenses.view`, each tab showing only with its own permission. Admins hold both; not in the default Staff role.
Both reports use the existing `reports.view`. On a statement filtered to one property the staff
lines (P&L staff costs; cashflow net pay and staff loans) could show one person's pay, so there
they appear only for a user with `payroll.view`; without it they are left out (totals add up to
the lines shown) and the note "Staff costs are not shown for a single property without payroll
access." is added. Whole-company statements are unchanged. (Changed 2026-12-22 after the final
review.)

## Profit and loss
Period = from/to dates (default: current month; presets this month, last month, this quarter,
this year). Filter: all properties or one. Accrual basis.

**Income** — what was billed for the period, on the same basis as the Collections report's
"billed", grouped by category, property through tenancy → unit → property:
- Rent; Water; Power; Internet; Service charge; Garbage; Late penalties; Damages and move-out
  charges; Other income.
- Invoices: lines of issued (open or closed) invoices, counted in the month the invoice is
  **for** (its `period`), not the day it was issued — the December run issued on 27 Nov is
  December income. Deposit lines are left out. For a period that is not whole months, an
  invoice counts when its period (the 1st of its month) falls within from..to.
- Late penalties: those not waived, in the month of their charge entry.
- Any other `charge` / `adjustment` ledger row not tied to an invoice: by its date, except
  `deposit`, `deposit_applied` and `payment_reversal`. Payments, refunds, imported deposits and
  opening balances are never income.
- Category values in the code: invoice lines use rent, water, power, internet, service_charge,
  garbage, deposit, damages, other (`billing/schemas.py`); move-out charges are lines of the
  final invoice (damages or other). Negative damages/other lines (credits, discounts) count as
  negative income.
- Reversals restate: a voided invoice drops out of its own month entirely and leaves no line in
  the month of the void; a waived penalty drops out the same way. So for whole months the P&L's
  income always equals the Collections report's billed figure.
- Changed 2026-12-22 after the final review: rent is counted in the month it is for, to agree
  with the Collections report.

**Costs**
- Expenses: not voided, `expense_date` in the period, grouped by category, excluding
  `statutory_remittance`. Paid and unpaid both count (accrual).
- Staff costs (only when HR is on): from approved and paid payroll runs whose pay month falls in
  the period — gross pay + employer NSSF + employer Housing Levy, shown as two lines ("Salaries
  and wages", "Employer statutory contributions"). Per property uses the employee's property on
  the payroll line snapshot, as the existing "Payroll by property" report does; head-office staff
  appear only in the whole-company report. A period that cuts a month in half takes whole pay
  months whose 1st falls in the period. (My call.)

**Result**: Total income, Total costs, Net profit / (loss), and margin %.
Layout: one column for the period, plus an optional "by month" view (one column per month in the
period, max 12) — builder's choice whether month columns ship in the first cut.

## Cashflow statement
Same filters. Cash basis: what moved, when it moved.

**Money in**
- Received from tenants: `payments` not reversed, by `paid_at` date (Nairobi), split by method
  (M-Pesa, bank, cash, other), date converted to Nairobi as the Collections report does. Matched
  payments are the "Received from tenants" lines and must equal the Collections report for the
  period. Unmatched payments are a separate line, "Received, not yet allocated", because the
  money did arrive; it appears only in the whole-company report. Property: through the payment's
  tenancy.

**Money out**
- Expenses paid: not voided, `status = paid`, by `paid_on`, grouped by category (including
  `statutory_remittance`).
- Net pay to staff: payroll lines with `paid_at` set and not skipped, by `paid_at` as a Nairobi
  date, net amount. Approved-but-unpaid lines are not cash yet. Net pay is already after loan
  recoveries, so recoveries are never shown as money in.
- Staff loans and advances given: principal of loans by `created_at` date, leaving out loans that
  existed before TenMS — those written by the import (`notes = "Opening balance (import)"`) and
  any with `opening_recovered > 0`. The loan has no "date given" column; a footnote says the date
  recorded is used. (My call.)
- Refunds to tenants: ledger `refund` entries by `entry_date`. A refund in TenMS returns any
  credit (overpayment, prepaid rent, what is left of a deposit), so the line is not called a
  deposit refund.

**Result**: Total money in, Total money out, Net cash movement. Opening and closing cash: TenMS
does not hold bank balances, so the company may record one **opening cash balance at the start
of a date** (cash in hand and at the bank before that day's receipts and payments; may be
negative when overdrawn) in Company settings (two nullable columns on `companies`; company
admins only; audited); with it the statement shows opening = that balance + all movements from
that date to the day before the period, and closing = opening + net movement. Without it the
statement shows net movement only, with a note explaining how to add the opening balance.
(My call.) On the screen and in the PDFs every negative amount is shown in brackets, e.g.
"(106,670.50)"; the CSV keeps the signed number.

Memo line under the statement: "Tenant deposits held at period end" (from the deposits report
logic), so the reader knows how much of the cash belongs to tenants. Deposits received are not
split out of money in, because a tenant payment is not divided by category when it is received.

## Reports screen
Two new tabs under Reports in a "Financial" group: **Profit & loss** and **Cashflow**. Each: period
and property filters, the statement as a compact table (section headings, lines, bold totals),
PDF and Excel download. Clicking an expense category line opens the Expenses tab filtered to it
(nice to have — builder's choice).

## Checks the tests must pin
- Deposit charges and receipts never change net profit.
- A voided expense and a voided invoice drop out of both reports.
- An unpaid expense is in the P&L and not in the cashflow; once marked paid it is in the cashflow
  on `paid_on`, whatever its `expense_date`.
- `statutory_remittance` is in the cashflow only.
- Staff cost in the P&L equals the Payroll summary report for the same months.
- "Received from tenants" equals the Collections report for the same period; unmatched
  payments are only in the separate line.
- Rent billed in one month for the next (the run of 27 Nov for December) is income of the month
  it is for; for any whole month, P&L income equals the Collections report's billed figure.
- An invoice voided in a later month drops out of its own month and leaves no negative line in
  the month of the void; a waived penalty nets out; a reversed payment is not income.
  (Changed 2026-12-22 after the final review: rent is counted in the month it is for, to agree
  with the Collections report.)
- Property filter: totals of all properties + head office = whole company.
- A user without `expenses.view` cannot read expenses; another company's expense is 404.

## Left to the builder
File/module layout, exact column widths, query shape and indexes, whether month columns and
click-through ship in the first cut, wording of empty states.
