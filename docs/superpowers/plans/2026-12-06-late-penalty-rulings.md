# Late rent penalty: rulings and follow-ups

Plan: docs/superpowers/plans/2026-12-06-late-rent-penalty.md · Spec: docs/superpowers/specs/2026-12-06-late-rent-penalty-design.md

## Open owner question
- Payments imported from a PayBill statement (or assigned from suspense) after the due day are dated on time but posted after the penalty was charged, so on-time payers get penalised until an admin waives. Recommendation: a per-company "days to wait before charging" setting (default 3), penalty still dated due day + 1. Penalties are off for every company until switched on.

## Rulings made during the build
- base = min(rent, max(0, balance − other invoice charges)) — spec says rent counts as paid before water within the month; plan formula contradicted it — cost if wrong: one formula + 2 tests. Plan+spec fixed in 29318ce.
- helper text uses proper ordinals — cost: copy only.
- T6 implementer checks the rail's real background in both schemes and picks the logo variant per surface — cost: wrong variant, cosmetic.
- accept TextInput+inputMode=decimal for the rate — matches the page's water_rate money-input pattern, behaviour identical — cost: none functional.
- compute amounts before locking; lock (ascending, one call) only tenancies with amount > 0, recompute under lock; also bound candidates to due_on >= today - 90 days — spec intent is a light daily job; cost if wrong: penalties older than 90 days missed after very long downtime.
- balance_at_deadline excludes ledger entries of payments that are now reversed (status != matched) — spec base is "unpaid rent"; a bounced payment must not shield the tenant; cost: one filter + test.
- mark-only crops allowed for tight placements — full square logo illegible at sidebar size — cost: cosmetic
- I-2 — voiding an invoice with an unwaived penalty requires company_admin (403 penalty_void_admin_only) — direct consequence of owner decision #4 — cost: staff must ask an admin to void such invoices.
- I-3 — billed penalties = late_penalties rows with waived_at IS NULL, keyed by the charge entry's month (waivers and voids remove it from its own month) — spec says "net of waivers ... in the month of the penalty's entry_date" — cost: waiving changes past months' billed figures (same as voids already do).
- I-1 parked for the owner — real (PayBill statement uploads post on-time payments after the charge); feature is off by default so merge-safe; recommendation to owner: a "days to wait before charging" setting (default 3), still dated due_on+1.
- fold cheap minors into the fix wave: waive modal resets on close; settings copy says "due on or after the day you switch this on" and shows "Charging since <date>"; PUT /api/company without late_penalty_rate keeps the current rate (only explicit null switches off); restore app.jobs logger state in test_start_and_stop_task; LedgerEntryOut penalty_id documented as ledger-only.

## Deferred minors (can wait)
- Task 2: minor (deferred): catch-up penalty dated due_on+1 may predate next invoice's billed_on (balance_bf shows it one invoice later) — same accepted mismatch as reverse_payment; document only.
- Task 2: minor (deferred): no test for void racing between candidate query and lock.
- Task 2: minor (deferred): waive description wording invented ("Late payment penalty waived — {number}: {reason}") — acceptable.
- Task 3: minor (deferred): stop() doesn't wait for an in-flight job thread; "charged 0" logged hourly (acceptable).
- Task 3: minor (deferred): test_start_and_stop_task leaves app.jobs propagate=False/handler for later tests (order-dependent caplog) — restore in a fixture.
- Task 4: minor (deferred): statement endpoints return penalty_id null defaults (shared LedgerEntryOut) — populate or document ledger-only.
- Task 4: minor (deferred): TenancyRecords.tsx ledgerColumns indentation; waive modal Cancel doesn't reset form (stale reason on reopen).
- Task 4: minor (deferred): test_isolation.py:257 >100 chars; StatementTab test name mentions badge it doesn't assert.
- Task 5: minor (deferred): billed_by_month penalty bounds assume first-of-month args (normalise); test_reports_more mid-file imports/fixture alias.
- Task 6: minor (deferred): BrandLogo import order / stray blank line in BackOfficeShell, PortalShell; authenticated shells not screenshotted.


## Resolved 2026-12-06: grace days (I-1)
Owner said "carry on" to the proposal. `companies.late_penalty_grace_days` (0-15, default 3, migration 0018): the charge waits that many days after the due day, so payments dated by the due day but recorded later (PayBill statement imports) still count. The deadline and the charge date (due_on + 1) are unchanged. Settings page: "Days to wait before charging".
