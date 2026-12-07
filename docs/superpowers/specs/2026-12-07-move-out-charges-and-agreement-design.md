# Move-out charges and tenancy agreement — design

Owner request (2026-12-07): (1) a place to add the charges that build up before a tenancy ends, settled either by deducting them from the deposit or by the tenant paying them and getting the deposit back; (2) optionally attach the tenancy agreement during enrolment.

## Approaches (move-out charges)
- **Pending list, billed at End (chosen by owner).** Staff add/edit/remove charges on the tenancy while it is active; nothing reaches the ledger or the tenant until End tenancy turns them into lines of the final invoice. One final statement, mistakes fixable until then.
- Bill each charge to the tenant immediately (rejected: two bills at move-out, corrections need voids).

## 1. Move-out charges
- New table `move_out_charges` (company-scoped, RLS like `late_penalties`: company policy + RESTRICTIVE staff-only): tenancy, category (`damages` | `other`), description (1-200 chars), amount (> 0, ≤ 10,000,000), created_by, created_at, `invoice_id` (NULL while pending; set to the final invoice when billed).
- Staff (admin and staff) can list, add, edit and delete pending charges of an **active** tenancy (409 `tenancy_ended` otherwise; billed charges are frozen: 409 `charge_billed`). Every change audited.
- End tenancy: each pending charge becomes a line on the final invoice (same category, description, amount) and is linked to it. A final invoice is created whenever there is any line (charges, water or deposit).
- Settlement choice in the End tenancy window replaces the "Apply the deposit" switch, same API field `apply_deposit`:
  - **Deduct from the deposit** (`apply_deposit=true`, default when a deposit is held): today's behaviour; any credit left is refunded with the existing Refund action.
  - **Tenant pays the charges** (`apply_deposit=false`): deposit stays held; once the tenant has paid, staff use the existing Apply deposit → Refund actions to return it. The window says so.
- The End tenancy window shows the pending charges total, the deposit held and the expected result (refund due / tenant owes) before confirming.
- Tenancy page: a "Move-out charges" section (active tenancies) with add/edit/delete and a total; after ending, billed charges are visible on the final invoice.
- Not visible in the tenant portal until billed.

## 2. Tenancy agreement
- New table `tenancy_documents` (company-scoped, staff-only RLS): tenancy, kind `agreement`, original filename, content type, size, storage key, uploaded_by, created_at; UNIQUE (tenancy_id, kind) — one current agreement, replacing deletes the old file.
- Files on disk under `storage_dir/documents/<company_id>/` with a random name (like the logo). PDF, PNG or JPEG only, checked by content (magic bytes), max 10 MB; the upload path gets its own body limit in `UploadLimitMiddleware`.
- API: upload/replace (multipart), download (inline, `Content-Disposition` with the original name), delete; agreement metadata included where the tenancy page reads the tenancy. Staff and admins; audited.
- Enrolment: an optional "Tenancy agreement" file picker on the review step. Enrolment itself stays JSON; the file uploads right after a successful enrolment. If the upload fails the enrolment stands and staff see "Tenant enrolled, but the agreement was not uploaded — add it from the tenancy page."
- Tenancy page: an Agreement card — View (preview modal before download, as for all PDFs; images too), Replace, Remove; or Upload when none.
- Not in the tenant portal (later, with the Documents release).

## Builder's calls
Exact copy, layout, file-name scheme, error codes beyond those named.
