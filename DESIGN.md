---
name: TenMS
description: A calm slate-and-white back office for Kenyan landlords and agents who handle other people's money every day.
colors:
  slate: "#405267"
  slate-deep: "#374759"
  slate-mist: "#B9C4D2"
  slate-pale: "#DCE2EA"
  ink: "#15171A"
  page-white: "#FFFFFF"
  table-head: "#F7F8FA"
  hairline: "#DADDE1"
  field-border: "#C5C9CF"
  dimmed-ink: "#575D65"
  rail-text: "#F1F3F6"
  arrears-red: "#A01F15"
  error-red: "#B42318"
  credit-green: "#196B44"
  warning-brown: "#B54708"
  night-ground: "#1C1E22"
  night-panel: "#25282D"
  night-rule: "#41454A"
  night-rail: "#1A222B"
  night-ink: "#D9DBD6"
  night-dimmed: "#959A92"
  night-primary: "#627589"
  night-focus: "#93A3B7"
  night-arrears: "#F28B80"
  night-credit: "#74C197"
typography:
  display:
    fontFamily: "'Archivo Variable', Archivo, system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"
    fontSize: "clamp(2.25rem, 3.4vw, 3.25rem)"
    fontWeight: 750
    lineHeight: 1.08
    letterSpacing: "-0.035em"
  headline:
    fontFamily: "'Archivo Variable', Archivo, system-ui, sans-serif"
    fontSize: "1.625rem"
    fontWeight: 650
    lineHeight: 1.25
    letterSpacing: "-0.02em"
  title:
    fontFamily: "'Archivo Variable', Archivo, system-ui, sans-serif"
    fontSize: "1.0625rem"
    fontWeight: 650
    lineHeight: 1.3
    letterSpacing: "-0.02em"
  figure:
    fontFamily: "'Archivo Variable', Archivo, system-ui, sans-serif"
    fontSize: "1.75rem"
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: "-0.02em"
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
    fontSize: "0.75rem"
    fontWeight: 600
    lineHeight: 1.4
  nav:
    fontFamily: "'Archivo Variable', Archivo, system-ui, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 550
    lineHeight: 1.4
  wordmark:
    fontFamily: "'Archivo Variable', Archivo, system-ui, sans-serif"
    fontSize: "1.375rem"
    fontWeight: 800
    lineHeight: 1
    letterSpacing: "-0.035em"
rounded:
  xs: "4px"
  sm: "6px"
  md: "8px"
  lg: "12px"
  xl: "16px"
spacing:
  xs: "8px"
  sm: "12px"
  md: "16px"
  lg: "24px"
  xl: "32px"
components:
  button-primary:
    backgroundColor: "{colors.slate}"
    textColor: "{colors.page-white}"
    rounded: "{rounded.md}"
    height: "36px"
    padding: "0 18px"
  button-primary-hover:
    backgroundColor: "{colors.slate-deep}"
  button-default:
    backgroundColor: "{colors.page-white}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    height: "36px"
    padding: "0 18px"
  nav-link:
    textColor: "{colors.slate-pale}"
    rounded: "{rounded.md}"
    typography: "{typography.nav}"
  nav-link-active:
    backgroundColor: "rgb(255 255 255 / 0.16)"
    textColor: "{colors.page-white}"
  rail:
    backgroundColor: "{colors.slate}"
    textColor: "{colors.rail-text}"
    width: "248px"
  section-card:
    backgroundColor: "{colors.page-white}"
    rounded: "{rounded.lg}"
    padding: "16px"
  stat-card:
    backgroundColor: "{colors.page-white}"
    rounded: "{rounded.lg}"
    padding: "16px 18px"
  table-head:
    backgroundColor: "{colors.table-head}"
    textColor: "{colors.dimmed-ink}"
    typography: "{typography.label}"
  status-badge:
    rounded: "{rounded.xl}"
    typography: "{typography.label}"
  input:
    backgroundColor: "{colors.page-white}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
---

# Design System: TenMS

## Overview

**Creative North Star: "The Slate Ledger"**

TenMS is a clean ledger kept in slate. A white page carries white cards held by a hairline and the faintest slate-tinted shadow. A solid slate sidebar runs down the left, and slate is also the one colour that means "press here" or "you are here". Type is near-black ink in a single Archivo family at normal width, with hierarchy from weight and size. It is dense and calm, built for people who handle other people's money every day: the place a figure sits never changes, and the next step of the monthly cycle is the one filled slate button on screen.

Depth is soft and quiet. Cards lift by one pixel of shadow, menus and modals lift further, and nothing glows. Corners are gently rounded (8px controls, 12px cards) and badges are pills. Colour beyond slate and the greys is reserved for a record's state: red, green and orange only ever describe money or status.

**Key Characteristics:**
- White page, white cards with a 1px hairline, 12px corners and a soft slate-tinted shadow; a solid slate sidebar with reversed type.
- Slate is the single accent: the filled primary button, the active nav pill, selection controls and the focus ring.
- One Archivo family at normal width; hierarchy from weight (550 to 800) and size, with tight negative tracking on headings and figures.
- Money is tabular, right-aligned and formatted `KSh 19,000.00`. Credit balances print `KSh 500.00 CR`.
- Pill badges, 8px controls, quiet grey table heads on a pale strip.
- Red, green and brown-orange are state colours only.

## Colors

The page is ink on white with one cool slate accent. State hues appear only when a record's state matters.

### Primary
- **Slate** (slate, #405267): the filled primary button, the light-scheme sidebar, the auth aside and portal masthead, selection controls (Checkbox, Switch, Tabs, Stepper via `control`), the focus ring and the "collected" chart series. Text on it is white. Hover deepens to **Slate Deep** (#374759). In the dark scheme the filled shade is **Night Primary** (#627589, shade 4) and the focus ring is **Night Focus** (#93A3B7).
- **Slate Pale** (#DCE2EA): inactive nav text, rail group labels and the single-company name on the sidebar (rail-dim), and the text-selection highlight (under slate-9 text).
- **Slate Mist** (#B9C4D2): the "billed" chart series beside collected slate.

### Neutral
- **Ink** (#15171A): body text, headings, anchors and RowKeys.
- **Page White** (#FFFFFF): the page ground, the top bar (translucent), cards, inputs and default buttons.
- **Table Head** (#F7F8FA): the strip behind table header cells.
- **Hairline** (#DADDE1): card and section borders, section-head rules, row dividers, the top-bar bottom border. **Field Border** (#C5C9CF) outlines inputs, default buttons and neutral badges.
- **Dimmed Ink** (#575D65): descriptions, hints, table-head text, stat labels and placeholders.
- **Rail Text** (#F1F3F6): hover and active nav text, the wordmark and reversed type on the sidebar.
- **Night set**: the dark scheme puts the ground on night-ground, cards on night-panel, rules on night-rule, the sidebar on night-rail (slate-9) and text on night-ink. Light variants of tinted colours become translucent tints of shade 5 (24% alpha, 30% for gray), never near-black fills.

### State
- **Arrears Red** (arrears-red, night-arrears): the debit money tone, arrears figures, and the reversed, invalid, suspended and failed statuses. **Error Red** (error-red) marks form errors and destructive confirms.
- **Credit Green** (credit-green, night-credit): credit balances, plus the closed, matched, active, issued and recorded statuses.
- **Warning Brown** (warning-brown): the unmatched and pending statuses and the meter-reading flags.

### Named Rules
**The One Filled Button Rule.** Each screen has exactly one filled slate button. It is the next step of the cycle and sits last in the PageHeader actions. Everything else is `variant="default"`, subtle or a link.

**The Control Colour Rule.** Checkboxes, switches, tabs and steppers use the virtual colour `control`, which resolves to slate in both schemes, so selection always speaks in the primary colour.

**The State-Only Rule.** Red, green and orange describe a record's state or a money tone. They never decorate.

## Typography

**Display / Body Font:** Archivo Variable (`@fontsource-variable/archivo`). Fallback: Archivo, system-ui, -apple-system, Segoe UI, Roboto.
**Mono:** ui-monospace, Cascadia Mono, Consolas (rarely used).

**Character:** One sturdy grotesque at its normal width. Weight and size carry the hierarchy; headings and figures tighten their tracking (-0.02em) so they sit compact without condensing.

### Hierarchy
- **Display** (750, clamp 2.25–3.25rem, 1.08, -0.035em): the auth-page statement only.
- **Wordmark** (800, 1.375rem, -0.035em): "TenMS" in the sidebar. 20px in the mobile header, 16px dimmed in the portal footer.
- **Headline** (650, 1.625rem, 1.25, -0.02em): the PageHeader title, an h1 at h2 size. Headings use `text-wrap: balance`.
- **Title** (650, 1.0625rem, 1.3, -0.02em): the SectionCard heading (h2 at h4 size). Modal titles use the same voice (650, 1.0625rem, -0.015em).
- **Figure** (700, 1.75rem, 1.15, -0.02em, tabular): the StatCard value; 1.5rem below 36em, where StatCards stack one per row.
- **Body** (400, 0.9375rem, 1.5): forms and running text. Table cells and descriptions use body-sm (0.8125rem). Descriptions cap at 70ch.
- **Label** (600, 0.75rem): table heads (dimmed), badges (no tracking) and rail group labels. Stat labels use 550 at 0.8125rem dimmed. Nav items use 550 at 0.9375rem, 650 when active. Buttons, tabs and RowKeys use 600.

### Named Rules
**The Weight-and-Size Rule.** Hierarchy comes from the weight and size of one Archivo family at normal width. Never condense type, never add a second display face, and never use a coloured box or icon tile to make something important.

**The Tabular Rule.** Every figure (money, counts, readings, dates in the top bar) uses tabular numerals. Money renders only through `Money`/`formatKsh` from 2-decimal strings, never floats.

**The No-Caps Rule.** Badges, labels and table heads are sentence case (`tt="none"`). There are no uppercase tracked kickers or eyebrows.

## Layout

- **Shell:** Mantine AppShell, `layout="alt"`. The slate sidebar is 248px wide and runs the full height. The top bar is 52px, translucent white (85% ground with `saturate(1.4) blur(10px)`) with a hairline bottom border; it holds the date and time (from `sm` up), the scheme toggle and the user menu. Main padding is 16px at the base and 24px from `sm`. The content column is capped at 1200px and centred.
- **Sidebar order:** wordmark, company switcher (a Select on a 6%-white field when the user belongs to more than one company, otherwise the name in rail-dim), then Dashboard, Properties, Tenants, Meter readings, Billing, Invoices, Payments, Reports. The **Settings** group holds Company and Staff, plus Import for company admins. The **Platform** group holds Companies and shows to platform admins only. Group labels are small 600 rail-dim text with 20px above.
- **Tenant portal shell** (`PortalShell`, `/portal/*`): no sidebar. A 56px slate masthead (the sidebar turned sideways, rail tokens, white focus ring) holds the company name (700, 1.0625rem) or its logo on a white 6px plate, the nav (Overview, Invoices, Payments, Water) from `sm` up with the current item as a 16%-white pill, the scheme toggle and the account menu. Below `sm` the nav moves to a 64px slate tab bar at the foot of the screen: four equal tabs, icon over a 650 label, at least 48px tall, the current one a 16%-white pill. The footer is the TenMS wordmark in dimmed ink over a hairline. Pressable icons carry `tenms-tap` (44px minimum on phones). Values a tenant types into M-Pesa (PayBill, account number) sit beside a copy button.
- **Page anatomy:** a `PageHeader` (24px bottom margin), then one or more `SectionCard`s stacked at 24px (`Stack gap="lg"`). Nothing else sits on the ground except StatCard grids.
- **Spacing rhythm:** 8 / 12 / 16 / 24 / 32px (xs to xl). Card padding is 16px and section heads are 12px × 16px.
- **Stat grids:** `SimpleGrid cols={{ base: 1, xs: 2, md: 4 }} spacing="lg"`. Cells reflow whole and never shrink a figure.
- **Forms:** `SimpleGrid cols={{ base: 1, sm: 2 }}` (or 3) inside a SectionCard; settings forms cap at 760px.
- **Below 48em (`sm`):** the sidebar collapses behind a burger and the header shows the wordmark at 20px. DataTables switch to stacked rows: one block per row, the first column as its lead, then label: value pairs, then the row actions, so nothing scrolls sideways at 360px. From `sm` up a table narrower than its `minWidth` (default 640) scrolls sideways inside the card, with edge shadows only where content is hidden. Steppers drop their step labels and show "Step 2 of 4: …" instead. Auth pages stack the slate aside (compact) above the form.

## Elevation & Depth

The system is softly lifted. In-page surfaces (cards, StatCards, Paper, notifications) sit one step up: a 1px hairline plus the `xs` shadow. Floating surfaces lift further: menus and popovers at `md`, modals at `xl` over a 35% overlay with a 3px blur. Every shadow is tinted with deep slate (`rgb(36 47 59)`), never pure black.

### Shadow Vocabulary
- **xs** (`0 1px 2px rgb(36 47 59 / 0.05)`): SectionCards, StatCards and Paper at rest.
- **sm** (`0 1px 2px rgb(36 47 59 / 0.04), 0 2px 6px rgb(36 47 59 / 0.05)`): available for small raised elements; rarely used.
- **md** (`0 4px 14px rgb(36 47 59 / 0.08), 0 1px 3px rgb(36 47 59 / 0.05)`): menus and popovers.
- **lg** (`0 12px 32px rgb(36 47 59 / 0.12), 0 2px 6px rgb(36 47 59 / 0.05)`): large floating panels.
- **xl** (`0 20px 48px rgb(36 47 59 / 0.16), 0 4px 10px rgb(36 47 59 / 0.06)`): modals.
- **Scroll edge** (a 10px radial gradient at 18%): the hidden-content cue on sideways-scrolling tables (`sm` and up).

### Named Rules
**The Soft Lift Rule.** In-page cards always pair a hairline border with the `xs` shadow and never go higher; stronger shadows belong only to things that float above the page. Shadows stay slate-tinted and never animate on hover.

## Shapes

Corners are gently rounded: 8px (`md`, the default) on buttons, inputs, nav items, menus, popovers, tooltips and segmented controls; 12px (`lg`) on SectionCards, StatCards, Paper, modals and notifications; 6px on the portal logo plate; badges are full pills (`xl`). A 1px hairline separates rows, section heads and the top bar. Anchors are underlined at all times, 1px thick with a 3px offset, in currentColor at 35%, turning solid on hover. RowKey links grow a 1px currentColor underline on hover and focus. The focus ring is a 2px solid outline offset 2px: slate in light, night-focus in dark, white on the sidebar and portal bars.

## Components

Every back-office screen is assembled from the primitives in `frontend/src/ui` (`import { ... } from '../ui'`). Mantine components stay standard; the theme supplies their defaults.

### Buttons
- **Shape:** 8px corners, weight 600, no tracking, 36px tall.
- **Primary:** `variant="filled"` (the default) in slate with white text; hover Slate Deep. Use one per screen.
- **Secondary / empty-state / modal cancel:** `variant="default"`, white with a field-border outline.
- **Destructive confirms:** `confirmProps: { color: 'red' }` in the modal, never on the page.
- **ActionIcon:** defaults to `variant="subtle" color="gray"`.

### Inputs / Fields
Standard Mantine inputs on white with a field-border outline and 8px corners. Focus shows the global 2px slate ring, plus a 3px halo of the primary colour at 18% around the field. Errors use error-red. Selection controls use colour `control` (slate).

### Navigation
Sidebar NavLinks have 8px corners and rail-dim (slate-pale) text at 550, with 2px between items. Hover lays 8% white under the item and lifts the text to rail-text. The active item is a 16%-white pill with a 1px inset 8%-white edge, white text at 650 and `aria-current="page"`. Icons are Tabler at 18px, stroke 1.75. The sidebar is slate in light and slate-9 (night-rail) in dark, where it gains a night-rule right border. The wordmark sits beside a 30px logo mark: a white tile with 8px corners carrying the Tabler building-community glyph in slate-6. In the top bar, the account menu shows the user's initials in a light slate Avatar.

### Motion
There is one authored moment: on every route change the page content (`.tenms-page`) fades up from 6px below over 260ms on an expo ease-out. Menus and popovers pop in over 150ms. Transitions elsewhere are 150ms colour changes only, and `prefers-reduced-motion` turns them all off.

### PageHeader
The top of every page: an optional back link (dimmed, underline on hover), the title, a description, and actions at the right. Put the one filled action last.
```ts
{ title: ReactNode; description?: ReactNode; actions?: ReactNode; back?: { to: string; label: string } }
```
```tsx
<PageHeader title="Invoices" description="December 2026 billing run." back={{ to: '/billing', label: 'Billing' }} actions={<><Button variant="default">Export</Button><Button>Issue invoices</Button></>} />
```

### SectionCard
The white card: 1px hairline, 12px corners, `xs` shadow, content clipped. Its title renders as an h2 at h4 size above a hairline head rule. Use `flush` when the body is a DataTable.
```ts
{ title?: ReactNode; description?: ReactNode; actions?: ReactNode; flush?: boolean; children: ReactNode }
```
```tsx
<SectionCard title="Units" description="12 units, 3 vacant" actions={<Button variant="default" size="xs">Add unit</Button>} flush>{table}</SectionCard>
```

### StatCard
A headline figure on its own white card (hairline, 12px corners, `xs` shadow, 16px × 18px padding, full cell height). It holds a dimmed 550 label, a 1.75rem tabular figure (1.5rem on phones) and a dimmed hint. `tone` colours the figure only when the state matters.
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
The single badge vocabulary for record states: a pill in the light variant, 600 at 0.75rem in sentence case. Neutral (gray light) badges carry a 1px field-border hairline so their pale tint stays visible on white. An unknown status renders as a neutral gray badge with the raw text. `label` overrides the text and keeps the colour.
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
A centred empty list or empty filter result that teaches the next step. It shows an optional 20px Tabler icon in dimmed ink, a 700 title at 1.0625rem and a description capped at 52ch. Its action is always `variant="default"`. Use it inside a SectionCard or a table cell, never on the bare ground.
```ts
{ title: string; description?: ReactNode; action?: ReactNode; icon?: ReactNode }
```
```tsx
<EmptyState icon={<IconUsers size={20} stroke={1.75} />} title="No tenants yet" description="Enrol a tenant into a vacant unit to start billing." action={<Button variant="default">New tenant</Button>} />
```

### DataTable, RowKey, Dash, TableSkeleton
The standard list. Pages describe columns once; DataTable renders them two ways.
- **Table (`sm` and up):** sticky header, small 600 dimmed head text on the #F7F8FA strip over a hairline, 10px row padding, hairline rows, a hover tint (gray-0, dark-5 at night), tabular figures. Numeric columns are right-aligned (NumTh/NumTd, used internally). Below `minWidth` it scrolls sideways with edge shadows.
- **Stacked rows (below `sm`):** a `<ul>` of row blocks split by hairlines. The first column leads, unlabelled (put the RowKey there). Every other column is a `dt`/`dd` pair: the label in 600 dimmed ink on the left, the value right-aligned on the right. Columns with `hideOnMobile` are left out; columns with `mobileOnly` appear only here (a statement shows one signed Amount on phones in place of its Charges and Credits columns). Columns with `hideLabel` (row actions) sit unlabelled, right-aligned, at the foot of the block.

Place it in `<SectionCard flush>`. Order columns by importance: identity first, then the figure that matters (balance, amount), then context, then actions.
```ts
DataColumn<T>: { key: string; label: string; render: (row: T) => ReactNode; numeric?: boolean; hideOnMobile?: boolean; mobileOnly?: boolean; hideLabel?: boolean; width?: number | string }
DataTable<T>: { columns: DataColumn<T>[]; rows: T[]; rowKey: (row: T) => Key; caption?: string; minWidth?: number /* 640 */; maxHeight?: number; layout?: 'auto' | 'table' | 'stacked' /* auto */ }
RowKey: { children: ReactNode; to?: string }   // 600 ink; with `to` a Link whose 1px underline grows on hover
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

### Overlays
Modals: 12px corners, `xl` shadow, 35% overlay with a 3px blur, 650 title. Menus and popovers: 8px corners, `md` shadow, a 150ms pop transition. Tooltips: dark, 8px corners, with an arrow, after 300ms. Notifications: 12px corners with a border.

### Stepper
Multi-step forms (enrol tenant) sit in one SectionCard: a `Stepper` in `color="control"`, the step's fields, then Back (`variant="default"`) and Next or the final submit (the screen's one filled button) in a row at the foot. Validate each step before moving on, and only allow clicking back to earlier steps.

### ComingSoonPage
`<ComingSoonPage title="Payments" />` is a PageHeader over a SectionCard holding an hourglass EmptyState. Every sidebar route that is not built yet uses it until its page ships.

### Auth pages (AuthShell)
A two-column grid: a slate aside (minmax 320px, 5fr) holding the wordmark, the display statement and a feature list ruled in 30% / 14% white, and a 7fr white form column (form capped at 400px). Below 48em the aside stacks above the form in compact form. The submit button is the full-width slate primary.

## Do's and Don'ts

### Do:
- **Do** build every page as a PageHeader followed by SectionCards, with StatCard grids as the only thing allowed directly on the ground.
- **Do** keep exactly one filled slate button per screen: the next step of the cycle, last in the PageHeader actions. Secondary, empty-state and cancel actions use `variant="default"`.
- **Do** give every in-page card a 1px hairline, 12px corners and the `xs` slate-tinted shadow (SectionCard, StatCard and Paper already do).
- **Do** put money in `NumTd` through `Money`, right-aligned with tabular figures, and head the column with `NumTh`.
- **Do** lead every row with its identity in `RowKey` (unit, invoice no., account no.), and give it `to` when the row has a detail page.
- **Do** show loading lists with `TableSkeleton` sized to the coming table.
- **Do** use `color="control"` (the theme default for Checkbox, Switch and Tabs) for selection controls.
- **Do** check every screen at 360px: DataTables become stacked rows with nothing scrolling sideways, and stat grids reflow in whole cells.

### Don't:
- **Don't** nest a SectionCard inside another SectionCard.
- **Don't** use spinners or Loader for list and table loading.
- **Don't** add a second accent colour; marigold and other brand hues are not part of the UI.
- **Don't** raise in-page cards above the `xs` shadow, use black shadows, or animate a lift on hover.
- **Don't** fill cards with tinted backgrounds or put icon tiles beside figures.
- **Don't** condense type (`font-stretch`) or add uppercase tracked kickers or eyebrows above titles.
- **Don't** format money by hand or through floats. Use `Money` or `formatKsh` only.
- **Don't** invent badge colours outside the StatusBadge map.
- **Don't** hand-build tables with `<Table>` for lists: use DataTable columns so the phone layout comes for free. Use `hideOnMobile` sparingly, for secondary context, never for the row's deciding figure (balance, amount due) or its action.
