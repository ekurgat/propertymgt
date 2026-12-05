---
name: TenMS
description: The "To Let" classifieds page of a Kenyan daily, put to work as a property-management back office.
colors:
  marigold: "#F2B705"
  marigold-deep: "#D49E00"
  marigold-pale: "#FFD85A"
  ink: "#15171A"
  newsprint: "#E8EAEC"
  column-white: "#FFFFFF"
  hairline: "#DADDE1"
  field-border: "#C5C9CF"
  dimmed-ink: "#575D65"
  rail-text: "#E7E8E3"
  rail-dim: "#A6AAA2"
  arrears-red: "#A01F15"
  error-red: "#B42318"
  credit-green: "#196B44"
  warning-brown: "#B54708"
  night-ground: "#1C1E22"
  night-panel: "#25282D"
  night-rule: "#41454A"
  night-rail: "#0E0F11"
  night-ink: "#D9DBD6"
  night-dimmed: "#959A92"
  night-focus: "#FCCB2E"
  night-arrears: "#F28B80"
  night-credit: "#74C197"
typography:
  display:
    fontFamily: "'Archivo Variable', Archivo, system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"
    fontSize: "clamp(2.25rem, 3.4vw, 3.25rem)"
    fontWeight: 800
    lineHeight: 1.02
    letterSpacing: "-0.015em"
    fontVariation: "'wdth' 72"
  headline:
    fontFamily: "'Archivo Variable', Archivo, system-ui, sans-serif"
    fontSize: "1.5rem"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "-0.005em"
    fontVariation: "'wdth' 78"
  title:
    fontFamily: "'Archivo Variable', Archivo, system-ui, sans-serif"
    fontSize: "1.0625rem"
    fontWeight: 700
    lineHeight: 1.3
    letterSpacing: "-0.005em"
    fontVariation: "'wdth' 78"
  figure:
    fontFamily: "'Archivo Variable', Archivo, system-ui, sans-serif"
    fontSize: "28px"
    fontWeight: 700
    lineHeight: 1.15
    fontFeature: "'tnum' 1, 'lnum' 1"
  body:
    fontFamily: "'Archivo Variable', Archivo, system-ui, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 400
    lineHeight: 1.5
  body-sm:
    fontFamily: "'Archivo Variable', Archivo, system-ui, sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 400
    lineHeight: 1.45
  label:
    fontFamily: "'Archivo Variable', Archivo, system-ui, sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 650
    lineHeight: 1.45
    fontVariation: "'wdth' 78"
  wordmark:
    fontFamily: "'Archivo Variable', Archivo, system-ui, sans-serif"
    fontSize: "1.5rem"
    fontWeight: 850
    lineHeight: 1
    letterSpacing: "-0.01em"
    fontVariation: "'wdth' 70"
rounded:
  sm: "3px"
  md: "4px"
spacing:
  xs: "8px"
  sm: "12px"
  md: "16px"
  lg: "24px"
  xl: "32px"
components:
  button-primary:
    backgroundColor: "{colors.marigold}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    height: "36px"
    padding: "0 18px"
  button-primary-hover:
    backgroundColor: "{colors.marigold-deep}"
  button-default:
    backgroundColor: "{colors.column-white}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    height: "36px"
    padding: "0 18px"
  nav-link:
    textColor: "{colors.rail-text}"
    rounded: "{rounded.sm}"
    typography: "{typography.label}"
  nav-link-active:
    backgroundColor: "{colors.marigold}"
    textColor: "{colors.ink}"
  rail:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.rail-text}"
    width: "248px"
  section-card:
    backgroundColor: "{colors.column-white}"
    rounded: "{rounded.md}"
    padding: "16px"
  status-badge:
    rounded: "{rounded.sm}"
    typography: "{typography.label}"
  input:
    backgroundColor: "{colors.column-white}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
---

# Design System: TenMS

## Overview

**Creative North Star: "The To Let Column"**

TenMS is the classifieds page of a Kenyan daily put to work. A cool newsprint-grey ground carries white column panels. Type is near-black ink, and every entry leads with a bold condensed run-in key: a unit, an invoice number, an account number. A solid ink rail on the left works like a reversed section header. It is dense and calm, built for people who handle other people's money every day: the place a figure sits never changes, and the next step of the monthly cycle is the one marigold thing on screen.

Hierarchy comes from one variable family, Archivo, using width, weight and size. There are no decorative boxes, icon tiles or tinted cards. The system rejects the category default of a pale-blue SaaS admin with grey cards and icon tiles. Depth comes from the ground and panel tones and from hairline rules, with no lifted cards.

**Key Characteristics:**
- Newsprint ground, white column panels, ink type; ink rail with reversed type.
- One marigold spot colour, for pressable actions and the current selection only.
- Condensed bold (width 78%) for headings, run-in row keys, nav, badges and table heads; normal width for body text and figures.
- Money is tabular, right-aligned and formatted `KSh 19,000.00`. Credit balances print `KSh 500.00 CR`.
- Squared 4px corners, 1px hairlines, and a 2px ink rule over headline figures, like a boxed ad.
- Red, green and brown-orange are state colours only.

## Colors

The page is ink on newsprint. Marigold is the only spot colour, and state hues appear only when a record's state matters.

### Primary
- **Marigold** (marigold): fill for the one primary action, the active rail item, link underlines, row-key hover underlines and text selection (marigold-pale). Text on it is always ink. Hover deepens to Marigold Deep.

### Neutral
- **Ink** (ink): body text, headings, the light-scheme rail and auth aside, the focus ring, and the 2px rule under table heads and over stat figures.
- **Newsprint** (newsprint): the app ground behind panels, the top bar and the auth form column.
- **Column White** (column-white): SectionCard panels, table header cells and the sticky first column.
- **Hairline** (hairline): 1px panel borders, row dividers and section-head rules. **Field Border** (field-border) outlines inputs and default buttons.
- **Dimmed Ink** (dimmed-ink): descriptions, hints, table-head text and placeholders.
- **Rail Text / Rail Dim** (rail-text, rail-dim): reversed type on the ink rail. Group labels and the company name use Rail Dim.
- **Night set**: the dark scheme swaps the ground to night-ground, panels to night-panel, rules to night-rule, the rail to night-rail and text to night-ink. The focus ring becomes night-focus (marigold). Light variants of tinted colours become translucent tints of shade 5 (24% alpha, 30% for gray), with no near-black fills.

### State
- **Arrears Red** (arrears-red, night-arrears): debit money tone, arrears figures, and the reversed and suspended statuses. Error Red (error-red) marks form errors and destructive confirms.
- **Credit Green** (credit-green, night-credit): credit balances, plus the closed, matched and active statuses.
- **Warning Brown** (warning-brown): the unmatched and pending statuses.

### Named Rules
**The One Spot Rule.** Marigold appears only on something you can press or on the current selection. Each screen has exactly one filled marigold button. It is the next step of the cycle and sits last in the PageHeader actions.

**The Control Colour Rule.** Checkboxes, switches and tabs use the virtual colour `control`: ink (`dark`) in light, marigold in dark. They never borrow the action marigold on the light ground.

**The State-Only Rule.** Red, green and orange describe a record's state or a money tone. They never decorate.

## Typography

**Display / Body Font:** Archivo Variable, with the width axis (`@fontsource-variable/archivo/wdth.css`). Fallback: Archivo, system-ui, Segoe UI, Roboto.
**Mono:** ui-monospace, Cascadia Mono, Consolas (rarely used).

**Character:** It is one family that speaks in two widths. The condensed bold is the classified run-in voice and the normal width is the reading voice.

### Hierarchy
- **Display** (800, clamp 2.25–3.25rem, 1.02, width 72%): the auth-page statement only.
- **Wordmark** (850, 1.5rem, width 70%): "TenMS" in the rail. It drops to 20px in the mobile header.
- **Headline** (700, 1.5rem, 1.2, condensed): the PageHeader title, an h1 at h2 size. Headings use `text-wrap: balance`.
- **Title** (700, 1.0625rem, 1.3, condensed): the SectionCard heading (h2 at h4 size). Modal titles use the same voice at 1.0625rem.
- **Figure** (700, 28px, 1.15, tabular): the StatCard value; 24px under 36em, where StatCards stack one per row.
- **Body** (400, 0.9375rem, 1.5): forms and running text. Table cells and descriptions use body-sm (0.8125rem). Descriptions cap at 70ch.
- **Label** (650, 0.8125rem, condensed): table heads, StatCard labels and rail group labels (0.75rem). Badges use 650 at 0.75rem with +0.01em tracking. Nav items use 600 at 0.9688rem, 750 when active. Buttons and tabs use 600.

### Named Rules
**The Width-Not-Boxes Rule.** Hierarchy comes from width, weight and size of Archivo. Never add a coloured box, icon tile or rule to make something important.

**The Tabular Rule.** Every figure (money, counts, readings, dates in the top bar) uses tabular numerals. Money renders only through `Money`/`formatKsh` from 2-decimal strings, never floats.

**The No-Caps Rule.** Badges, labels and table heads are sentence case (`tt="none"`). There are no uppercase tracked kickers.

## Layout

- **Shell:** Mantine AppShell, `layout="alt"`. The ink rail is 248px wide and runs the full height. The top bar is 52px high on the newsprint ground, with a hairline bottom border. The top bar holds the date and time (from `sm` up), the scheme toggle and the user menu. Main padding is 16px at the base and 24px from `sm`. The content column is capped at 1200px and centred.
- **Rail order:** wordmark, company switcher (a Select when the user belongs to more than one company, otherwise the name in rail-dim), then Dashboard, Properties, Tenants, Meter readings, Billing, Invoices, Payments, Reports. The **Settings** group holds Company and Staff, plus Import for company admins. The **Platform** group holds Companies and shows to platform admins only. Groups are separated by a 12%-white hairline.
- **Tenant portal shell** (`PortalShell`, `/portal/*`): no rail. A 56px ink masthead (the rail turned sideways, rail tokens, marigold focus) holds the company name in condensed 750, the nav (Overview, Invoices, Payments, Water) from `sm` up with the current item as a marigold block, the scheme toggle and the account menu (company switcher when there are several companies, "Back office" for staff who are also tenants, log out). Below `sm` the nav moves to a 64px ink tab bar at the foot of the screen: four equal tabs, icon over a condensed label, at least 48px tall, the current one a marigold block. The footer is the TenMS wordmark in dimmed ink over a hairline. Pressable icons carry `tenms-tap` (44px minimum on phones). Values a tenant types into M-Pesa (PayBill, account number) sit beside a copy button.
- **Page anatomy:** a `PageHeader` (24px bottom margin), then one or more `SectionCard`s stacked at 24px (`Stack gap="lg"`). Nothing else sits on the ground except StatCard grids.
- **Spacing rhythm:** 8 / 12 / 16 / 24 / 32px (xs to xl). Panel padding is 16px and section heads are 12px × 16px.
- **Stat grids:** `SimpleGrid cols={{ base: 1, xs: 2, md: 4 }} spacing="lg"`. Cells reflow whole and never shrink a figure.
- **Forms:** `SimpleGrid cols={{ base: 1, sm: 2 }}` (or 3) inside a SectionCard.
- **Below 48em (`sm`):** the rail collapses behind a burger, and the header shows the wordmark at 20px. DataTables switch to stacked rows: one block per row, the first column as its run-in key, then label: value pairs, then the row actions, so nothing scrolls sideways at 360px. From `sm` up a table narrower than its `minWidth` (default 640) scrolls sideways inside the panel, with edge shadows only where content is hidden. Steppers drop their step labels and show "Step 2 of 4: …" instead. Auth pages stack the ink aside (compact) above the form.

## Elevation & Depth

The system is flat. Depth is tonal: a white panel on the newsprint ground, held by a 1px hairline. Panels, cards and tables carry no shadow. Shadows are reserved for things that float above the page.

### Shadow Vocabulary
- **Overlay md** (`0 4px 12px rgb(21 23 26 / 0.10), 0 1px 3px rgb(21 23 26 / 0.06)`): menus and popovers.
- **Overlay xl** (`0 18px 44px rgb(21 23 26 / 0.18), 0 4px 10px rgb(21 23 26 / 0.08)`): modals, over a 45% overlay with no blur.
- **Scroll edge** (a 10px radial ink gradient at 18%): the hidden-content cue on sideways-scrolling tables (`sm` and up).

### Named Rules
**The Flat Column Rule.** Panels never lift. If a surface needs separation, use the ground and panel tones and a hairline, not a shadow.

## Shapes

Corners are squared: 4px on buttons, inputs, panels, modals, menus and notifications, and 3px on badges, nav items and tooltips. Rules carry the structure. Use a 1px hairline between rows and around panels, a 1px ink rule under table heads, and a 2px ink rule over StatCard figures. Links are underlined in marigold, 2px thick with a 3px offset, and the underline turns ink on hover. The focus ring is a 2px solid outline offset 2px: ink in light, marigold on the rail and in dark.

## Components

Every back-office screen is assembled from the primitives in `frontend/src/ui` (`import { ... } from '../ui'`). Mantine components stay standard; the theme supplies their defaults.

### Buttons
- **Shape:** squared (4px), weight 600, no tracking.
- **Primary:** `variant="filled"` (the default) in marigold with ink text. Use one per screen.
- **Secondary / empty-state / modal cancel:** `variant="default"`, column white with a field-border outline.
- **Destructive confirms:** `confirmProps: { color: 'red' }` in the modal, never on the page.
- **ActionIcon:** defaults to `variant="subtle" color="gray"`.

### Inputs / Fields
Standard Mantine inputs on column white with a field-border outline and 4px corners. Focus shows the global 2px ink ring (marigold in dark). Errors use error-red. Selection controls use colour `control`.

### Navigation
Rail NavLinks have 3px corners and rail-text colour, with a hover of white at 8%. The active item is a marigold block with ink text at weight 750, with `aria-current="page"`. Icons are Tabler at 18px, stroke 1.75. The rail is ink in light and night-rail in dark.

### PageHeader
The top of every page: an optional back link, the title, a description, and actions at the right. Put the one filled action last.
```ts
{ title: ReactNode; description?: ReactNode; actions?: ReactNode; back?: { to: string; label: string } }
```
```tsx
<PageHeader title="Invoices" description="December 2026 billing run." back={{ to: '/billing', label: 'Billing' }} actions={<><Button variant="default">Export</Button><Button>Issue invoices</Button></>} />
```

### SectionCard
The white column panel. Its title renders as an h2 at h4 size above a hairline head rule. Use `flush` when the body is a DataTable.
```ts
{ title?: ReactNode; description?: ReactNode; actions?: ReactNode; flush?: boolean; children: ReactNode }
```
```tsx
<SectionCard title="Units" description="12 units, 3 vacant" actions={<Button variant="default" size="xs">Add unit</Button>} flush>{table}</SectionCard>
```

### StatCard
An unboxed headline figure under a 2px ink rule, on the ground. It holds a condensed label, a 28px tabular figure (24px on phones) and a dimmed hint. StatCard grids use 16px gaps on phones and 24px from `sm` up. `tone` colours the figure only when the state matters.
```ts
{ label: ReactNode; value: ReactNode; hint?: ReactNode; tone?: 'default' | 'debit' | 'credit' }
```
```tsx
<StatCard label="Arrears" value={<Money value="322200.00" />} tone="debit" hint="14 tenants" />
```

### Money
A KSh figure on the tabular grid. `value` is the API's 2-decimal string and never a float. With `kind="amount"` (the default), negatives print `-KSh 500.00` in the debit tone. With `kind="balance"`, a positive value is owed (ink) and a negative value is credit, printed `KSh 500.00 CR` in the credit tone. `kind="arrears"` is a balance whose owed amounts also print in the debit tone: use it in lists where arrears must stand out (the tenants list). It is inline by default and accepts any Mantine `TextProps`. Formatting goes through `formatKsh(value: string)` from `frontend/src/format.ts`; `toMoneyString(input)` normalises user input.
```ts
{ value: string; kind?: 'amount' | 'balance' | 'arrears'; inline?: boolean } & Omit<TextProps, 'children'>
```
```tsx
<NumTd><Money value={inv.balance} kind="balance" /></NumTd>
```

### StatusBadge
The single badge vocabulary for record states: light variant, 3px corners, condensed 650 in sentence case. Neutral (gray light) badges carry a 1px default-border hairline, because their tint matches the newsprint ground. An unknown status renders as a neutral gray badge with the raw text. `label` overrides the text and keeps the colour.
```ts
{ status: KnownStatus | string; label?: string }
```
| status | label | colour |
|---|---|---|
| draft | Draft | gray |
| open | Open | dark, **outline** |
| closed | Closed | green |
| void | Void | gray, struck through |
| matched | Matched | green |
| unmatched | Unmatched | orange |
| reversed | Reversed | red |
| duplicate | Duplicate | gray |
| invalid | Invalid | red |
| active | Active | green |
| ended | Ended | gray |
| inactive | Inactive | gray |
| pending | Pending | orange |
| suspended | Suspended | red |
| archived | Archived | gray |
| issued | Issued | green |
| preview | Preview | gray |
| committed | Imported | green |
| rolled_back | Rolled back | gray |
| ready | Ready | green |
| no_reading | No new reading | orange |
| no_previous_reading | No previous reading | orange |
| lower_than_previous | Lower than previous | orange |
| unusual_jump | Unusual jump | orange |
| recorded | Recorded | green |
| failed | Failed | red |

The states group into invoices (draft, open, closed, void), payments (matched, unmatched, reversed), statement import rows (matched, unmatched, duplicate, invalid), tenancies, staff and companies (active, ended, inactive, pending, suspended), properties and units (archived), billing runs (draft, issued), portfolio imports (preview, committed, rolled_back) with their rows (ready, invalid), and M-Pesa callbacks (recorded, duplicate, failed, pending). The orange flags (no_reading, no_previous_reading, lower_than_previous, unusual_jump) mark a meter reading or water line for staff to check before issuing. To add a state, extend the map in `StatusBadge.tsx`. Never style a one-off badge.
```tsx
<StatusBadge status={payment.status} />
```

### EmptyState
A centred empty list or empty filter result that teaches the next step. It shows an optional 20px Tabler icon in dimmed ink, a condensed 700 title and a description capped at 52ch. Its action is always `variant="default"`. Use it inside a SectionCard or a table cell, never on the bare ground.
```ts
{ title: string; description?: ReactNode; action?: ReactNode; icon?: ReactNode }
```
```tsx
<EmptyState icon={<IconUsers size={20} stroke={1.75} />} title="No tenants yet" description="Enrol a tenant into a vacant unit to start billing." action={<Button variant="default">New tenant</Button>} />
```

### DataTable, RowKey, Dash, TableSkeleton
The standard list. Pages describe columns once; DataTable renders them two ways.
- **Table (`sm` and up):** sticky header, condensed dimmed head text over a 1px ink rule, hairline rows, a hover tint (gray-0, dark-5 at night), tabular figures. Numeric columns are right-aligned (NumTh/NumTd, used internally). Below `minWidth` it scrolls sideways with edge shadows.
- **Stacked rows (below `sm`):** a `<ul>` of row blocks split by hairlines. The first column leads, unlabelled (put the RowKey there). Every other column is a `dt`/`dd` pair: the label in condensed 650 dimmed ink on the left, the value right-aligned on the right. Columns with `hideOnMobile` are left out; columns with `mobileOnly` appear only here (a statement shows one signed Amount on phones in place of its Charges and Credits columns). Columns with `hideLabel` (row actions) sit unlabelled, right-aligned, at the foot of the block.

Place it in `<SectionCard flush>`. Order columns by importance: identity first, then the figure that matters (balance, amount), then context, then actions.
```ts
DataColumn<T>: { key: string; label: string; render: (row: T) => ReactNode; numeric?: boolean; hideOnMobile?: boolean; mobileOnly?: boolean; hideLabel?: boolean; width?: number | string }
DataTable<T>: { columns: DataColumn<T>[]; rows: T[]; rowKey: (row: T) => Key; caption?: string; minWidth?: number /* 640 */; maxHeight?: number; layout?: 'auto' | 'table' | 'stacked' /* auto */ }
RowKey: { children: ReactNode; to?: string }   // condensed 700; with `to` a Link whose marigold underline grows on hover
Dash: {}                                       // dimmed em dash for an empty cell
TableSkeleton: { rows?: number /* 4 */; cols?: number /* 4 */ }
useIsPhone(): boolean                          // below `sm`; the same switch DataTable uses
```
`caption` names the table (visually hidden) and the stacked list (`aria-label`); always pass it. `layout="table"` forces the table for small fixed lists that already fit a phone (a two-column invoice preview).
```tsx
const columns: DataColumn<InvoiceRow>[] = [
  { key: 'number', label: 'Invoice', render: (i) => <RowKey to={`/invoices/${i.id}`}>{i.number}</RowKey> },
  { key: 'tenant', label: 'Tenant', render: (i) => i.tenant_name },
  { key: 'status', label: 'Status', render: (i) => <StatusBadge status={i.status} /> },
  { key: 'total', label: 'Amount', numeric: true, render: (i) => <Money value={i.total} />, hideOnMobile: true },
  { key: 'due', label: 'Balance', numeric: true, render: (i) => <Money value={i.balance_due} kind="balance" /> },
]
<SectionCard title="Invoices" flush>
  {isLoading ? <TableSkeleton cols={5} /> : rows.length === 0 ? <EmptyState title="No invoices this period" /> : (
    <DataTable caption="Invoices" minWidth={720} rows={rows} rowKey={(i) => i.id} columns={columns} />
  )}
</SectionCard>
```

### Stepper
Multi-step forms (enrol tenant) sit in one SectionCard: a `Stepper` in `color="control"`, the step's fields, then Back (`variant="default"`) and Next or the final submit (the screen's one filled button) in a row at the foot. Validate each step before moving on, and only allow clicking back to earlier steps.

### ComingSoonPage
`<ComingSoonPage title="Payments" />` is a PageHeader over a SectionCard holding an hourglass EmptyState. Every rail route that is not built yet uses it until its page ships.

### Auth pages (AuthShell)
A two-column grid: an ink aside (minmax 320px, 5fr) holding the wordmark, the display statement and a ruled feature list, and a 7fr newsprint form column. Below 48em the aside stacks above the form in compact form. The submit button is the full-width marigold primary.

## Do's and Don'ts

### Do:
- **Do** build every page as a PageHeader followed by SectionCards, with StatCard grids as the only thing allowed directly on the ground.
- **Do** keep exactly one filled marigold button per screen: the next step of the cycle, last in the PageHeader actions. Secondary, empty-state and cancel actions use `variant="default"`.
- **Do** put money in `NumTd` through `Money`, right-aligned with tabular figures, and head the column with `NumTh`.
- **Do** lead every row with its identity in `RowKey` (unit, invoice no., account no.), and give it `to` when the row has a detail page.
- **Do** show loading lists with `TableSkeleton` sized to the coming table.
- **Do** use `color="control"` (the theme default for Checkbox, Switch and Tabs) for selection controls.
- **Do** check every screen at 360px: DataTables become stacked rows with nothing scrolling sideways, and stat grids reflow in whole cells.

### Don't:
- **Don't** nest a SectionCard inside another SectionCard.
- **Don't** use spinners or Loader for list and table loading.
- **Don't** use marigold for decoration, headings, icons or non-pressable highlights, or for checkbox and switch fills on the light ground.
- **Don't** add shadows to panels or cards, or put icon tiles, tinted stat boxes or pale-blue SaaS cards on the ground.
- **Don't** add uppercase tracked kickers or eyebrows above titles.
- **Don't** format money by hand or through floats. Use `Money` or `formatKsh` only.
- **Don't** invent badge colours outside the StatusBadge map.
- **Don't** hand-build tables with `<Table>` for lists: use DataTable columns so the phone layout comes for free. Use `hideOnMobile` sparingly, for secondary context, never for the row's deciding figure (balance, amount due) or its action.
