# HR & Payroll stage 1: rulings, owner questions and follow-ups

Branch `feat/hr-payroll` (from main f19af7b). Spec: `docs/superpowers/specs/2026-12-21-hr-payroll-design.md`. Plan: `docs/superpowers/plans/2026-12-21-hr-payroll-stage-1.md`.

All 14 plan tasks are built and reviewed, and the final whole-branch review fixes are in. Latest results:
- backend 834 passed, 1 skipped (run in three batches)
- frontend 339 passed, typecheck clean

## Rulings made during the build

These are decisions taken on the owner's behalf. Each gives what it would cost to change.

1. **Non-taxable earnings stay out of the statutory bases.** NSSF, SHIF, Housing Levy and PAYE are worked out on basic plus taxable earnings. Reimbursements such as mileage add only to gross and net. To change: one rule and one test in `calc.py`.
2. **Agreed take-home pay covers recurring items only.** For staff paid on an agreed net, loan, advance and manual deductions come off that agreed take-home. To change: one input to `gross_up`.
3. **The HR switch grant is its own migration.** The platform's permission to change `hr_enabled` is in migration 0028, kept separate from 0027. The cost is one small extra file.
4. **Editing an employee sends only the fields that changed.** An employee at an archived property keeps that property, shown as "(archived)".
5. **Mark paid and email payslips need `payroll.approve`.** The spec puts mark paid under approve, and the backend gates emailing payslips the same way. To change: one permission swap.
6. **The "intern" employment type was dropped.** The spec lists permanent, contract and casual only. To change: one migration widening the CHECK.
7. **Net pay is rounded to the nearest whole shilling for everyone.** A "Rounding" line item of at most ±0.50 is added, so net pay, the payslip and every payment list agree, because M-Pesa pays whole shillings. The adjustment counts in gross, so gross can show 30,000.25, the same as other non-taxable earnings. The rounding logic is in one place, `runs.py` `net_rounding`. To change, either of these is small:
   - floor the amounts instead, or keep cents for bank payments
   - show rounding as a separate net adjustment rather than in gross
8. **Imported pay starts from each employee's start month.** Imported loans and advances start in a "first payroll month" chosen on the import page, defaulting to the current month.
9. **Payslip email is built for volume.**
   - The logo is shrunk, so a payslip is about 9 KB instead of about 1 MB.
   - Each employee is emailed once per run unless "Resend" is used.
   - Only the first 20 emails go immediately; the rest wait in the outbox.

## Questions for the owner

- **Pension relief cap.** Is the 30,000/month cap on pension relief meant to include NSSF? Kenyan guidance generally says total registered pension contributions including NSSF. Today the cap applies to pension alone. This only matters for pension above about 23.5k/month. The fix would be `min(pension, max(cap − nssf, 0))` in `calc.py`.
- **Password-protected payslips.** Should emailed payslips be password-protected, for example with the employee's ID number? This is common in Kenya.
- **Rounding.** Is whole-shilling rounding for every employee what the client wants (ruling 7)?

## Before the client's first live payroll

- **Statutory rates.** Verify the seed rates against KRA, NSSF and SHA. They came from secondary sources. Platform admins edit them at Platform › Statutory rates.
- **M-Pesa template.** Get the client's M-Pesa bulk-payment template. The columns are in `payments.py` `MPESA_COLUMNS`. Amounts print as `26194.00`, so check whether the portal accepts that.
- **Email delivery speed.** On Vercel, queued emails go out with the daily cron, 50 at a time. Gmail allows about 500 recipients a day, shared with invoices and receipts. With 200 staff, the first 20 payslips go immediately and the rest arrive over about 4 days. Printed payslips are not affected. Options: run the outbox cron more often, or use a transactional email provider.
- **Speed at 200 staff.** Time payroll create, refresh and approve with 200 employees on a preview database. Building a run makes about 10–12 queries per employee. If it takes longer than about 15 s, batch `current_pay`, `items_for` and `due_for`.
- **Fix N-1, N-2 and N-4 (below).** They are cheap locking fixes.

## Parked follow-ups

These are minor and none gives wrong money.

**From the fix-wave re-review:**
- **N-1:** approve looks up the current rate before taking the rate lock. If a platform rate edit is in flight, approve can use a rate row that stops covering the month. Fix: look up the current rate again after taking the lock.
- **N-2:** removing an item can deadlock against a refresh of the same draft, giving a 500. Fix: lock the employee's draft runs before the item.
- **N-3:** on a net-basis line, removing an item from a draft leaves net below the agreed take-home until the next refresh.
- **N-4:** two simultaneous "Email payslips" clicks, from two tabs or two users, can both send. Fix: lock the run row at the start of `email_payslips`.
- **N-5:** a pending payslip email whose line is deleted (reopen, then exit, then refresh) goes out without its attachment. Fix: mark such lines skipped instead of deleting them.
- **N-6:** the "Resend to all" confirm text doesn't mention payslips queued in the same request.
- **After reopen and re-approve:** lines emailed earlier are skipped even if their figures changed. Staff must use Resend.

**From the final review:**
- Re-importing a sheet without ID numbers or KRA PINs creates duplicate employees. Add a name match warning in the preview.
- No "reinstate" action for exited staff.
- Statutory rate inputs: cross-field checks (LEL ≤ UEL, SHIF cap ≥ minimum), a database check that effective dates are the 1st of a month, a 409 instead of a 500 on an effective-date race, and strict date parsing in the UI.
- `tenms_app` has table-level UPDATE on `companies`. This is defence in depth only.

**From the per-task reviews:**
- Backend:
  - DB-level CHECKs that months are the 1st
  - payroll build query count; N+1 queries in the loans report and in print-all
  - concurrent refresh can give a 500
  - loan overrides are kept on refresh
- Import:
  - preview shows one error per column
  - YTD year is not tied to the payroll year
- Payslips and payment lists:
  - payslip loan balance ignores write-offs
  - a line's payment reference is not shown, only the paid date
- Frontend:
  - no tests prove the confirm dialogs appear
  - duplicate imports
  - the import preview is lost on tab switch
  - an edit with no changes sends an empty PATCH
  - the HR switch shows on the Pending and Suspended company tabs

## Notes for stage 2

- **Statutory returns.** P9 and the Housing Levy return must read the statutory or taxable base, not `line.gross`. Gross includes non-taxable earnings and the Rounding item; leave out line items with `source='rounding'`.
- **Mid-year start.** Opening YTD figures from the import (`employee_opening_ytd`) feed the P9 for a client starting mid-year.
