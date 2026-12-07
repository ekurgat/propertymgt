# Move-out charges and tenancy agreement — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Pending move-out charges billed on the final invoice, and an optional tenancy agreement file per tenancy.
**Architecture:** Two new RLS tables (migrations 0019, 0020); endpoints in `backend/app/tenants/`; files on disk like the company logo; React/Mantine UI on the tenancy page, End tenancy modal and enrolment stepper.
**Tech Stack:** FastAPI, SQLAlchemy 2, Postgres RLS, Alembic raw SQL, pytest; React 19, Mantine, TanStack Query, Vitest.
**Spec:** `docs/superpowers/specs/2026-12-07-move-out-charges-and-agreement-design.md`

## Global Constraints
- RLS: company policy + RESTRICTIVE `app_tenant_id() IS NULL` (staff-only), as in `0015_late_penalties.py`; add new tables to `tests/test_rls.py` lists.
- Every create/update/delete writes an audit entry (`write_audit`).
- Money as numeric(12,2), strings in JSON ("1500.00").
- PDFs and images open in the existing preview modal (`frontend/src/ui/PdfPreviewModal.tsx`) before download.
- Don't change late-penalty, outbox or billing-run code paths.

## Review Focus
1. Ending a tenancy with pending charges and the deposit deducted: final invoice = charges + water − deposit; with "tenant pays", deposit untouched.
2. Charges cannot be added/changed after the tenancy ended or once billed; a second End call cannot bill them twice.
3. Another company (or a tenant session) cannot read charges or agreement files.
4. An upload that is not really a PDF/PNG/JPEG, or is over 10 MB, is refused (415/413) and leaves no file on disk.
5. Enrolment succeeds even when the agreement upload fails, and says so.

### Task 1: Move-out charges (backend + frontend)
**Files:** `backend/alembic/versions/0019_move_out_charges.py`, model in `backend/app/models/`, endpoints in `backend/app/tenants/router.py` (or a new `move_out.py` router), `end_tenancy` in `backend/app/tenants/router.py`; frontend `frontend/src/pages/tenants/TenancyTab.tsx` (+ new component), `frontend/src/api/types.ts`. Tests `backend/tests/test_move_out_charges.py`, frontend test next to the component.
- API: `GET/POST /api/tenancies/{id}/move-out-charges`, `PATCH/DELETE /api/move-out-charges/{id}`; body `{category: "damages"|"other", description, amount}`; errors 409 `tenancy_ended`, 409 `charge_billed`, 404.
- `end_tenancy`: lock tenancy, add a line per pending charge before the deposit line, set `invoice_id` on each; final invoice created if any line.
- End modal: Segmented "Deduct from the deposit" / "Tenant pays the charges" mapped to `apply_deposit`; summary of charges total, deposit held, expected refund/amount owed; explanatory text for "tenant pays" (use Apply deposit then Refund after payment).
- Tests: CRUD + validation; ended → 409; billed → 409; end with deduct (lines and totals), end with tenant pays (deposit held unchanged), double end bills once; RLS cross-company; frontend: section add/delete, modal sends apply_deposit per choice and shows summary.
- Commit `feat: move-out charges billed on the final invoice`.

### Task 2: Tenancy agreement attachment (backend + frontend)
**Files:** `backend/alembic/versions/0020_tenancy_documents.py`, model, router (new `backend/app/tenants/documents.py`), `backend/app/main.py` (path limit for the upload route — it has a path parameter, so extend `UploadLimitMiddleware` matching if needed), frontend `EnrolTenantPage.tsx`, tenancy page Agreement card, types. Tests `backend/tests/test_tenancy_documents.py`, frontend tests.
- API: `PUT /api/tenancies/{id}/agreement` (multipart `file`), `GET /api/tenancies/{id}/agreement` (file, inline), `DELETE /api/tenancies/{id}/agreement`; metadata `{filename, content_type, size, uploaded_at}` exposed as `agreement` on the tenancy read the tenancy page uses (or a small `GET .../agreement/meta`). 415 `unsupported_file_type`, 413 `file_too_large`, 404 `no_agreement`.
- Storage: `storage_dir/documents/<company_id>/<uuid>.<ext>`; write file then row; on DB failure remove the file; replace removes the old file after commit.
- Enrolment: optional file input on the review step; upload after successful enrol; failure → warning text from the spec, still navigates to the tenancy.
- Tests: upload/replace/download/delete, fake PDF (wrong magic) → 415, >10 MB → 413 with no file left, cross-company 404, tenant session denied; frontend enrol with and without file, upload-failure message, Agreement card view/replace/remove.
- Commit `feat: optional tenancy agreement attachment`.
