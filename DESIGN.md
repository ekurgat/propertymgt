---
name: TenMS
description: A calm slate-and-white back office for Kenyan landlords and agents who handle other people's money every day.
colors:
  slate: "#334155"
  slate-deep: "#1E293B"
  rail: "#FFFFFF"
  rail-active: "#EDFAF6"
  slate-mist: "#CBD5E1"
  slate-pale: "#E2E8F0"
  ink: "#0F172A"
  page-grey: "#F7F8FA"
  card-white: "#FFFFFF"
  subtle: "#F1F3F6"
  hairline: "#E6E9EE"
  field-border: "#C5CCD6"
  dimmed-ink: "#5F6B7C"
  rail-text: "#F1F5F9"
  chart-billed: "#C9D3E0"
  chart-collected: "#0B8A74"
  collected-teal: "#0F766E"
  draft-amber: "#B45309"
  action-orange: "#B54708"
  unmatched-tint: "#FFF7ED"
  brand: "#0A6F5F"
  brand-hover: "#0B584D"
  brand-tint: "#EDFAF6"
  link: "#0A6F5F"
  arrears-red: "#A01F15"
  error-red: "#B42318"
  credit-green: "#196B44"
  night-ground: "#1A1B1E"
  night-panel: "#25262B"
  night-subtle: "#2C2E33"
  night-rule: "#373A40"
  night-ink: "#C1C2C5"
  night-dimmed: "#909296"
  night-primary: "#64748B"
  night-focus: "#94A3B8"
  night-arrears: "#F28B80"
  night-credit: "#74C197"
  night-link: "#60A5FA"
  night-chart-billed: "#55657A"
  night-chart-collected: "#B8C4D4"
typography:
  display:
    fontFamily: "'Geist Variable', Geist, system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"
    fontSize: "clamp(2.25rem, 3.4vw, 3.25rem)"
    fontWeight: 750
    lineHeight: 1.08
    letterSpacing: "-0.035em"
  headline:
    fontFamily: "'Geist Variable', Geist, system-ui, sans-serif"
    fontSize: "1.625rem"
    fontWeight: 650
    lineHeight: 1.25
    letterSpacing: "-0.02em"
  title:
    fontFamily: "'Geist Variable', Geist, system-ui, sans-serif"
    fontSize: "1.0625rem"
    fontWeight: 650
    lineHeight: 1.3
    letterSpacing: "-0.02em"
  figure:
    fontFamily: "'Geist Variable', Geist, system-ui, sans-serif"
    fontSize: "1.75rem"
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: "-0.02em"
    fontFeature: "'tnum' 1, 'lnum' 1"
  body:
    fontFamily: "'Geist Variable', Geist, system-ui, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 400
    lineHeight: 1.5
  body-sm:
    fontFamily: "'Geist Variable', Geist, system-ui, sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 400
    lineHeight: 1.45
  label:
    fontFamily: "'Geist Variable', Geist, system-ui, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 600
    lineHeight: 1.4
  nav:
    fontFamily: "'Geist Variable', Geist, system-ui, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 550
    lineHeight: 1.4
  wordmark:
    fontFamily: "'Geist Variable', Geist, system-ui, sans-serif"
    fontSize: "1.375rem"
    fontWeight: 800
    lineHeight: 1
    letterSpacing: "-0.035em"
rounded:
  xs: "4px"
  sm: "6px"
  md: "8px"
  lg: "14px"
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
    textColor: "#FFFFFF"
    rounded: "{rounded.md}"
    height: "36px"
    padding: "0 18px"
  button-primary-hover:
    backgroundColor: "{colors.slate-deep}"
  button-default:
    backgroundColor: "{colors.card-white}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    height: "36px"
    padding: "0 18px"
  nav-link:
    textColor: "{colors.rail-text}"
    rounded: "{rounded.md}"
    typography: "{typography.nav}"
  nav-link-active:
    backgroundColor: "{colors.rail-active}"
    textColor: "#FFFFFF"
  rail:
    backgroundColor: "{colors.slate}"
    textColor: "{colors.rail-text}"
    width: "256px"
  top-bar:
    backgroundColor: "rgb(255 255 255 / 0.95)"
    height: "64px"
  section-card:
    backgroundColor: "{colors.card-white}"
    rounded: "{rounded.lg}"
    padding: "16px"
  stat-card:
    backgroundColor: "{colors.card-white}"
    rounded: "{rounded.lg}"
    padding: "20px"
  table-head:
    backgroundColor: "{colors.subtle}"
    textColor: "{colors.dimmed-ink}"
    typography: "{typography.label}"
  segmented:
    backgroundColor: "{colors.subtle}"
    rounded: "{rounded.md}"
    padding: "4px"
  status-badge:
    rounded: "{rounded.xl}"
    typography: "{typography.label}"
  input:
    backgroundColor: "{colors.card-white}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
---

# Design System: TenMS

## Overview

**Creative North Star: "The Slate Ledger"**

**Revision 2026-12-08 (owner request): light sidebar, brand accent, new typeface.** Where older wording below disagrees, this paragraph wins. The app is light by default (`defaultColorScheme="light"`; the top-bar toggle still offers dark). The sidebar, the auth aside and the phone tab bar are light: a white panel with a hairline edge, ink labels (#2E3948), dimmed icons, and a quiet grey hover; the current item sits on the brand tint (#EDFAF6) with brand-deep text (#0B584D) and a 1px brand-200 inset ring. In dark they are the page's own dark panel (#1A1B1E) with a translucent brand tint. The auth aside carries the navy logo on a soft brand-tint-to-white gradient. The single accent is **Brand Teal**, the teal line of the TenMS logo (`brand` tuple; filled shade 7 #0A6F5F with white text at 6:1, hover shade 8 #0B584D; dark scheme fills with shade 5 #14A88D). It is the primary colour: the one filled button, selection controls (`control`), the focus ring, input focus halo, text selection, CardLinks (`--tenms-link`, replacing link blue) and the "collected" chart series (#0B8A74). Slate stays as ink: avatars, neutral bars and dark surfaces. The typeface is **Geist Variable** (`@fontsource-variable/geist`), one family for everything, with tabular numerals for figures; Archivo is retired.

**Component pass 2026-12-08.** Tabs, segmented controls and the portal nav: grey track, the current item raised on white with a hairline ring and brand-deep text. Form fields: white well with a faint inset shadow, 550 labels, grey disabled fill, brand focus halo. Select lists and menus: 14px floating panel, 6px padding, 6px rounded rows; the keyboard row is subtle grey, the chosen value sits on the brand tint. Light badges carry a 1px ring of their own hue. Modals: 18px corners, a ruled header, 40% overlay with a 4px blur. Tooltips: xs, 500, 6px corners. Notifications: `lg` shadow and a state-coloured dot beside the message instead of an edge bar. Alerts: light tint held by a hairline of the same hue. Pagination: outlined 600 tabular controls, the current page filled brand. Stepper: 1px rings and connectors, the current step on the brand tint. Calendars: 6px day cells, today ringed in brand, the selected day filled brand.

TenMS is a clean ledger kept in slate. A cool pale page (#F7F8FA), light by default, carries white cards held by a 1px #E6E9EE hairline and the faintest slate-tinted shadow. A deep ink-slate (#0F172A) sidebar runs down the left, and slate ink (#1E293B) is the one colour that means "press here" or "you are here". Type is near-black ink in a single Archivo family at normal width, with hierarchy from weight and size. It is dense and calm, built for people who handle other people's money every day: the place a figure sits never changes, and the next step of the monthly cycle is the one filled slate button on screen.

Depth is soft and quiet. Cards lift by one pixel of shadow, menus and modals lift further, and nothing glows. Corners are gently rounded (8px controls, 14px cards) and badges are pills. Colour beyond slate and the greys is semantic: teal for money collected and a rising trend, amber for drafts and suggestions, orange for unmatched payments and action needed, red for arrears, green for settled states, and blue only for the action link inside a card.

**Key Characteristics:**
- Pale grey page, white cards with a 1px hairline, 14px corners and the faintest slate-tinted shadow; a white sidebar with ink type and a brand-tinted current item.
- Slate is the primary: the filled primary button, the active nav item, selection controls and the focus ring.
- One Geist family; hierarchy from weight (500 to 750) and size, with tight negative tracking on headings and figures.
- Money is tabular, right-aligned and formatted `KSh 19,000.00`. Credit balances print `KSh 500.00 CR`.
- Pill badges, 8px controls, quiet grey table heads on a pale strip.
- Teal, amber, orange, red, green and blue are semantic only (see State).

## Colors

The page is ink on pale grey with white cards and one slate primary. Semantic hues appear only where they carry meaning. Tokens live in `frontend/src/theme.ts` (Mantine tuples plus the `--tenms-*` CSS variables from `cssVariablesResolver`).

### Primary
- **Slate** (`slate`; **Slate Deep** #1E293B, shade 6, is the light-scheme filled shade since 2026-12-08): the filled primary button, the brand tile on light surfaces, avatars, selection controls (Checkbox, Switch, Tabs, Stepper via `control`) and the focus ring. Text on it is white. Hover and pressed deepen to shade 7 (#172033). Filled buttons carry a 1px inner top highlight and a soft slate drop shadow; `default` buttons carry the strong hairline and the `xs` shadow. The sidebar, the auth aside and the phone tab bar are **Rail** (#0F172A, shade 8, under a faint #16213A top gradient) in the light scheme and slate #334155 in the dark scheme. The active nav item is **Rail Active** (10% white in light, #475569 in dark) with a 1px 8%-white inset ring. In the dark scheme the filled shade is **Night Primary** (#64748B, shade 4) so controls stay visible on the dark panels, and the focus ring is **Night Focus** (#94A3B8).
- **Slate Mist** (#CBD5E1): rail-dim text (group labels, inactive nav icons, the company name under the wordmark).

### Neutral
- **Ink** (#0F172A): body text, headings, anchors and RowKeys.
- **Page Grey** (#F7F8FA, `--tenms-ground`): the page ground and the auth form column.
- **Card White** (#FFFFFF, `--tenms-panel`): cards, StatCards, inputs, default buttons and the top bar (at 95%, blurred).
- **Subtle** (#F1F3F6, `--tenms-subtle`): table-head strips, the segmented-control track, the time-zone pill and the portal nav track.
- **Hairline** (#E6E9EE, `--tenms-rule`): card borders, section-head rules, row dividers, the stat footer rule and the top-bar bottom border. **Field Border** (#C5CCD6) outlines inputs, default buttons and neutral badges.
- **Dimmed Ink** (#5F6B7C): descriptions, hints, table-head text, stat labels and placeholders.
- **Night set**: page #1A1B1E, cards #25262B, subtle #2C2E33, rules #373A40, text #C1C2C5, dimmed #909296 (Mantine's `dark` tuple). The sidebar becomes the dark page panel. Light variants of tinted colours become translucent tints of shade 5 (24% alpha, 30% for gray).

### State and semantic accents
- **Collected Teal** (#0F766E light, teal-3 dark, `--tenms-collected`): the collected total and a rising month-on-month chip. A falling chip is amber.
- **Draft Amber** (#B45309 on an amber tint): the "Draft run" chip, the sidebar Billing "Draft" tag and the suggested-match chip.
- **Action Orange** (orange-5 #B54708 filled; #FFF7ED row tint, `rgb(67 20 7 / 0.2)` at night): the unmatched status, "Action needed", "Assign" buttons, the unmatched-count nav badge (#C2410C), the hairline and faint tint of a StatCard that needs action, and the tint on unmatched table rows.
- **Arrears Red** (arrears-red, night-arrears): the debit money tone, arrears figures and their "View aging breakdown" link, and the reversed, invalid, suspended and failed statuses. **Error Red** (error-red) marks form errors and destructive confirms.
- **Credit Green** (credit-green, night-credit): credit balances, plus the closed, matched, active, issued and recorded statuses.
- **Link** (brand teal #0A6F5F light, #72D8C1 dark, `--tenms-link`): the action link in a card footer (CardLink). Blue (#2563EB) remains only on the occupancy chip and bar. Never body links, which stay ink and underlined.
- **Chart**: billed #C9D3E0 and collected #1E293B in light, with dashed horizontal gridlines and 5px bar tops; billed #55657A and collected #B8C4D4 in dark (`--tenms-chart-billed`, `--tenms-chart-collected`).

### Named Rules
**The One Filled Button Rule.** Each screen has exactly one filled brand-teal button. It is the next step of the cycle and sits last in the PageHeader actions. Everything else is `variant="default"`, subtle or a link.

**The Control Colour Rule.** Checkboxes, switches, tabs and steppers use the virtual colour `control`, which resolves to brand teal in both schemes, so selection always speaks in the primary colour.

**The Semantic-Only Rule.** Teal, amber, orange, red, green and blue each carry one meaning (above). They never decorate.

## Typography

**Display / Body Font:** Geist Variable (`@fontsource-variable/geist`). Fallback: Geist, system-ui, -apple-system, Segoe UI, Roboto.
**Mono:** ui-monospace, Cascadia Mono, Consolas (rarely used).

**Character:** One sturdy grotesque at its normal width. Weight and size carry the hierarchy; headings and figures tighten their tracking (-0.02em) so they sit compact without condensing.

### Hierarchy
- **Display** (750, clamp 2.25–3.25rem, 1.08, -0.035em): the auth-page statement only.
- **Wordmark** (750, 1.375rem, -0.04em): "TenMS" in the sidebar. 20px in the mobile header, 16px dimmed in the portal footer.
- **Headline** (680, 1.5rem, 1.2, -0.028em; 1.3125rem on phones): the PageHeader title (`.tenms-page-title`). Headings use `text-wrap: balance`.
- **Title** (650, 1.0625rem, 1.3, -0.02em): the SectionCard heading (h2 at h4 size). Modal titles use the same voice (650, 1.0625rem, -0.015em).
- **Figure** (700, 1.625rem, 1.15, -0.02em, tabular): the StatCard value; 1.5rem below 36em, where StatCards stack one per row.
- **Body** (400, 0.9375rem, 1.5): forms and running text. Table cells and descriptions use body-sm (0.8125rem). Descriptions cap at 70ch.
- **Label** (600, 0.75rem): table heads (dimmed), badges (no tracking) and rail group labels. Stat labels use 600 at 0.8125rem dimmed. Nav items use 500 at 0.875rem, 600 when active. Buttons, tabs and RowKeys use 600.

### Named Rules
**The Weight-and-Size Rule.** Hierarchy comes from the weight and size of one Geist family. Never condense type, never add a second display face, and never use a coloured box or icon tile to make something important.

**The Tabular Rule.** Every figure (money, counts, readings, dates in the top bar) uses tabular numerals. Money renders only through `Money`/`formatKsh` from 2-decimal strings, never floats.

**The No-Caps Rule.** Badges, labels, group labels ("Settings") and table heads are sentence case (`tt="none"`). There are no uppercase tracked kickers or eyebrows.

## Layout

- **Shell:** Mantine AppShell, `layout="alt"`. The white sidebar is 256px wide and runs the full height. The top bar is 64px, translucent (86% white in light, 95% ground in dark, `saturate(1.6) blur(14px)`) with a hairline bottom border. Left: the burger and wordmark on phones; from `sm` up the Nairobi date and time (tabular) and a "Nairobi · EAT" pill on the subtle surface. Right: the quick-search button ("Quick search…" with a `⌘K`/`Ctrl K` key hint; an icon button below `md`), the bordered (`variant="default"`) scheme toggle, and the user pill (slate initials avatar plus name, bordered, fully rounded) that opens the account menu. Main padding is 16px at the base and 24px from `sm`. The content column is capped at 1280px and centred.
- **Sidebar:** a brand block (36px white rounded tile with the slate building glyph, "TenMS" at 800 and the active company's name in rail-dim below it) over a 10%-white rule; when the user belongs to more than one company a switcher button (10%-white field, "Company" label over the company name, chevron) opens a menu of companies. Then Dashboard, Properties, Tenants, Meter readings, Billing, Invoices, Payments, Reports. Billing carries an amber "Draft" tag while a draft run exists (`GET /api/billing-runs`); Payments carries the orange unmatched count (from the 6-month dashboard query). The **Settings** group (sentence case, over a 10%-white rule) holds Company and Staff, plus M-Pesa and Import for company admins. The **Platform** group holds Companies for platform admins. For company admins, the rail foot shows the M-Pesa status card (20%-black field): a green dot and "Connected" with the paybill when the Daraja integration is configured (`GET /api/company/mpesa`), otherwise a muted "Not connected" card linking to `/settings/mpesa`.
- **Quick search:** `@mantine/spotlight`, opened by ⌘K / Ctrl+K or the top-bar button (`layout/QuickSearch.tsx`). It lists every nav destination the user may open ("Go to") and, from two characters, live "Records" from `GET /api/search?q=` (debounced 200ms): tenants, invoices, payments and properties, each with an icon, its title and "Kind · subtitle".
- **Tenant portal shell** (`PortalShell`, `/portal/*`): no sidebar. The same 64px translucent top bar: the company (filled slate brand tile and name at 700, or its logo on a white 6px plate) and, from `sm` up, the nav (Overview, Invoices, Payments, Water) as pill segments on the subtle track with the current one raised on white; then the bordered scheme toggle and the user pill opening the account menu. Below `sm` the nav moves to a 64px slate tab bar at the foot of the screen: four equal tabs, icon over a 650 label, at least 48px tall, the current one on rail-active with a 15%-white ring. The footer is the TenMS wordmark in dimmed ink over a hairline. Pressable icons carry `tenms-tap` (44px minimum on phones). Values a tenant types into M-Pesa (PayBill, account number) sit beside a copy button.
- **Page anatomy:** a `PageHeader` (24px bottom margin), then one or more `SectionCard`s stacked at 24px (`Stack gap="lg"`). Nothing else sits on the ground except StatCard grids.
- **Spacing rhythm:** 8 / 12 / 16 / 24 / 32px (xs to xl). Card padding is 16px and section heads are 12px × 16px.
- **Stat grids:** `SimpleGrid cols={{ base: 1, xs: 2, md: 4 }} spacing="lg"`; the dashboard's six KPIs use `{{ base: 1, sm: 2, lg: 3 }}`. Cells reflow whole and never shrink a figure.
- **Forms:** `SimpleGrid cols={{ base: 1, sm: 2 }}` (or 3) inside a SectionCard; settings forms cap at 760px.
- **Below 48em (`sm`):** the sidebar collapses behind a burger and the header shows the wordmark at 20px. DataTables switch to stacked rows: one block per row, the first column as its lead, then label: value pairs, then the row actions, so nothing scrolls sideways at 360px. From `sm` up a table narrower than its `minWidth` (default 640) scrolls sideways inside the card, with edge shadows only where content is hidden. Steppers drop their step labels and show "Step 2 of 4: …" instead. Auth pages stack the slate aside (compact) above the form.

## Elevation & Depth

The system is softly lifted. In-page surfaces (cards, StatCards, Paper, notifications) sit one step up: a 1px hairline plus the `xs` shadow. Floating surfaces lift further: menus and popovers at `md`, modals at `xl` over a 35% overlay with a 3px blur. Every shadow is tinted with deep slate (`rgb(15 23 42)`), never pure black.

### Shadow Vocabulary
- **xs** (`0 1px 2px rgb(15 23 42 / 0.04)`): SectionCards, StatCards and Paper at rest: the faintest shadow.
- **sm** (`0 1px 2px rgb(15 23 42 / 0.04), 0 2px 6px rgb(15 23 42 / 0.05)`): available for small raised elements; rarely used.
- **md** (`0 4px 14px rgb(15 23 42 / 0.08), 0 1px 3px rgb(15 23 42 / 0.05)`): menus and popovers.
- **lg** (`0 12px 32px rgb(15 23 42 / 0.12), 0 2px 6px rgb(15 23 42 / 0.05)`): large floating panels.
- **xl** (`0 20px 48px rgb(15 23 42 / 0.16), 0 4px 10px rgb(15 23 42 / 0.06)`): modals.
- **Scroll edge** (a 10px radial gradient at 18%): the hidden-content cue on sideways-scrolling tables (`sm` and up).

### Named Rules
**The Soft Lift Rule.** In-page cards always pair a hairline border with the `xs` shadow and never go higher; stronger shadows belong only to things that float above the page. Shadows stay slate-tinted and never animate on hover.

## Shapes

Corners are gently rounded: 8px (`md`, the default) on buttons, inputs, nav items, menus, popovers, tooltips and segmented controls; 14px (`lg`) on SectionCards, StatCards, Paper, modals and notifications; 6px on the portal logo plate; badges are full pills (`xl`). A 1px hairline separates rows, section heads and the top bar. Anchors are underlined at all times, 1px thick with a 3px offset, in currentColor at 35%, turning solid on hover. RowKey links grow a 1px currentColor underline on hover and focus. The focus ring is a 2px solid outline offset 2px: slate in light, night-focus in dark, white on the sidebar and portal bars.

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

### Segmented controls
Pill segments: a subtle-surface track with 4px padding and 8px corners; the chosen segment is raised on white (dark-4 at night) with a hairline shadow; labels are 600, dimmed until active. Counts sit in a small pill after the label (`tenms-seg-count`, orange when it counts unmatched payments). Visually short labels ("6M") carry a visually hidden long form ("6 months").

### Navigation
Sidebar NavLinks have 8px corners, rail-text labels at 500 (0.875rem) with rail-dim icons, and 2px between items. Hover lays the subtle grey under the item. The active item is rail-active (brand tint #EDFAF6 in light, 18% brand in dark) with a 1px brand inset ring, brand-deep text at 600 and `aria-current="page"`. Icons are Tabler at 17px, stroke 1.75. Badges sit at the right of the item: the amber "Draft" tag (amber tint, pale amber text, amber hairline) and the orange count (#C2410C, white); each is `aria-hidden` with a visually hidden phrase (", a draft run is waiting", ", 3 unmatched") so the link reads in words. The sidebar is white in light and the dark page panel in dark, each with a hairline right border.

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
The white card: 1px hairline, 14px corners, `xs` shadow, content clipped. Its title renders as an h2 at h4 size above a hairline head rule. Use `flush` when the body is a DataTable.
```ts
{ title?: ReactNode; description?: ReactNode; actions?: ReactNode; flush?: boolean; children: ReactNode }
```
```tsx
<SectionCard title="Units" description="12 units, 3 vacant" actions={<Button variant="default" size="xs">Add unit</Button>} flush>{table}</SectionCard>
```

### StatCard
A headline figure on its own white card (hairline, 14px corners, `xs` shadow, 20px padding, full cell height, footer pinned to the bottom). Top row: a dimmed 600 label and, at the right, an optional status chip (a light Badge). Then the 1.625rem tabular figure (1.5rem on phones) with an optional `aside` on its baseline, and an optional thin progress bar. A hairline footer holds the hint (dimmed, xs) and, at the right, an optional action: a `CardLink`, or a compact filled button when the card needs action now. `tone` colours the figure only when the state matters; `accent="orange"` gives the whole card an orange hairline and the faintest orange tint (unmatched payments waiting); never a one-sided bar.
```ts
{ label: ReactNode; value: ReactNode; hint?: ReactNode; tone?: 'default' | 'debit' | 'credit'; badge?: ReactNode; aside?: ReactNode
  progress?: { value: number; color?: MantineColor; label: string }; action?: ReactNode; accent?: 'orange' }
```
```tsx
<StatCard label="Arrears" value={<Money value="322200.00" />} tone="debit" badge={<Badge color="red">Active tenants</Badge>}
  hint="Owed by active tenants, by age" action={<CardLink to="/reports?tab=arrears" tone="debit">View aging breakdown</CardLink>} />
```

### CardLink
The action link inside a card footer: 600 xs text in brand teal (or arrears red with `tone="debit"`), a trailing arrow, underline on hover. `{ to: string; children: ReactNode; tone?: 'link' | 'debit' }`.

### SuggestedMatch
The API's best guess for an unmatched payment's owner (`suggested_match` on payment rows): an amber chip with a sparkle icon reading "Suggested: A1004 · Grace Wanjiku (typo O→0)". It sits under the suspense text in the dashboard's recent payments and under "Account typed" in the Payments Suspense tab. `{ match: SuggestedMatch }`.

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
| in_progress | In progress | orange |
| resolved | Resolved | green |
| urgent | Urgent | red |
| high | High | orange |
| normal | Normal | gray |
| low | Low | gray |
| none | No tenancy | gray |
| vacant | Vacant | gray |

The states group into invoices (draft, open, closed, void), payments (matched, unmatched, reversed), statement import rows (matched, unmatched, duplicate, invalid), tenancies, staff and companies (active, ended, inactive, pending, suspended), properties and units (archived), billing runs (draft, issued), portfolio imports (preview, committed, rolled_back) with their rows (ready, invalid), M-Pesa callbacks (recorded, duplicate, failed, pending), maintenance requests (open, in_progress, resolved, closed) with their priority (urgent, high, normal, low), and the tenant register's tenant without a tenancy (none). The orange flags (no_reading, no_previous_reading, lower_than_previous, unusual_jump) mark a meter reading or water line for staff to check before issuing. To add a state, extend the map in `StatusBadge.tsx`. Never style a one-off badge.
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
- **Table (`sm` and up):** sticky header, small 600 dimmed head text on a near-white strip (#FAFBFC, #2C2E33 at night) over a hairline, roomy rows (9px block padding, 6px on phones, 20px at the outer edges), hairline rows, a hover tint (#F7F8FA, 3% white at night), tabular figures. `rowTint` gives a row a state tint: `'orange'` (#FFF7ED, `rgb(67 20 7 / 0.2)` at night) for unmatched payments, in both layouts. Numeric columns are right-aligned (NumTh/NumTd, used internally). Below `minWidth` it scrolls sideways with edge shadows.
- **Stacked rows (below `sm`):** a `<ul>` of row blocks split by hairlines. The first column leads, unlabelled (put the RowKey there). Every other column is a `dt`/`dd` pair: the label in 600 dimmed ink on the left, the value right-aligned on the right. Columns with `hideOnMobile` are left out; columns with `mobileOnly` appear only here (a statement shows one signed Amount on phones in place of its Charges and Credits columns). Columns with `hideLabel` (row actions) sit unlabelled, right-aligned, at the foot of the block.

Place it in `<SectionCard flush>`. Order columns by importance: identity first, then the figure that matters (balance, amount), then context, then actions.
```ts
DataColumn<T>: { key: string; label: string; render: (row: T) => ReactNode; numeric?: boolean; hideOnMobile?: boolean; mobileOnly?: boolean; hideLabel?: boolean; width?: number | string }
DataTable<T>: { columns: DataColumn<T>[]; rows: T[]; rowKey: (row: T) => Key; caption?: string; minWidth?: number /* 640 */; maxHeight?: number; layout?: 'auto' | 'table' | 'stacked' /* auto */; rowTint?: (row: T) => 'orange' | undefined }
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

### Dashboard
PageHeader actions: "Review <Mon YYYY> draft" (default, amber receipt icon, to the draft run) when a draft run exists, then "Record payment" (the one filled button, to `/payments?record=1`, which opens the Payments page's record dialog). Six KPI StatCards: Collected (teal/amber month-on-month chip from `collected_trend.change_pct`, hidden when null), Billed ("Draft run"/"Issued" chip; Review & issue or View billing), Arrears (red figure, "Active tenants" chip, View aging breakdown to `/reports?tab=arrears`), Occupancy ("n% let" chip, blue bar, vacant count, Manage units), Unmatched payments (orange "Action needed" chip, accent edge and "Assign now" button to `/payments?tab=suspense`, or a teal "All matched" chip), Next billing date ("In n days" chip, Open Billing). The Collections card puts the methodology in an info tooltip (also a visually hidden description), totals billed, collected (teal) and the collection ratio in integer cents, and switches 6M/12M (`GET /api/dashboard?months=`, months in the query key). Its BarChart uses the chart tokens, a custom legend and a tooltip with billed, collected and the net difference; a visually hidden table carries the figures. Recent payments filters All/Unmatched/Matched (with counts) and by reference, tenant, invoice or typed account on the client; unmatched rows are tinted, with an orange "Assign" button and the SuggestedMatch chip.

### Overlays
Modals: 14px corners, `xl` shadow, 35% overlay with a 3px blur, 650 title. Menus and popovers: 8px corners, `md` shadow, a 150ms pop transition. Tooltips: dark, 8px corners, with an arrow, after 300ms. Notifications: 14px corners with a border.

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
- **Do** give every in-page card a 1px hairline, 14px corners and the `xs` slate-tinted shadow (SectionCard, StatCard and Paper already do).
- **Do** put money in `NumTd` through `Money`, right-aligned with tabular figures, and head the column with `NumTh`.
- **Do** lead every row with its identity in `RowKey` (unit, invoice no., account no.), and give it `to` when the row has a detail page.
- **Do** show loading lists with `TableSkeleton` sized to the coming table.
- **Do** use `color="control"` (the theme default for Checkbox, Switch and Tabs) for selection controls.
- **Do** check every screen at 360px: DataTables become stacked rows with nothing scrolling sideways, and stat grids reflow in whole cells.

### Don't:
- **Don't** nest a SectionCard inside another SectionCard.
- **Don't** use spinners or Loader for list and table loading.
- **Don't** add accent colours beyond the semantic set; marigold and other brand hues are not part of the UI.
- **Don't** raise in-page cards above the `xs` shadow, use black shadows, or animate a lift on hover.
- **Don't** fill cards with tinted backgrounds (unmatched rows excepted) or put icon tiles beside figures.
- **Don't** condense type (`font-stretch`) or add uppercase tracked kickers or eyebrows above titles.
- **Don't** format money by hand or through floats. Use `Money` or `formatKsh` only.
- **Don't** invent badge colours outside the StatusBadge map.
- **Don't** hand-build tables with `<Table>` for lists: use DataTable columns so the phone layout comes for free. Use `hideOnMobile` sparingly, for secondary context, never for the row's deciding figure (balance, amount due) or its action.
