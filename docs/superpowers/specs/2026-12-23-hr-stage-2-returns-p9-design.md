# HR stage 2: statutory returns and P9

Parent design: `2026-12-21-hr-payroll-design.md` (approved; stage 2 is its "Stage 2 — statutory returns and P9" section). This document fills in the detail. Where the two differ, this one wins for stage 2.

## Why
The client files PAYE, NSSF, SHIF and Housing Levy every month and issues P9s every January. Stage 1 works out the figures; today someone still retypes them into each body's template. Stage 2 hands over a file per return that can be uploaded or imported as it is, a one-page summary of what is due and when, and the P9s.

## Goals
- For a month with approved payroll: one file each for KRA PAYE (two files: ordinary and disability-exempt employees), Housing Levy, NSSF and SHIF, and a PDF summary of the totals due and the due date.
- P9 per employee per calendar year: PDF for one, one PDF for all, and email.
- Problems that would make a portal reject the file are shown before download, not discovered at the portal.

## Non-goals
- Filing or paying on the company's behalf. TenMS gives files; a person uploads them.
- NITA levy, fringe benefit tax, car benefit, lump sums, arrears and gratuity sheets of the P10.
- Recording that a return was filed or paid. (Paying a return is already an expense of category `statutory_remittance`.)
- The employee seeing their own P9 (stage 4).
- Nil returns for months with no payroll.

## Anti-goals
- A file that imports silently into the wrong columns. Unconfirmed layouts are labelled as such on screen and in the summary PDF.
- Figures that differ from the approved payslips. Every money figure comes from approved payroll lines and the rates their run used; nothing is recalculated from today's rates. Identity fields come from the approved line's snapshot, with two stated exceptions read from today's employee record: the disability certificate number and the phone number.

## Owner decision (2026-12-23)
Build all returns now. NSSF and Housing Levy follow layouts confirmed from official files. PAYE and SHIF follow the best-known layouts and are labelled "check against your template before filing" until a real template confirms them.

## Approaches considered
1. **Month-based returns built on demand from approved lines (chosen).** No new tables for returns; each download is derived from approved lines of every run (regular and supplementary) of that month. Always agrees with the payslips; nothing to keep in step when a run is reopened and approved again.
2. Returns stored as generated files per run. Gives a frozen copy of what was downloaded, but a reopened run leaves stale files, and the parent design says returns sum all runs of the month, so "per run" is the wrong unit.
3. Fill the official workbooks (write into KRA's P10 `.xlsm`). Closest to what the clerk does by hand, but the P10 is a macro workbook that validates and zips itself; writing into it from outside is fragile, and KRA already provides "Import CSV" for exactly this.

## What a return is built from
- The month's **approved or paid** runs, all kinds. Draft runs are ignored. Lines marked skipped are ignored.
- One row per employee: figures are summed across that month's runs; identity fields (name, KRA PIN, ID, NSSF and SHA numbers, disability flag) come from the line snapshot of the latest approved run of the month that has the employee.
- An employee with no pay at all in the month (base figure zero) is left out. An employee with pay but zero PAYE still gets a PAYE row.
- If the month has no approved run: 404 `no_approved_payroll`.
- **Bases are derived, not stored.** The line holds gross, taxable, PAYE and net only. Basic pay = line items with `source == "basic"`; the statutory base (what NSSF, SHIF and the levy were worked on) = basic + items of kind `earning` with `taxable` true. `line.gross` also contains non-taxable earnings and is not the base. One shared function returns these month figures per employee and every return and the P9 use it.
- **Amount due covers everyone.** The employee count and amount due of each return, on screen and in the summary PDF, include employees left out of the file; each "left out" warning states that employee's amount so the clerk knows what to add by hand.
- **Draft runs.** If the month also has a draft run (for example a supplementary run not yet approved), a warning says its figures are not included.
- **Changed since filing.** The Returns tab and the summary PDF show "Payroll last approved on <date>" (latest `approved_at` among the month's runs) and the summary PDF prints when it was generated, so a reopened and re-approved month is visibly newer than a file downloaded earlier. Nothing else tracks filing.
- **Rates.** Where a rule is needed (pension limit, disability exemption, PAYE bands for the P9), use the rates row of the month's regular run.

## Company settings (new)
`companies.kra_pin`, `companies.nssf_employer_number`, `companies.sha_employer_code` (all nullable text), edited in Company settings under a "Statutory numbers" group, shown only when HR is on. Saved through the existing `PUT /api/company`. KRA PIN is validated as one letter, nine digits, one letter (stored upper-case); the other two are free text. They print on the summary PDF and the P9; none goes inside an upload file. `PUT /api/company` replaces every nullable field it is not sent, so these three get the same "omitted keeps the stored value" treatment as the format and late-penalty fields.

## The returns

Layout modules live in `backend/app/payroll/returns/`, one per return, each exporting its column list as a constant and a pure function from month rows to file rows. Each module's docstring names its source and says whether it is confirmed. A test fixture per return pins the exact header/column order.

### NSSF (confirmed: NSSF "Payroll Template" Rel 03.02.18 from selfservice.nssf.or.ke)
- `.xlsx`, one sheet, header row then data, nothing after the last record, no formulas. Write the workbook directly with openpyxl (plain cells, no styling, no frozen panes); the shared export helper styles the header and is not used here or for SHIF.
- Columns: `PAYROLL NUMBER`, `SURNAME`, `OTHER NAMES`, `ID NO`, `KRA PIN`, `NSSF NO`, `GROSS PAY`, `VOLUNTARY`.
- Columns A to F are text cells; `GROSS PAY` and `VOLUNTARY` are numbers.
- `PAYROLL NUMBER` = employee number. `GROSS PAY` = the NSSF base used by the calculator (basic + taxable earnings), not gross including non-taxable items. `VOLUNTARY` = 0.
- Name split: the last word of the full name is the surname, the rest are other names; a one-word name goes in both. (Builder's call; no new employee fields.)
- NSSF's rule "no special characters": strip `/ " -` and similar from text cells, keeping letters, digits and spaces.
- Left out with a warning: employees with no NSSF number. NSSF number must be 9 or 10 characters; other lengths are kept but warned about.

### Housing Levy (confirmed: KRA AHL guide, P10 sheet M)
- CSV, no header row, for "Import CSV" on sheet `M_Affordable Housing Levy_Dtls`.
- Columns: Member Number (ID Number), Member Name, KRA PIN, Gross Salary, Basic Salary. KRA's sheet computes the levy columns itself, so they are not in the file.
- Gross Salary = the levy base (basic + taxable earnings). Basic Salary = basic pay.
- KRA rejects two rows with the same PIN: guaranteed by one row per employee.
- Employees with no KRA PIN are left out with a warning that says KRA expects the employer to add their levy by hand.

### KRA PAYE (unconfirmed beyond the first six columns)
- Two CSVs, no header row: sheet `B_Employees_Dtls` (everyone not disability-exempt that month) and `C_Disabled_Employees_Dtls` (disability-exempt), for "Import CSV".
- Confirmed from KRA's guide: columns 1 to 6 of sheet B are PIN of Employee, Name of Employee, Residential Status, Type of Employee, Basic Salary, Housing Allowance.
- The rest of the layout is the builder's best-known version of the post-2024 template, kept as one ordered list in `returns/paye.py`, and must be easy to reorder: each column is a (heading, source) pair, where source is a figure name, a fixed value, or blank.
- Mapping from TenMS figures: Residential Status `Resident`; Type of Employee `Primary Employee`, or `Secondary Employee` when the line snapshot says secondary employment; Basic Salary = basic pay; every other taxable earning goes to "Other Allowance"; housing, transport, leave pay, overtime, director's fee, lump sum and all non-cash benefit columns are 0; type of housing "Benefit not given"; pension actual contribution = deductions flagged as reducing taxable pay; housing levy, SHIF and NSSF in their deduction columns; personal relief and insurance relief from the line; self-assessed PAYE = PAYE on the line. Columns the template computes itself are left blank.
- The split uses the snapshot's `disability_exempt` flag, which is already false when the certificate had expired by the first of the month; such an employee is on sheet B, taxed in full, as on their payslip.
- Sheet C additionally carries the exemption certificate number from the employee record as it is today (the snapshot does not hold it); missing number is a warning.
- Employees with no KRA PIN are left out with a warning giving their total PAYE, since KRA has a separate field for "PAYE deducted from employees without PIN".

### SHIF (unconfirmed)
- `.xlsx`, header row then data. Columns (best-known): `PAYROLL NUMBER`, `FIRSTNAME`, `LASTNAME`, `IDENTITY TYPE`, `ID NO`, `KRA PIN`, `SHA NO`, `CONTRIBUTION AMOUNT`, `PHONE`.
- Identity type `National ID`. First name = first word of the full name, last name = the rest. Phone from the employee record today.
- Employees with no ID number are left out with a warning; a missing SHA number is a warning only.

### Summary PDF
One page per month, company header with the three statutory numbers: for each of PAYE, Housing Levy (employee + employer), NSSF (employee + employer) and SHIF, the number of employees and the amount due; a grand total; the due date (the 9th of the following month, with a note that when the 9th falls on a weekend or public holiday the company should pay earlier); the warnings list; and a line naming which layouts are unconfirmed.

## P9
- One per employee per calendar year, built from approved lines of that year plus the employee's opening year-to-date row for that year, if any. Opening figures appear as a single row labelled "Brought forward" above January; months with no pay show zeros.
- Columns per month and a totals row: Basic salary; Other taxable pay (taxable earnings other than basic); Benefits (non-cash) 0; Value of quarters 0; Total gross pay (basic plus taxable earnings; non-taxable earnings are not on the card); Pension contribution (actual, and the monthly limit from that month's statutory rates); Housing Levy; SHIF; NSSF; Owner-occupied interest 0; Total deductions allowed; Chargeable pay; Tax charged; Personal relief; Insurance relief; PAYE tax.
- Chargeable pay = the month's taxable pay summed over its lines, less the disability exemption for a disability-exempt employee, never below zero. (`line.taxable` is stored before the exemption.)
- Tax charged = the band tax on that chargeable pay under the month's rates (top band rate on all of it for secondary employment), worked out with the calculator's own band function, not PAYE plus reliefs: PAYE is floored at zero, so adding reliefs back overstates tax for low earners. Personal relief, insurance relief and PAYE are the sums stored on the lines.
- The "Brought forward" row fills only what the opening row holds (gross, chargeable pay, pension, Housing Levy, SHIF, NSSF, insurance relief, PAYE); its other cells are blank and the totals row adds what is there.
- An employee who has left still gets a P9 for any year with approved pay.
- Header: employer name and KRA PIN, employee name, KRA PIN, employee number, year. Footer: totals of chargeable pay and tax, and the standard note that the card is a record of pay and tax deducted for the employee's own return.
- The P9 form is a printout, not an upload. Its layout follows the classic P9A with the 2024 deductions added and is labelled unconfirmed in the code only, not on the page.
- Employees included: anyone with an approved line in the year or an opening row for it.
- Email: queues one outbox email per employee with an email address, P9 attached, same permission as emailing payslips. The outbox attaches PDFs only through `payroll_line_id` or `platform_invoice_id` today, so this adds `email_outbox.p9_employee_id` and `p9_year` (migration), a branch in the outbox job's attachment builder that renders the P9 at send time, and a failure path when the P9 can no longer be built. An unsent P9 email already queued for the same employee and year is not queued twice. Returns how many were queued and who was skipped for having no address.

## API (all under the existing HR switch; 404 when HR is off)
- `GET /api/payroll/returns?year=&month=` (`payroll.view`): per return `{key, label, confirmed, employees, amount_due, file_ext}`, plus `due_date`, `warnings: [{return, employee_number, name, code}]`, `company_numbers_missing: [..]`.
- `GET /api/payroll/returns/{key}/file?year=&month=` (`payroll.view`): the file. Keys: `paye`, `paye_disabled`, `housing_levy`, `nssf`, `shif`. A return with no rows gives 404 `nothing_to_file`.
- `GET /api/payroll/returns/summary?year=&month=` (`payroll.view`): the PDF.
- `GET /api/payroll/p9?year=` (`payroll.view`): list of employees with year totals (gross, chargeable pay, PAYE).
- `GET /api/payroll/p9/all?year=` and `GET /api/payroll/p9/{employee_id}?year=` (`payroll.view`): PDFs. Declare `/p9/all` first.
- `POST /api/payroll/p9/email?year=` (`payroll.approve`): queue the emails. Audited.
- Every download is audited (`payroll.return.downloaded`, `payroll.p9.downloaded`) with year, month and key.
- File names: `{company}-{key}-{yyyy}-{mm}.{ext}`, `P9-{year}-{employee number}.pdf`.

## Screens
Payroll page (the months list) gets tabs: **Payroll runs** (as today), **Returns**, **P9**. Tabs, not new pages; the tab is kept in the URL.
- **Returns**: month picker (defaults to the latest month with approved payroll); a compact table, one row per return: return, employees, amount due, layout (a small "Unconfirmed" badge with a tooltip for PAYE and SHIF), download button; due date above the table; "Download summary" button; a warnings list underneath grouped by return, each naming the employee and linking to their record; a notice when company statutory numbers are missing, linking to Company settings.
- **P9**: year picker; numbered table of employees with gross, chargeable pay, PAYE and a download icon; "Download all" and "Email P9s" (confirm dialog first, as for payslips).

## Left to the builder
Exact copy, warning codes and sentences, icons, PDF layout details, how the best-known PAYE column list is written down, test names.

## Open items for the owner/client
- The P10 workbook from iTax and the SHIF template from the SHA employer portal, to confirm the two unconfirmed layouts.
- Whether the client's P9 should show anything beyond the columns above.
