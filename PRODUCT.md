# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
- **Company staff and admins** of Kenyan property-management companies. They work mostly at office desktops during the monthly cycle: entering meter readings, generating and issuing invoices, recording M-Pesa/bank/cash payments, chasing arrears. Admins also manage company settings and staff.
- **Tenants**, mostly on phones, checking what they owe, downloading invoices and confirming that their M-Pesa payments arrived.
- **Platform owner**, approving and suspending companies.

## Product Purpose
TenMS is a multi-company property-management SaaS. Each company enrols tenants into units, bills them monthly (rent, water by meter reading, internet, service charge and other charges) and tracks every shilling paid. Success: a company runs its whole monthly billing cycle in TenMS, and every tenant balance can be explained line by line from the ledger.

## Positioning
Built for the Kenyan rental workflow: M-Pesa PayBill account numbers, statement upload and automatic Daraja C2B matching, water billed from meter readings, and an invoice that matches what tenants already receive (balance B/F, charges, PayBill details). It adds a manager back office and isolates each company's data at the database level.

## Operating Context
- The monthly rhythm: readings before billing day (default the 27th), a draft run reviewed and issued, due date (default the 6th), then payments trickling in, often in two instalments.
- M-Pesa PayBill statements (CSV/XLSX) are uploaded and matched by account number. Unmatched payments wait in a Suspense queue.
- Invoices are printed or shared as PDFs with a barcode. Currency is KES (KSh), amounts shown like `KSh 19,000.00`. Time zone Africa/Nairobi.
- Reference product: "Onias" (screenshots in `Property manager - Onias.docx`, sample invoice `invoice Steve.pdf`). TenMS is its own product, not a copy.

## Capabilities and Constraints
- Roles: platform admin, company admin, company staff, tenant (a user may hold roles in several companies; there is a company switcher).
- Stack: React + Mantine 9 + TanStack Query frontend; FastAPI + PostgreSQL (row-level security) backend.
- Tenant portal must work well on phones; light and dark mode.
- Out of scope for release 1: maintenance requests, chat, landlord payouts, native apps.

## Brand Commitments
- Name: **TenMS**. No existing logo, colour or type commitments; the visual direction was delegated to the designer (2026-12-05).
- Each company's own logo and contact details appear on its invoices and portal. The product chrome stays TenMS.

## Evidence on Hand
- Reference screenshots and sample invoice in the project root (above).
- No testimonials, customers or metrics exist. Do not fabricate any.

## Product Principles
1. Money is never ambiguous. Every figure is traceable to ledger lines, and carried-forward balances are never double-counted.
2. The monthly cycle is the spine of the product, so the next step of the cycle is always obvious.
3. Calm and trustworthy beats flashy: this is a tool people use daily to handle other people's money.
4. Tenants on cheap phones and slow networks get the same clarity as staff on desktops.

## Accessibility & Inclusion
WCAG 2.2 AA contrast and keyboard access. Money columns use tabular numerals. English UI.
