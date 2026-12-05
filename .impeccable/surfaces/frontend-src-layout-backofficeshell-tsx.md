---
version: 1
slug: "frontend-src-layout-backofficeshell-tsx"
primary_target: "frontend/src/layout/BackOfficeShell.tsx"
related_targets: ["frontend/src/pages/auth/AuthShell.tsx","frontend/src/ui"]
---

# TenMS back office and tenant portal

Scope: the whole authenticated product chrome (back-office shell, auth pages, existing pages) and the reusable UI primitives in frontend/src/ui/ that every later page (tenants, readings, billing, invoices, payments, dashboard, reports, tenant portal) builds on. Visitor mode: Operate, both surfaces. Desktop staff in Nairobi offices under daylight and fluorescent light; tenants on cheap Android phones, often outdoors at 360px. Job: run the monthly cycle (readings, billing run, invoices, payments) and explain every balance. Constraints: WCAG AA in light and dark, tabular money via formatKsh, no new heavy deps, Mantine 9 components stay standard.

Decision context: subagent build; the brand question was answered "your call"; the direction roll was taken unattended (assigned direction, no decision page).

## Direction contract

THESIS: TenMS is the "To Let" classifieds page of a Kenyan daily, put to work: dense, ink-on-newsprint, every entry led by a bold run-in key. It refuses the category default of a pale-blue SaaS admin with grey cards and icon tiles.

OWN-WORLD: Cool newsprint-grey ground, white "column" panels, near-black ink. The nav rail is a solid ink band with reversed type, like a classified section header. One marigold spot colour, reserved for actions and the current selection only (raise from the consumer-app challenger: action colour only where something can be pressed). Archivo variable (width axis): condensed bold for run-in heads, nav and headings; normal width for body and tabular figures. Hierarchy by width, weight and size of one family, no decorative boxes (raise from the type-specimen challenger). Square-ish 4px corners, 1px hairline rules, a heavier 2px ink rule over key figures like a boxed ad. Arrears red, credit green, warning brown-orange as state colours only.

STORY: Staff open the app and know where everything is: rail on the left, title and actions on top, a table or form below. Every row's identity (unit, invoice no., account no.) reads first in condensed bold; money sits right-aligned in tabular figures. Document numbers are the headline identity on detail pages (raise from the catalog-sleeve challenger). The next step of the monthly cycle carries the only marigold on screen (raise from the airport-wayfinding challenger). Periods are compared at one fixed scale (raise from the botanical-folio challenger); stat grids reflow in whole cells (raise from the character-goods challenger).

FIRST VIEWPORT: Desktop: 248px ink rail (TenMS wordmark in condensed black, company switcher, grouped nav: Dashboard, Properties, Tenants, Meter readings, Billing, Invoices, Payments, Reports; Settings: Company, Staff; Platform: Companies; current item a marigold block with ink text); slim top bar with date, scheme toggle and user menu; main column on newsprint with PageHeader (condensed bold title, description, primary marigold action at right) over a white panel table. Mobile 360: rail collapses behind a burger; header keeps wordmark; tables scroll horizontally inside their panel.

FORM: Classifieds "To Let" page (grounded list position 5 of 7); seed:3b9c1c623200c3d8

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
