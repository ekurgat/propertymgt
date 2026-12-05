# Plan 2 (core operations): rulings and follow-ups

Decisions taken during autonomous execution of docs/superpowers/plans/2026-12-05-tenms-2-core-operations.md, in order. Each can be revisited.

## Rulings
- work continues on branch feat/foundation (no new worktree) — Plan 2 builds on unmerged Plan 1 and user set an autonomous goal — cost if wrong: one bigger PR.
- Task 3 adds `record_payment(db, ...)` to billing/service.py (matched payment + ledger + invoice link); Task 4 router reuses it — spec §8.2 satisfied either way
- Task 2 creates tenant invitations; accepting (existing accept endpoint) links tenants.user_id by (company_id, email) — implemented in Task 2, tested in Task 5
- account numbers — Task 2 normalises (strip + upper) on save and lookups compare upper() — spec says payer-typed account must match; cost if wrong: minor display change.
- tenant meter-reading visibility beyond tenancy dates — Task 5 filters by tenancy date range in API — RLS stays unit-based; cost: small leak of post-tenancy readings only if API bug.
- fix minors 2-5 (case-insensitive account uniqueness, invoice/payment↔tenancy composite FKs, reading window, insert/delete tests) in round 1 — migration unreleased so cheapest now — cost: slightly larger fix diff.
- round-2 re-review done by controller reading the 10-line migration diff (correct filter, search_path, drop order) — a reviewer seat for 10 lines is waste — cost if wrong: final review catches it.
- apply_deposit at move-out credits the ENTIRE deposit held (adjustment deposit_applied = −held); any excess becomes tenant credit which /refund pays out (+amount) — spec §8.4 "applied against balance and/or refunded"; min() left the remainder un-refundable — cost if wrong: one ledger line semantics.
- deposit_held ignores deposit lines of void invoices — spec §8.7.
- end tenancy creates no final invoice when it would have no lines.
- archiving a unit/property with an active tenancy → 409 unit_occupied (cheap safety).
- enrol with existing email reuses tenant, ignores other fields — acceptable R1.
- water "previous" = tenancy's last billed curr reading else opening reading (implementer's deviation) — more correct than my ruling 3; cost: none.
- saving readings recomputes water lines of DRAFT invoices for that unit unless the line was manually edited.
- run issue voids (reason 'tenancy ended') drafts whose tenancy is no longer active instead of issuing.
- emails (invoice issued, invitations) sent via FastAPI BackgroundTasks so they go after commit.
- invoices.covers_through (0005) drives run skip (covers_through >= period) — fixes backdated move-in double-billing — cost: one column.
- reversal of a payment on a closed invoice shows in the ledger + next invoice B/F; issued figures never change (spec: closed figures immutable) — accepted as built.
- XLSX: read_only mode + cap 20,000 rows → 413 file_too_large; add GET /api/statements/{id}; invalid_amount message "Amount must be greater than zero." — in fix round.
- ~~aging = payments to non-deposit charges oldest-first, deposit covered last; dashboard arrears_total uses same algorithm — spec §8.7 — cost: rent arrears look smaller when deposit unpaid (intended).~~ (superseded: aging now allocates oldest debit first, deposit first on the same date — commit 3116774)
- reversal-on-closed-invoice open balance_due gap accepted.
- tenants UNIQUE (company_id, user_id) WHERE user_id NOT NULL (migration 0007) — next fix round.
- portal payments list matched only; outstanding = ledger balance (spec §8.2); tenant RLS read of properties/units accepted (non-sensitive, not exposed).
- insert design-direction step (impeccable: DESIGN.md, theme, shell, shared UI primitives) BEFORE frontend Tasks 6-9 so new pages follow it; final impeccable polish stays in Task 12. Staff+tenant "My tenancy" switch → Task 9.
- Task 6 extends DataTable with a mobile stacked-row mode (<sm) used by all new pages; existing tables adopt it — DESIGN.md already prescribes stacked rows for portal.
- design step reviewed by Task 12 final impeccable critique (not a separate task review now) — cost: design defects found later.
- Arrears report shows totals split: "Active tenancies" (= dashboard arrears card) and moved-out, with deposit outstanding as its own column/total — next fix round.
- invalid_amount text "Amount must not be zero." stays (shared by lines/payments; payment form validates > 0 client-side).
- portal shows company logo — portal overview returns company {name, has_logo}; add GET /api/portal/company/logo (tenant-scoped) — Task 9 fix round.
- imported tenancies record billed_through = latest issued run period at import (or start month); run create/refresh skip tenancies with billed_through >= period — opening balance covers through import — next fix round.
- DB hardening via BEFORE UPDATE trigger on imports (status state machine preview→committed→rolled_back; created_ids set only on preview→committed, immutable after; each listed id must be xmin = current xact) + restrictive delete policy adds NOT EXISTS invoices/payments for tenancy — keeps ledger effectively append-only; cost if wrong: rollback refusals, visible in tests.
- Daraja path /api/daraja + token_hex(32) accepted — Safaricom URL word ban.
- callbacks for suspended companies still recorded — real money arrived; suspension blocks staff access, not ledger truth.
- add admin "rotate callback token" (re-register needed) in Task 11 fix round; payment email must be sent after processing commit.
- add created_xact xid8 to the 7 tables; BEFORE INSERT trigger forces created_xact := pg_current_xact_id(), BEFORE UPDATE trigger forces NEW.created_xact := OLD.created_xact; imports_guard checks created_xact = pg_current_xact_id() instead of xmin; backfill existing rows with NULL-safe sentinel; add test for UPDATE-laundering + catalog test that trigger/policies exist and are enabled.
- due_on = max(period due date, billed_on + 7d) — late issue must not be born overdue; cost if wrong: one-line change of grace.
- drop collection % on dashboard; caption chart definitions — collected incl. deposits/arrears is intended (cash view).
- fix all minors in the single fix wave — cheap now, migrations unreleased; cost if wrong: slightly larger fix diff.
- ENV default "prod" (local .env keeps dev) — fail safe; cost if wrong: a dev forgetting ENV=dev gets a startup refusal with a clear message.
- breaker adjudication — fix the aging allocation now (FIFO oldest debit first, deposit first on same date) plus run_needs_refresh re-check under lock; one targeted fix, verified by tests — money principle #1; cost if wrong: arrears buckets shift for same-date cases.
- parked (can wait): final invoice with only a deposit line has negative total (accepted, reports exclude deposit); applied deposit can exceed truly held after a later payment reversal (clamped).
- parked — non-latest draft run banner suggests Refresh which fails run_not_latest (edge: next run created before previous issued); residual race after locked re-check (enrol committing mid-issue) — visible via missing_count afterwards.

## Deferred follow-ups (from the final review triage)
- Reverse-proxy request body limit (chunked uploads bypass the Content-Length guard) — deploy blocker.
- Email delivery has no retry/outbox (BackgroundTasks) — schedule before SMS work.
- Billing run page: a non-latest draft run with missing tenancies suggests Refresh, which fails `run_not_latest`.
- Narrow race: a tenancy committed while a run is being issued (after the locked re-check) is caught only by the next `missing_count`.
- `put_mpesa` lacks FOR UPDATE (stale "registered" flag race; register re-checks its snapshot).
- No prompt when leaving unsaved meter readings.
- Portal overview N+1 queries (fine at R1 scale).
- Re-closing a re-opened invoice can change its paid snapshot (needs a void first).
- A final invoice with only a "Deposit applied" line has a negative total (reports exclude deposits).
- Migration downgrade tests do not exist; 0004 downgrade is strict with data.
- Demo data: invoices seeded before the due-date grace fix keep their stored due dates.
