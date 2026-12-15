# TenMS manual inventory (read from code, app not run)

Source: `C:\Code\PropertyMgt` (frontend `frontend/src`, backend `backend/app`), branch `main`. Everything in double quotes is copied from the code. "UNSURE:" marks what the code did not settle. Sections 2a-2c, 3 and 4 were compiled by parallel readers of the same code and carry their own "UNSURE items" lists; a consolidated glossary and the full error-message table are at the end.

## 0. Things that apply everywhere

### Audiences and roles
- Four roles (PRODUCT.md): platform admin, company admin, company staff, tenant. A user may hold roles in several companies.
- Role labels shown in the UI (`frontend/src/lib.ts`): `company_admin` = "Admin", `company_staff` = "Staff".
- Company admin: holds every permission. Company staff: hold the permissions of their staff role (or of the company's default role, named "Staff", when none is assigned). Tenant: no back-office permissions; portal only.
- Default "Staff" role starts with every permission EXCEPT "Waive late penalties" and all "Settings" permissions (`backend/app/auth/permissions.py`, `DEFAULT_STAFF_PERMISSIONS`).
- Open to every staff member regardless of permissions (per the backend docstring): property and unit lists, the list of billing periods, the company profile and the staff list.

### Permission catalogue (group / label / description, exactly as in `backend/app/auth/permissions.py`)
| Key | Group | Label | Description |
| --- | --- | --- | --- |
| dashboard.view | "Dashboard" | "View dashboard" | "See the dashboard figures: collections, arrears and occupancy." |
| properties.manage | "Properties" | "Manage properties and units" | "Add, edit and archive properties and units." |
| tenants.view | "Tenants" | "View tenants" | "See tenants, their tenancies, statements and agreements." |
| tenants.manage | "Tenants" | "Manage tenants" | "Enrol tenants, edit their details and tenancy, invite them to the portal and attach agreements." |
| tenancies.end | "Tenants" | "End tenancies" | "Record move-out charges, end a tenancy, apply the deposit and refund it." |
| readings.view | "Meter readings" | "View meter readings" | "See water meter readings." |
| readings.manage | "Meter readings" | "Enter meter readings" | "Enter and correct water meter readings." |
| billing.view | "Billing" | "View billing runs and invoices" | "Open billing runs and invoices and download invoice PDFs." |
| billing.manage | "Billing" | "Run billing" | "Generate, refresh and issue billing runs." |
| invoices.edit | "Billing" | "Edit invoice lines" | "Add, change and remove lines on an invoice." |
| invoices.void | "Billing" | "Void invoices" | "Void an issued invoice." |
| penalties.waive | "Billing" | "Waive late penalties" | "Waive a late rent penalty." |
| payments.view | "Payments" | "View payments" | "See recorded payments and the suspense list." |
| payments.record | "Payments" | "Record payments" | "Record payments, upload M-Pesa statements and assign suspense payments." |
| payments.reverse | "Payments" | "Reverse payments" | "Reverse a recorded payment." |
| maintenance.view | "Maintenance" | "View maintenance requests" | "See maintenance requests." |
| maintenance.manage | "Maintenance" | "Manage maintenance requests" | "Log maintenance requests and update their status." |
| reports.view | "Reports" | "View reports" | "Open and download all reports." |
| settings.company | "Settings" | "Company settings" | "Change the company profile, billing settings and logo." |
| settings.staff | "Settings" | "Manage staff" | "Invite and deactivate staff and change their role." |
| settings.roles | "Settings" | "Manage roles and permissions" | "Create roles and change what each role can do." |
| settings.mpesa | "Settings" | "M-Pesa integration" | "Change the M-Pesa settings and see callbacks." |
| settings.import | "Settings" | "Import data" | "Import tenants and opening balances from a spreadsheet." |

### Page with no permission
When a staff member opens a page their role does not include (`RequirePerm`): page title "No access", panel title "Your role does not include this page", text "Ask a company admin to change your role's permissions if you need it." Exception: `/dashboard` without "View dashboard" silently redirects to `/properties`.

### Formats
- Money: "KSh 19,000.00" style (`formatKsh`); inside table cells the "KSh" prefix is dropped (tables render "bare" money).
- Dates: "16 Nov 2026"; months "November 2026"; date-times "2 Oct 2026, 23:30". All business dates are Nairobi (Africa/Nairobi) dates whatever the browser's time zone.
- An empty table cell shows a dimmed em dash "—".
- Footer of every page: "© Double KG Technologies LTD".
- Light/dark switch: an icon button (accessible name "Toggle color scheme") at the top right of the public pages and in the top bar of the back office and portal.

### Confirmation dialogs (`frontend/src/ui/confirm.tsx`)
Standard confirm modal: a title (the question), one line of text (default when the page gives none: "Nothing is saved until you confirm."), a confirm button carrying the action's own label, and "Cancel". Destructive actions show the confirm button in red.

### Notifications
Success toasts are teal, error toasts red. Any error with no specific mapping shows "Something went wrong. Please try again." (see the full table in the last section).

### Tables: numbering, paging, Download menu (`frontend/src/ui/DataTable.tsx`, `tableExport.ts`)
- Every list is numbered in a leading "#" column (continues across pages) unless a page turns it off.
- 10 rows per page by default. When there are more, a pager appears underneath with the text "Showing {first}–{last} of {total}".
- On phones each row becomes a stacked block (first column as the heading, then "label: value" pairs); some columns are hidden on phones.
- Download: shown at the top right of paged lists that have a caption and at least one row (a page can force it on or off). Left of it: "{n} record" / "{n} records". Button "Download" opens a menu headed "All {n} record(s)" with three items: "CSV", "Excel", "PDF".
  - It exports EVERY row of the list as currently filtered (not only the page shown), with the same text the cells show (money without "KSh"), minus action columns; the "#" column is included.
  - "CSV": downloads immediately, file name `{title-as-slug}-{YYYY-MM-DD}.csv` (e.g. `tenants-2026-12-12.csv`), UTF-8 with BOM; cells starting with =, +, @ or - (before a non-digit) get a leading apostrophe.
  - "Excel": generated by the server (.xlsx) and downloaded.
  - "PDF": opens the PDF preview window (title = list title); from there "Download PDF", and an "Open in new tab" icon. If it fails: "Could not load the file".

## 1. Signing in / account

All public pages share one layout: TenMS logo, headline "Rent, utilities and tenants, all in one place." and three bullet points "Rent & invoices", "Water billing", "M-Pesa payments" (desktop only), with the form on a card.

### 1.1 Sign in — `/login`
- Card title: "TenMS".
- Fields: "Email" (placeholder "you@company.com"), "Password" (placeholder "Enter your password"). Validation: "Enter your email", "Enter your password".
- Link: "Forgot password?" -> `/forgot-password`.
- Button: "Sign in".
- Text: "New company? " + link "Create an account" -> `/signup`.
- Errors (red alert above the form): "Email or password is incorrect."; after 5 failed attempts for the same email within 15 minutes: "Too many attempts. Try again in 15 minutes." (backend `MAX_FAILED_ATTEMPTS = 5`, `ATTEMPT_WINDOW = 15 minutes`).
- A deactivated user account also gets "Email or password is incorrect." (backend treats inactive as a failed login).
- After signing in the user lands on (`homePath`): tenant-only role -> `/portal`; staff or admin -> `/dashboard` (staff without "View dashboard" are forwarded to `/properties`); platform admin with no company -> `/platform`; no company at all -> `/no-access`.
- Demo accounts: a small "..." icon (accessible name "Use a demo account", tooltip "Demo accounts") appears under the form ONLY when the server lists demo accounts, which it does only in the development environment (`env == "dev"`). Modal "Demo accounts": "Pick an account to fill in the sign-in form."; labels "Platform admin", "Company admin", "Company staff", "Tenant". Picking one only fills the form. Not present in production — do not document for end users.
- Sessions: stay signed in via a 30-day refresh cookie (access token renewed silently every 15 minutes). When the session can no longer be renewed the user is returned to `/login`.

### 1.2 Sign up a new company — `/signup`
- Reached from "Create an account" on the sign-in page.
- Title "Create your company", subtitle "Start managing properties with TenMS."
- Fields (all required): "Company name" ("Enter your company name"), "Your full name" ("Enter your full name"), "Email" ("Enter a valid email"), "Phone" ("Enter your phone number"), "Password" with hint "At least 8 characters" ("Password must be at least 8 characters").
- Button "Create account". Footer: "Already have an account? " + "Sign in".
- Error if the email already has an account: "An account with this email already exists. Sign in instead."
- On success: the company is created with status pending, the person signing up becomes its company admin, is signed in and taken to `/pending`.

### 1.3 Pending / suspended / no access — `/pending`, `/suspended`, `/no-access`
Same card with one message and a "Sign out" button (returns to `/login`).
- Pending — title "Awaiting approval"; text "Your company has been registered and is waiting for approval. We will email you as soon as it is active." Any signed-in page of a pending company redirects here. The company becomes usable when the platform admin approves it (section 4); commit history says the company's admins are emailed on approval.
- Suspended — title "Access suspended"; text "This company's TenMS access is suspended. Contact TenMS support." Applies to staff AND tenants of that company (portal routes redirect here too). If a company is suspended while someone is working, their next action sends them here.
- No access — title "No company access"; text "You don't have access to any company. Ask your company admin to invite you." (a user with no active membership, e.g. after being deactivated in their only company).
- UNSURE: no contact details for "TenMS support" are shown on these pages.

### 1.4 Accepting an invitation — `/invite/{token}` (link in the invitation email)
- Invitation email (backend `staff/router.py`): subject "You have been invited to TenMS"; body "Hello {full name}," / "You have been invited to {your tenant portal | join as {role}}." / "Accept the invitation here (valid for 7 days):" + link. Invitations expire after 7 days. (For staff the body literally prints the internal role name, e.g. "join as company_staff".)
- Page title "Join {company name}".
- Shows "Invited as **{email}**" (the email cannot be changed).
- If the email has no TenMS account yet: subtitle "Set up your account to join {company name}."; fields "Full name" (pre-filled from the invitation; "Enter your full name") and "New password" (hint "At least 8 characters"; "Enter a password" / "Password must be at least 8 characters"); button "Create account and join".
- If the email already has a TenMS account: subtitle "Enter your TenMS password to join {company name}."; field "Password"; button "Join company". Wrong password: "Email or password is incorrect."
- On success the user is signed in and lands on their home (portal for a tenant, dashboard for staff/admin).
- Bad links: title "Invitation" with a red alert and a "Go to sign in" button: "This invitation link is not valid." / "This invitation has expired. Ask your administrator to send a new one." / "This invitation has already been used."
- Tenant invitation only: "Your account is already linked to another tenant record here. Contact your property manager." (the user account is already linked to a different tenant record in that company).

### 1.5 Forgot / reset password
- `/forgot-password`: title "Forgot password", subtitle "We will email you a link to reset it." Field "Email" ("Enter a valid email"); button "Send reset link". After submitting, always: "If an account exists for that email, a reset link is on its way." Link "Back to sign in".
- Email: subject "Reset your TenMS password"; "Use this link to reset your password (valid for 1 hour):" + link. The link works once and for 1 hour.
- `/reset-password/{token}`: title "Set a new password". Field "New password" (hint "At least 8 characters"; "Password must be at least 8 characters"); button "Update password". Success: "Your password has been updated. You can now sign in." Link "Back to sign in". Bad/expired/used link: "This reset link is invalid or has expired."
- Resetting the password signs the user out of all other devices (all refresh tokens revoked).
- UNSURE: there is no "change my password" or "edit my profile" screen for a signed-in user anywhere in the frontend; the only way to change a password is the forgot-password flow.

### 1.6 Switching company
- Back office: shown in the side rail under the TenMS brand only when the user belongs to more than one company. A button labelled "Company" with the active company's name (or "Choose a company"); the menu lists the user's companies with a tick on the active one. Choosing another switches and goes to that company's home (portal if the user is only a tenant there).
- Tenant portal: in the account menu (user pill, top right), under the heading "Switch company", only when the user has more than one company.
- A user who is both staff and tenant in the same company: back-office user menu has "My tenancy" (-> `/portal`); the portal account menu has "Back office" (-> `/dashboard`). Platform admins also see "Platform" in the portal account menu.

### 1.7 Sign out
- Back office: user pill (initials + name, top right, accessible name "User menu") -> the menu shows the user's email, then "Log out".
- Portal: user pill (accessible name "Account menu") -> "Log out".
- Pending/suspended/no-access pages: "Sign out".
- Note the wording difference: the menus say "Log out"; the public pages say "Sign in" / "Sign out".

## 2. Company back office (company admin and staff)

### 2.0 Layout and navigation (`frontend/src/layout/BackOfficeShell.tsx`)
- Left rail: TenMS mark, "TenMS", the active company's name; company switcher (1.6); navigation; M-Pesa status at the foot. On phones the rail is opened with the burger button ("Toggle navigation").
- Top bar: current date and time with the pill "Nairobi · EAT" (desktop), the "Quick search…" button with key hint "Ctrl K" ("⌘K" on Apple), the light/dark switch, the user pill.
- Navigation, in order. First group (no heading):

| Nav label | Route | Shown to |
| --- | --- | --- |
| "Dashboard" | `/dashboard` | permission "View dashboard" |
| "Properties" | `/properties` | every staff member |
| "Tenants" | `/tenants` | "View tenants" |
| "Meter readings" | `/readings` | "View meter readings" |
| "Billing" | `/billing` | "View billing runs and invoices" |
| "Invoices" | `/invoices` | "View billing runs and invoices" |
| "Payments" | `/payments` | "View payments" |
| "Maintenance" | `/maintenance` | "View maintenance requests" |
| "Reports" | `/reports` | "View reports" |

  Group headed "Settings":

| Nav label | Route | Shown to |
| --- | --- | --- |
| "Inbox" | `/inbox` | company admins only |
| "Company" | `/settings/company` | every staff member (nav item has no permission gate; editing is governed inside the page — see Settings) |
| "Users" | `/settings/staff` | every staff member (same remark) |
| "Roles & permissions" | `/settings/roles` | "Manage roles and permissions" |
| "M-Pesa" | `/settings/mpesa` | "M-Pesa integration" |
| "Import" | `/settings/import` | "Import data" |

  Group headed "Platform" (platform admins only): "Platform overview" (`/platform`), "Companies" (`/platform/companies`), "Billing" (`/platform/billing`).
- Note: the nav label is "Meter readings" (not "Readings"), and "Users" (route `/settings/staff`).
- UNSURE: the routes `/settings/mpesa` and `/settings/import` have no route-level permission wrapper in `App.tsx` (only the nav item is hidden); whether the page itself shows a refusal to someone who types the URL is covered, if at all, in the Settings section.
- Nav badges: "Inbox" — number of unread items; "Billing" — the word "Draft" when a draft billing run is waiting to be issued; "Payments" — number of unmatched (suspense) payments; "Maintenance" — number of open requests. (The Payments and Maintenance counts come from the dashboard data, so they only appear for users with "View dashboard".)
- M-Pesa status at the foot of the rail (only for users with "M-Pesa integration"): "M-Pesa Paybill" + "Connected" with "Paybill {shortcode}: payments post automatically" (or "Payments post automatically"); or "M-Pesa Paybill" + "Not connected" with "Set up Daraja so payments post automatically" (the whole block links to `/settings/mpesa`).
- User menu: the user's email, "My tenancy" (only if the user is also a tenant of this company), "Log out".

### 2.0.1 Quick search (`frontend/src/layout/QuickSearch.tsx`, `backend/app/search/router.py`)
- Open with the "Quick search…" button in the top bar (a magnifier icon on small screens) or Ctrl+K / ⌘K.
- Search box placeholder: "Search tenants, invoices, payments, properties or pages".
- Group "Go to": every page in the user's navigation (filtered by what is typed). Group "Records": results from the server once 2 or more characters are typed; each shows a title and "{Tenant|Invoice|Payment|Property} · {subtitle}".
  - Tenants: matched on name, phone, account number or unit label; subtitle "{account number} · {unit} · {property}"; opens the tenant page. Only with "View tenants".
  - Invoices: matched on invoice number; subtitle "{tenant} · {Mon YYYY}"; opens the invoice. Only with "View billing runs and invoices".
  - Payments: matched on payment reference; subtitle "{tenant or Suspense} · KSh {amount}"; opens Payments filtered to that reference (`/payments?q=…`). Only with "View payments".
  - Properties: matched on name; subtitle "{n} units"; opens the property.
  - At most 5 results of each kind.
- Empty: "Searching…" while loading, else "Nothing found."
- Available in the back office only (not in the tenant portal).

### 2.1 Dashboard — `/dashboard` (nav "Dashboard"; permission "View dashboard")
Page title "Dashboard". Header controls:
- Property selector (only when the company has more than one property): "All properties" or one property; the choice is kept in the address (`?property={id}`).
- "Executive report" -> Reports, Executive tab (`/reports?tab=executive`).
- "Review {Mon YYYY} draft" (only while a draft billing run exists) -> that billing run.
- "Record payment" -> `/payments?record=1` (opens Payments with the record-payment form).

Six cards:
1. "Collected this month" — amount; chip "+{n}% vs last month" / "−{n}% vs last month" (month to date against the same period last month; absent when there is nothing to compare); hint "Payments received this month, including deposits and earlier balances".
2. "Billed this month" — amount; badge "Draft run" (a draft run exists) or "Issued" (this month's run is issued); hint "{Month YYYY} run is a draft: review and issue" or "New charges on issued invoices, deposits excluded"; link "Review & issue" (to the draft run) or "View billing".
3. "Arrears" — amount; badge "Active tenants"; hint "Owed by active tenants, by age" (or "Owed by active tenants of {property}"); link "View aging breakdown" -> Reports, Arrears tab.
4. "Occupancy" — "{occupied} of {total}"; badge "{n}% let"; progress bar; hint "{n} unit(s) vacant" or "No active units yet"; link "Manage units" -> Properties (or the selected property).
5. "Unmatched payments" (titled "Unmatched payments, all properties" when one property is selected) — count; badge "Action needed" or "All matched"; hint "{amount} in Suspense to assign" or "Suspense is clear"; button "Assign now" -> `/payments?tab=suspense` (only when there are any).
6. "Next billing date" — date; badge "Today" / "Tomorrow" / "In {n} days"; hint "Generate the run from Billing" (or "One run bills every property: generate it from Billing"); link "Open Billing". The date is the company's billing day (company setting) on or after today.

"Collections" card: description "Billed against collected, last {6|12} months."; info tooltip "Collected counts every payment received in the month, including deposits and arrears; billed counts new charges."; totals "Billed", "Collected", "Collection ratio" ({n}%); range switch "6M" / "12M"; bar chart with legend "Billed" / "Collected"; hovering a month shows "{±KSh amount} net", "Billed", "Collected".

"Recent payments" card (the 5 most recent payments; for a selected property "Payments from tenants of {property}."):
- Filter switch "All" / "Unmatched" / "Matched" (each with a count); filter box placeholder "Filter reference, tenant or invoice"; link "All payments" -> `/payments`.
- Columns: "Reference", "Paid", "Tenant", "Invoice", "Status", "Amount". An unmatched payment shows "Suspense" (plus " · typed {account ref}" when the payer typed an account number, and a suggested match when there is one) and an "Assign" button -> `/payments?tab=suspense`.
- Empty: "No payments yet" / "Payments appear here as they are recorded or imported from an M-Pesa statement."; with a filter: "No payments match" / "Try a different filter or search."
- Error loading the page: "Could not load the dashboard."

Definitions (backend `reports/service.py`): billed = new charges on issued (open/closed) invoices by invoice period, deposits excluded (a December run issued on 27 Nov counts in December); collected = all matched payments dated in that Nairobi month (unmatched and reversed excluded); arrears = non-deposit arrears of active tenancies, same allocation as the Arrears report; unmatched payments, next billing date and the Maintenance badge stay company-wide even when one property is selected.


---

## 2a. Back office: Properties, Tenants, Meter readings

### Conventions shared by this slice

Source: `frontend/src/ui/DataTable.tsx`, `frontend/src/ui/confirm.tsx`, `frontend/src/lib.ts`, `frontend/src/format.ts`, `frontend/src/auth/RequirePerm.tsx`, `frontend/src/auth/permissions.ts`, `backend/app/auth/permissions.py`.

#### Who can do what (permissions)

- A company admin holds every permission. Company staff hold the permissions of their role. (`usePermissions`: `can(permission) = isAdmin || held.has(permission)`.)
- Permission keys and labels used in this slice (group / label / description, from `backend/app/auth/permissions.py`):
  - `properties.manage` — group "Properties", label "Manage properties and units", description "Add, edit and archive properties and units."
  - `tenants.view` — group "Tenants", label "View tenants", description "See tenants, their tenancies, statements and agreements."
  - `tenants.manage` — group "Tenants", label "Manage tenants", description "Enrol tenants, edit their details and tenancy, invite them to the portal and attach agreements."
  - `tenancies.end` — group "Tenants", label "End tenancies", description "Record move-out charges, end a tenancy, apply the deposit and refund it."
  - `readings.view` — group "Meter readings", label "View meter readings", description "See water meter readings."
  - `readings.manage` — group "Meter readings", label "Enter meter readings", description "Enter and correct water meter readings."
  - `payments.record` — group "Payments", label "Record payments" (guards the "Record payment" button on the tenant page).
  - `penalties.waive` — group "Billing", label "Waive late penalties", description "Waive a late rent penalty." (guards "Waive" on the tenant Statement tab).
- The default "Staff" role starts with every permission except the `settings.*` ones and `penalties.waive`.
- Property and unit lists are open to every staff member (no permission needed to open "Properties").
- A page the user's role does not include shows, instead of the page: title "No access", and a panel "Your role does not include this page" / "Ask a company admin to change your role's permissions if you need it."
- If the server refuses an action for lack of permission the message is "You do not have permission to do that." (code `forbidden`).

#### Confirmation before saving

Almost every save in this slice first opens a small confirm dialog (`confirmAction`): a title (the question), the body text "Nothing is saved until you confirm." (unless a specific message is given), a confirm button with the action's own label, and a "Cancel" button. Nothing is sent until the confirm button is pressed. Destructive confirms (archive, remove, end tenancy, discard) have a red confirm button.

#### Notifications

Success: a teal notification with only a message (no title). Failure: a red notification with the user-facing message for the error code (see "Error messages seen in this slice"); an unknown code shows "Something went wrong. Please try again."; a server-side field validation failure shows "Please check the details you entered."

#### Tables (shared `DataTable`)

- Every table has a leading "#" column numbering rows 1, 2, 3… (counting on across pages).
- Paged lists show 10 rows per page. When there is more than one page, a pager appears under the table with the text "Showing {first}–{last} of {total}".
- Paged tables that have rows show a tools row above the table: "{n} record" / "{n} records" on the left and a "Download" button on the right. The "Download" menu is headed "All {n} record(s)" (i.e. "All 1 record" / "All {n} records") and offers "CSV", "Excel", "PDF". The download contains every row (not only the page shown), without the row-action column. PDF opens an in-page preview first (see below).
- Empty cells show a dimmed em dash "—".
- Money in table cells is shown without the "KSh" prefix (e.g. "19,000.00"); outside tables it is "KSh 19,000.00". A credit balance prints as "{amount} CR".
- There is no free-text search box inside the shared table itself; only the Tenants list has a search field (its own).
- On phones the tables become stacked blocks of "label: value" pairs.

Tables in this slice and their features:

| Table (caption) | Where | Paged (10/page) | Download menu |
|---|---|---|---|
| "Properties" | Properties page | yes | yes |
| "Units" | Property page | yes | yes |
| "Tenants" | Tenants page | yes | yes |
| "Move-in invoice estimate" | Enrol tenant, step 4 | no (all rows) | no |
| "Move-out charges" | Tenant page, Tenancy tab | no (all rows) | no |
| "Statement" | Tenant page, Statement tab | yes | yes |
| "Invoices" | Tenant page, Invoices tab | yes | yes |
| "Payments" | Tenant page, Payments tab | yes | yes |
| "Water readings" | Tenant page, Water tab | yes | yes |
| "Meter readings" | Meter readings page | yes | yes |

#### File / PDF preview window (shared `PdfPreviewModal`)

Used here for the tenancy agreement ("View"), the statement ("Preview PDF"), invoice PDFs ("PDF") and table PDF downloads. A large window titled with the document name, with buttons "Open in new tab" and "Download PDF" (the download button reads "Download" when the file is an image), and a close button. If the file cannot be loaded: an alert titled "Could not load the file" with the error message and a "Try again" button.

#### Money and number entry

Amount and reading fields accept digits with an optional decimal part of 1–2 digits (up to 10 digits before the point); commas are ignored (so "19,000" is accepted). Negative values are not accepted.

---

### Properties

Sources: `frontend/src/pages/properties/*`, `backend/app/properties/router.py`, `backend/app/properties/schemas.py`.

#### Properties list page

- Route: `/properties`. Reached from the main navigation item "Properties" (shown to every staff member; no permission needed to view). Also the landing page for users without "View dashboard".
- Page title: "Properties". No subtitle, no tabs.
- Header controls:
  - Switch "Show archived" (off by default). When on, archived properties are listed too, with an "Archived" badge next to the name.
  - Button "New property" — only with `properties.manage` ("Manage properties and units").
- Table columns, in order: "#", "Name", "Estate", "Location", "Sub-county", "County", "Units", "Occupied", then an unlabelled actions column.
  - "Name" is a link to the property's page (`/properties/{id}`).
  - "Units" = number of active (non-archived) units; "Occupied" = active units that have an active tenancy.
  - Properties are listed alphabetically by name.
- Row actions (only on active, i.e. non-archived, properties):
  - Button "Manage units" — opens the property page. Shown to everyone.
  - Pencil icon, tooltip "Edit" — opens the "Edit {property name}" window. Requires `properties.manage`.
  - Archive icon, tooltip "Archive" — requires `properties.manage`.
- Archived rows have no actions. There is no un-archive action in the app.
- Empty state (no properties): "No properties yet" / "Add your first building, then add its units with their rent and water meter." with a "New property" button (only with `properties.manage`).
- Load failure: "Could not load properties."

##### Archive a property

- Confirm dialog: title "Archive property"; body "Archive {property name}? Its units will be archived too. Records are kept."; buttons "Archive" (red) and "Cancel".
- Success notification: "Property archived".
- Refused when any unit of the property has an active tenant: "That unit already has an active tenant." (code `unit_occupied`).

#### New property / Edit property window

- Opened by "New property" (Properties page), the pencil "Edit" icon (Properties page), or "Edit property" (property page). Requires `properties.manage`.
- Window title: "New property" when creating; "Edit {property name}" when editing.
- Fields, in order:
  - "Name" — required. Validation: "Name is required".
  - Map section (optional). Initially (when no pin is saved) only a button "Pick on the map" with the note "Optional. A pin fills in the county and sub-county." Clicking it shows the map tools. When editing a property that already has a pin, the map is open from the start.
    - "Find on the map" — description "Start typing for suggestions, or click the map to drop the pin. County and sub-county fill in from the pin."; placeholder "Road, estate or town". Suggestions appear after 3 or more characters. Button "Search" (Enter does the same) runs a fuller search.
    - A list of places found; clicking one sets the pin.
    - The map itself: click it to set the pin. Two view buttons on the map: "Satellite" (default) and "Map". The map opens centred on Nairobi before a pin is set. Search and suggestions are limited to Kenya.
    - Status line under the map, one of: "No pin set. Click the map to drop one." / "Pin at {lat to 5 decimals}, {lng to 5 decimals}" / "Looking up the county…" / "Pin set. OpenStreetMap has no county for this point: type it below." / "Pin set, but the county could not be looked up. Type it below." / "No place found. Try a nearby road or town, or click the map." / "The map search is unavailable. Click the map to set the pin." / "That place could not be put on the map. Click the map to set the pin."
    - Link "Remove pin" (when a pin is set) and link "Hide map" (when no pin is set).
    - Setting a pin fills in "County" and "Sub-county" automatically when they can be looked up (they stay editable).
  - "County" — optional, max 80 characters.
  - "Sub-county" — optional, max 80 characters.
  - "Estate" — optional, placeholder "If any", max 120 characters.
  - "Location" — optional, placeholder "Road or area".
  - "Place description" — optional, placeholder "Directions, landmarks, gate or caretaker details", max 2000 characters.
- Buttons: "Cancel" and "Create" (new) / "Save changes" (edit).
- Confirm dialog on submit: title "Save this property?"; body "Nothing is saved until you confirm."; buttons "Save property" and "Cancel".
- On success:
  - New: notification "Property created. Now add its units."; the window closes and the app goes straight to the new property's page.
  - Edit: notification "Property updated"; the window closes. When editing, an emptied field is cleared, and removing the pin clears the saved coordinates.
- Refusal: a name already used by another property of the company (compared ignoring upper/lower case, archived properties included): "A property with this name already exists." (code `duplicate_name`).

#### Property page (units)

- Route: `/properties/{id}`. Reached by clicking a property's name or "Manage units" on the Properties page. Viewable by every staff member.
- Back link above the title: "Properties".
- Page title: the property's name. Under it (when filled in): the estate, the location, and "{Sub-county}, {County} County" (each with a small icon).
- If the property does not exist: title "Property" and the alert "Property not found."
- Header controls:
  - Switch "Show archived" — lists archived units too (with an "Archived" badge next to the unit label).
  - "Edit property" — only while the property is active, and with `properties.manage`. Opens the "Edit {property name}" window (above).
  - "Add several" — with `properties.manage`. Opens "Add several units".
  - "Add unit" — with `properties.manage`. Opens "Add unit".
- Card "Place" — shown only when the property has a place description and/or a map pin: the description text, and a read-only map with the pin (with the "Satellite" / "Map" view buttons).
- Card "Units" — description (when there is at least one active unit): "{active} units, {occupied} occupied, {vacant} vacant".
- Units table columns, in order: "#", "Unit", "Tenant", "Type", "Rent", "Water meter", then an unlabelled actions column.
  - "Tenant": the active tenant's name as a link to the tenant's page; "Vacant" for an active unit without a tenant; "—" for an archived unit.
  - "Type" values: "Bedsitter", "Studio", "1 bedroom", "2 bedroom", "3 bedroom", "4+ bedroom", "Shop", "Office", "Other". (The "Type" column is hidden in the phone layout.)
  - "Rent" is the unit's default rent.
- Row actions (active units only):
  - "Enrol" — only on a vacant unit and with `tenants.manage`. Opens "Enrol tenant" with this property and unit already chosen.
  - Pencil icon, tooltip "Edit" — with `properties.manage`. Opens "Edit unit".
  - Archive icon, tooltip "Archive" — with `properties.manage`.
- Empty state: "No units yet" / "Add each rentable unit with its default rent, or several numbered units at once. Tenants are enrolled into units." with "Add several" and "Add unit" buttons (with `properties.manage`).

##### Archive a unit

- Confirm dialog: title "Archive unit"; body "Archive unit {label}? Records are kept."; buttons "Archive" (red) and "Cancel".
- Success notification: "Unit archived".
- Refused when the unit has an active tenant: "That unit already has an active tenant." (code `unit_occupied`).
- There is no un-archive action in the app.

#### Add unit window

- Title: "Add unit". Requires `properties.manage`.
- Fields:
  - "Label text" — placeholder "e.g. A".
  - "Number" — placeholder "e.g. 1"; whole number, 0 or more.
  - "Use the text as" — two choices: "As a prefix ({text}1)" (default) and "As a suffix (1{text})". ({text} is what was typed in "Label text", or "A" while it is empty, e.g. "As a prefix (A1)" / "As a suffix (1A)".)
  - A live line: "Label: {composed label}", or "Enter label text, a number, or both." while both are empty.
  - "Type" — required; options "Bedsitter", "Studio", "1 bedroom", "2 bedroom", "3 bedroom", "4+ bedroom", "Shop", "Office", "Other". Default "1 bedroom".
  - "Default rent (KSh)" — required.
  - "Water meter number" — optional.
- The unit's label is the text and the number joined: text then number for prefix (A1), number then text for suffix (1A). Text only or number only is allowed.
- Validation messages: "Enter label text, a number, or both"; "Type is required"; "Enter an amount like 19000 or 19000.50".
- Buttons: "Cancel", "Save".
- Confirm dialog: title "Add this unit?"; buttons "Add unit" and "Cancel".
- Success notification: "Unit added".
- Refusal: label already used in this property (ignoring upper/lower case; archived units count): "A unit with this label already exists in this property." (code `duplicate_label`).

#### Edit unit window

- Title: "Edit unit". Requires `properties.manage`.
- Fields: "Label" (required; validation "Label is required"), "Type" (required, same options), "Default rent (KSh)" (required), "Water meter number" (optional; emptying it clears it).
- Buttons: "Cancel", "Save".
- Confirm dialog: title "Save changes to this unit?"; buttons "Save changes" and "Cancel".
- Success notification: "Unit updated".
- Same duplicate-label refusal as above.
- Note grounded in code: the unit's "Default rent" is only the starting value offered when a tenant is enrolled; a tenancy keeps its own monthly rent (edited on the tenant's Tenancy tab).

#### Add several units window

- Title: "Add several units". Opened by "Add several". Requires `properties.manage`.
- Fields:
  - "Label text" — placeholder "e.g. A"; optional.
  - "Start at" — whole number, 0 or more; default 1. Validation: "Enter a whole number, 0 or more".
  - "How many" — required; 1 to 200; default 10. Validation: "Enter 1 to 200".
  - "Use the text as" — "As a prefix ({text}1)" (default) / "As a suffix (1{text})".
  - "Type" — required; default "Bedsitter". Validation: "Type is required".
  - "Default rent (KSh)" — required. Validation: "Enter an amount like 19000 or 19000.50".
- Live preview line: "Creates {n} unit(s): {first}, {second} … {last}. Add water meter numbers later by editing each unit." (for one unit: "Creates 1 unit: {label}. …"; for two: "{first}, {second}"); or "Enter how many units to create." when the numbers are not valid.
- Buttons: "Cancel" and "Add {n} units" (or "Add units" when the count is not valid).
- Confirm dialog: title "Add these units?"; buttons "Add units" and "Cancel".
- Success notification: "{n} units added".
- All or nothing: if any of the labels already exists in the property (ignoring upper/lower case, archived units included), nothing is created and a red message appears in the form: "Already in this property: {comma-separated labels}. Change the label text, prefix/suffix or the starting number."
- All the units get the same type and default rent and no water meter number.
- Server limits not checked in the form: label text at most 20 characters, "Start at" at most 99999 (exceeding either gives "Please check the details you entered.").

---

### Tenants

Sources: `frontend/src/pages/tenants/*`, `backend/app/tenants/router.py`, `schemas.py`, `documents.py`, `service.py`.

#### Tenants list page

- Route: `/tenants`. Main navigation item "Tenants". Requires `tenants.view` ("View tenants").
- Page title: "Tenants". No subtitle, no tabs.
- Header button: "Enrol tenant" — with `tenants.manage` ("Manage tenants"). Goes to `/tenants/new`.
- Filters above the table:
  - Search field, placeholder "Name, phone, account or unit". Results update as you type. (The server also matches the tenant's email and the property name.)
  - Status selector with three choices: "Active" (default), "Ended", "All".
- Table columns, in order: "#", "Tenant", "Phone", "Email", "Account", "Unit", "Status", "Balance".
  - "Tenant" is a link to the tenant's page.
  - "Unit" shows "{unit label} · {property name}".
  - "Status" badge: "Active", "Ended", or "No tenancy" (a tenant record with no tenancy).
  - "Balance": the tenancy's balance; an amount owed is highlighted; a credit prints as "{amount} CR"; "—" when the tenant has no tenancy.
  - Each tenant appears once, with their current tenancy: the active one, otherwise the most recent. Tenants are listed alphabetically by name.
  - "Active" and "Ended" list only tenants whose current tenancy has that status; a tenant with no tenancy appears only under "All".
- Empty states:
  - Nothing at all (no search, "Active" selected): "No tenants yet" / "Enrol a tenant into a vacant unit. TenMS issues the move-in invoice and starts their statement." with an "Enrol tenant" button (with `tenants.manage`).
  - With a search or another status selected: "No tenants match" / "Try a different name, phone, account number or unit, or show all tenancies."
- Load failure: "Could not load tenants."

#### Enrol tenant page (4 steps)

- Route: `/tenants/new`. Requires `tenants.manage`. Reached by "Enrol tenant" on the Tenants page, or "Enrol" on a vacant unit of a property page (which pre-selects the property and unit: `/tenants/new?property={id}&unit={id}`).
- Back link: "Tenants". Page title: "Enrol tenant".
- Stepper with four steps (label / description):
  1. "Tenant" / "Who is moving in"
  2. "Unit and terms" / "Rent, deposit, charges"
  3. "Meter and invite" / "Opening reading, portal"
  4. "Review" / "Move-in invoice"
  On phones the stepper labels are replaced by a line "Step {n} of 4: {step label}".
- Bottom buttons: "Back" (from step 2 on) and "Next" (steps 1–3) / "Enrol tenant" (step 4). A completed earlier step can be clicked in the stepper to go back; later steps cannot be jumped to. Each "Next" validates the current step.

##### Step 1 "Tenant"

- "Title" — optional; options "Mr", "Mrs", "Ms", "Miss", "Dr"; can be cleared.
- "Full name" — required. Validation: "Full name is required".
- "Phone" — optional.
- "Email" — optional; description "Needed to invite them to the tenant portal". Validation: "Enter a valid email".
- "ID or passport number" — optional.
- "Emergency contact name" — optional.
- "Emergency contact phone" — optional.
- Vehicles (shared editor, also on the tenant's Details tab):
  - "Number of vehicles" — description "Cars, motorbikes or other vehicles parked on the property (up to 10)"; 0 to 10; default 0. With 0: "No vehicles."
  - For each vehicle: "Vehicle {n}: registration number" (required, placeholder "e.g. KDA 123A"; shown and stored in upper case) and "Vehicle {n}: colour" (required, placeholder "e.g. White").
  - Validation: "Enter the registration number"; "Use 2 to 20 characters"; "Listed twice" (same registration entered twice); "Enter the colour"; "Use at most 30 characters".

##### Step 2 "Unit and terms"

- "Property" — required, searchable; lists active properties. Validation: "Choose a property". Changing the property clears the unit.
- "Unit" — required, searchable; lists only vacant, active units of the chosen property. Placeholder: "Choose a property first" (disabled until a property is chosen), "Loading units…", then "{n} vacant". When none match: "No vacant units in this property". Validation: "Choose a vacant unit".
- "Move-in date" — required; default today (Nairobi date); shown as e.g. "16 Nov 2026". Validation: "Choose the move-in date". Past and future dates can be chosen.
- "Monthly rent" (KSh) — required; description "Defaults to the unit's rent". Filled from the unit's default rent when a unit is chosen (then editable). Validation: "Monthly rent is required" / "Enter an amount like 19000 or 19000.50".
- "Deposit" (KSh) — optional; description "Billed on the move-in invoice". Also filled from the unit's default rent when a unit is chosen (then editable; may be cleared — blank means no deposit). Validation: "Enter an amount like 19000 or 19000.50".
- "Account number" — optional; placeholder "Allocated automatically"; description "Leave blank to use the next number". A typed account number is stored in upper case.
- Section "Recurring charges" — text: "Billed every month with the rent, and pro-rated on the move-in invoice like the rent."
  - With none: "No recurring charges. Rent and water are billed on their own."
  - Button "Add charge" adds a row with: "Category" (options "Internet", "Service charge", "Power", "Garbage", "Other"; a new row starts as "Internet"), "Name" (starts as the category's name; changing the category renames it unless a custom name was typed), "Monthly amount" (KSh), and a bin icon with tooltip "Remove charge".
  - Validation: "Name is required"; "Enter an amount like 2000".

##### Step 3 "Meter and invite"

- "Opening water reading" (m³) — optional. Description: "Meter {water meter number}, read on the move-in date. The first water bill starts from it." (or, when the unit has no meter number: "Read on the move-in date. The first water bill starts from it."). Validation of a badly typed value shows "Enter an amount like 19000 or 19000.50".
- Checkbox "Invite to the tenant portal" — description "Sends a sign-up link to {email}." when an email was entered; otherwise the checkbox is disabled with "Add an email on the first step to send an invitation." Validation: "Add an email on the first step to invite this tenant".

##### Step 4 "Review"

- Summary, left column: "Tenant" ({title} {full name}), "Phone", "Email", "Vehicles" ("{REG} ({colour}), …" or "None"), "Portal invite" ("Yes" / "No").
- Summary, right column: "Unit" ("{unit label} · {property name}"), "Move-in" (date), "Account" (the typed number in upper case, or "Next number"), "Opening reading" ("{value} m³" or "None").
- Section "Move-in invoice (estimate)" — text: "Rent and charges are pro-rated from the move-in date to the month end. The issued invoice is the final figure." or, when the company bills the first month in full: "This company bills the full first month. The issued invoice is the final figure."
  - Table columns: "#", "Description", "Amount"; followed by a line "Estimated total" with the sum.
  - Lines, in order: "Deposit" (only when the deposit is above zero); "Rent {Month YYYY}" with, when pro-rated, the suffix " ({start day}–{last day} {Mon}, {days}/{days in month} days)"; one line per recurring charge "{charge name} {Month YYYY}{same suffix}"; and, for every later month whose billing run has already been issued, full-month lines "Rent {Month YYYY} (billing run already issued)" and "{charge name} {Month YYYY} (billing run already issued)".
- "Tenancy agreement" file field — description "Optional. The signed agreement as a PDF or photo (PNG or JPEG), up to 10 MB. Uploaded once the tenant is enrolled."; placeholder "Choose a file"; can be cleared. A file over 10 MB shows "The agreement is too large. The limit is 10 MB." and blocks the final step until it is cleared or replaced.
- Submitting ("Enrol tenant") opens a confirm dialog: title "Enrol this tenant?"; buttons "Enrol tenant" and "Cancel".
- If enrolment fails, a red alert on the page: "The tenant was not enrolled. {error message}" (plus the red notification).

##### What enrolling does (success)

- Creates the tenant (or re-uses one, see below) and an active tenancy on the unit; the unit becomes occupied.
- Allocates the next account number when none was typed.
- Saves the recurring charges, and the opening water reading (dated the move-in date) when given.
- Creates and issues the move-in invoice immediately. Its due date is the later of the move-in date and 7 days after today.
- Sends the portal invitation email when "Invite to the tenant portal" was ticked.
- Uploads the agreement file, if one was chosen, after the enrolment.
- Notification: "Tenant enrolled on account {account number}. Move-in invoice {invoice number} issued." plus " Agreement attached." when the file was uploaded. If the agreement upload failed (the enrolment still stands), an extra yellow notification that stays until dismissed: "Tenant enrolled, but the agreement was not uploaded — add it from the tenancy page."
- The app then opens the new tenant's page.

##### Move-in billing rules (from `backend/app/tenants/router.py::_move_in_lines`)

- Pro-rated mode (default): rent and each recurring charge for the move-in month are multiplied by (days remaining in the month, including the move-in day) ÷ (days in the month), rounded to 2 decimals (half up). Moving in on the 1st bills the full month.
- "Full" mode (a company setting, `move_in_charge_mode = full`): the full month is billed whatever the move-in day.
- The deposit is billed in full as its own line when above zero.
- If billing runs for later months have already been issued (e.g. a back-dated move-in), those months' rent and charges are added to the move-in invoice in full.

##### Enrolment rules and refusals

- The unit must be active and vacant: "That unit could not be found." (`unit_not_found`) / "That unit already has an active tenant." (`unit_occupied`).
- The move-in date cannot be earlier than the previous tenancy's move-out date on that unit: "The move-in date is before the previous tenancy's move-out date." (`tenancy_overlap`).
- A typed account number must not already be in use in the company (compared ignoring case): "That account number is already in use." (`duplicate_account_number`).
- Inviting needs an email: "Add an email address for this tenant to invite them." (`tenant_email_required`).
- If the email belongs to an existing tenant record of the company, that tenant record is re-used for the new tenancy: its existing profile is kept (the name, phone etc. typed in step 1 are not applied), and its vehicles are replaced only if vehicles were entered.
- Opening reading: refused if lower than the unit's previous reading — "The meter reading is lower than the previous reading." (`reading_below_previous`); if higher than a later reading — "The meter reading is higher than a later reading for this unit." (`reading_above_next`); or if a different reading on that date is already billed — "A different reading on that date has already been billed." (`reading_already_billed`).
- Inviting a tenant who already has an active portal membership: "That person is already a member of this company." (`already_member`).

#### Tenant page

- Route: `/tenants/{id}`. Requires `tenants.view`. Reached by clicking a tenant's name on the Tenants page, or a tenant's name in a property's Units table.
- Back link: "Tenants". Page title: "{title} {full name}" with the tenant's initials beside it.
- Line under the title: "{unit label}, {property name}"; "Account {account number}"; the phone; the email (each only when present).
- If the tenant does not exist: title "Tenant" and the alert "Tenant not found."
- Header controls:
  - A tenancy selector (only when the tenant has more than one tenancy). Each option reads "{unit label} · {property name} ({start date} to {end date})" with "now" in place of the end date for a current tenancy. The page shows the active tenancy by default, otherwise the most recent one. Everything below (cards and tabs other than "Details") is for the selected tenancy.
  - "Record payment" — with `payments.record`, when there is a tenancy. Opens the record-payment window (documented in the Payments slice); the amount is pre-filled with the balance when the tenant owes money.
- Four summary cards (when there is a tenancy):
  - "Balance" — the balance, with the hint "Owed by the tenant" (positive), "In credit" (negative, shown as "{amount} CR"), or "Settled" (zero).
  - "Monthly rent" — hint "Plus {n} recurring charge" / "Plus {n} recurring charges", or "No recurring charges".
  - "Deposit held" — hint "of {deposit charged} charged", with a progress bar.
  - "Tenancy" — badge "Active" or "Ended"; hint "Since {start date}" or "Ended {end date}".
- Tabs, in order: "Details", "Tenancy", "Statement", "Invoices", "Payments", "Water". The page opens on "Tenancy". When the tenant has no tenancy, only "Details" is available (the others are disabled).

##### "Details" tab

- Card "Tenant details" — description "Contact details shown on invoices and used for the tenant portal invitation, and the tenant's vehicles."
- Fields: "Title" (options "Mr", "Mrs", "Ms", "Miss", "Dr"; can be cleared), "Full name" (required), "Phone", "Email", "ID or passport number", "Emergency contact name", "Emergency contact phone", and the vehicles editor ("Number of vehicles", then "Vehicle {n}: registration number" / "Vehicle {n}: colour" — same rules as in enrolment).
- Validation: "Full name is required"; "Enter a valid email"; the vehicle messages above.
- Button: "Save details" (enabled only when something has changed). The code shows the form to anyone who can open the page; saving requires `tenants.manage` on the server (otherwise "You do not have permission to do that.").
- Confirm dialog: title "Save tenant details?"; buttons "Save details" and "Cancel".
- Success notification: "Tenant details saved".
- Refusal: "Another tenant already uses this email." (`duplicate_email`).

##### "Tenancy" tab

Contains, top to bottom: the tenancy summary card, the "Tenancy agreement" card, and — for an active tenancy only — "Rent and recurring charges" and "Move-out charges".

**Tenancy summary card**

- Title: "{unit label} · {property name}". Description: "Since {start date}" (active) or "{start date} to {end date}" (ended).
- Facts: "Account number"; "Monthly rent"; "Recurring charges" (their monthly total, or "None"); "Deposit charged"; "Deposit held"; "Tenant portal" ("Signed up" / "Not signed up" / "No email on file").
- Buttons on the card (each appears only when it applies):
  - "Invite to portal" — when the tenant has an email and has not signed up; requires `tenants.manage`.
  - "Apply deposit" — when a deposit is held (above zero); requires `tenancies.end`. Available on active and ended tenancies.
  - "Refund" — when the balance is a credit (below zero); requires `tenancies.end`. Available on active and ended tenancies.
  - "End tenancy" — when the tenancy is active; requires `tenancies.end`.

**Invite to portal**

- Confirm dialog: title "Send a portal invitation to {email}?"; buttons "Send invitation" and "Cancel".
- Success notification: "Invitation sent to {email}".
- What it does: emails the tenant (subject "You have been invited to TenMS") a link to accept the invitation and set up their tenant-portal account; the link is valid for 7 days. Accepting links the account to this tenant record. The button can be used again to send a new invitation while the tenant has not signed up.
- Refusals: "Add an email address for this tenant to invite them." (`tenant_email_required`); "That person is already a member of this company." (`already_member`).

**Apply deposit window**

- Title: "Apply deposit". Text: "Credits the deposit held ({amount}) to the balance. Any amount beyond what the tenant owes becomes a credit you can refund."
- Field: "Amount" (KSh) — required; pre-filled with the whole deposit held. Validation: "Enter an amount greater than zero"; "At most the {KSh amount} deposit held".
- Buttons: "Cancel", "Apply deposit".
- Confirm dialog: title "Apply the deposit to the balance?"; buttons "Apply deposit" and "Cancel".
- Success notification: "Deposit applied to the balance". The statement gains a credit entry "Deposit applied to balance" dated today, and the deposit held drops by that amount.
- Refusals: "No deposit is held for this tenancy." (`no_deposit_held`); "That is more than the deposit held for this tenancy." (`deposit_exceeds_held`).

**Record refund window**

- Opened by "Refund". Title: "Record refund". Text: "Money paid back to the tenant out of their credit of {amount}. To return a deposit, apply it to the balance first."
- Fields: "Amount" (KSh) — required; pre-filled with the whole credit. "Reason" — required; placeholder "Credit returned by M-Pesa".
- Validation: "Enter an amount greater than zero"; "A refund can be at most the credit of {KSh amount}"; "Say why the money was paid back".
- Buttons: "Cancel", "Record refund".
- Confirm dialog: title "Record this refund?"; buttons "Record refund" and "Cancel".
- Success notification: "Refund recorded". The statement gains a refund entry dated today with the reason as its description; the credit moves toward zero. The app records that the money was paid back; it does not itself send money.
- Refusal: "A refund can only pay back the tenant's credit. Apply the deposit to the balance first if you are returning it." (`refund_exceeds_credit`).

**End tenancy window**

- Opened by "End tenancy". Title: "End tenancy". Requires `tenancies.end`.
- Text: "Moves the tenant out of {unit label} and marks the unit vacant. A final water reading and any move-out charges are billed on a final invoice."
- Fields:
  - "Move-out date" — required; default today; cannot be before the move-in date. Validation: "Choose the move-out date".
  - "Final water reading" (m³) — optional; description "Optional. Leave blank to skip the final water bill." Validation: "Enter a reading like 1250 or 1250.5".
  - "Settling the charges" — two choices: "Deduct from the deposit" and "Tenant pays the charges". Default "Deduct from the deposit" when a deposit is held; when none is held the control is disabled on "Tenant pays the charges".
    - Help text, one of: "No deposit is held for this tenancy, so the tenant pays the charges." / "The whole deposit held is credited on the final invoice. Any credit left over is paid back with Refund." / "The deposit stays held. Once the tenant has paid, use Apply deposit and then Refund to return it."
- Settlement summary (updates with the choice): "Current balance"; "Move-out charges" (total of pending charges); "Deposit held"; and a result line labelled "Refund due", "Tenant owes" or "Settled" = current balance + move-out charges − deposit held (the deposit is subtracted only with "Deduct from the deposit"). Footnote: "Before any final water bill." While loading: "Loading move-out charges…"; on failure: "Could not load the move-out charges."
- Buttons: "Cancel", "End tenancy now" (red).
- Confirm dialog: title "End this tenancy?"; buttons "End tenancy" (red) and "Cancel".
- Success notification: "Tenancy ended." followed, when they apply, by "Final invoice {number} issued." and "Deposit of KSh {amount} applied."
- What ending does (from `backend/app/tenants/router.py::end_tenancy`):
  - The tenancy becomes "Ended" with the move-out date; the unit becomes vacant.
  - Any draft invoices of the tenancy are voided.
  - A final invoice is created and issued (due today) with: a water line "Water {m³} m³ × {rate} (final reading)" when a final reading was given (measured from the last billed reading, otherwise the opening reading, otherwise the unit's latest reading on or before the move-out date); one line per pending move-out charge; and, with "Deduct from the deposit", a negative line "Deposit applied" for the whole deposit held. If there would be no lines, no final invoice is created.
  - Rent is not pro-rated or adjusted at move-out.
  - With "Deduct from the deposit", any amount of the deposit beyond what is owed leaves a credit, which is paid back with "Refund".
- Refusals: "This tenancy has already ended." (`tenancy_ended`); "The move-out date cannot be before the move-in date." (`end_before_start`); with a final reading: "There is no earlier meter reading to bill water from." (`no_previous_reading`), "The move-out date must be after the last billed meter reading." (`end_before_last_reading`), "The meter reading is lower than the previous reading." (`reading_below_previous`), "The meter reading is higher than a later reading for this unit." (`reading_above_next`), "A different reading on that date has already been billed." (`reading_already_billed`).
- After ending: the "Rent and recurring charges" and "Move-out charges" cards disappear from the Tenancy tab; "Apply deposit", "Refund" and the agreement card remain.

**"Tenancy agreement" card**

- Title: "Tenancy agreement". Description: "The signed agreement, as a PDF or a photo (PNG or JPEG), up to 10 MB."
- No file: "No agreement attached." and a button "Upload agreement" (with `tenants.manage`).
- With a file: the file name, "{size} · uploaded {date}" (size as "{n} KB" or "{n.n} MB"), and buttons "View" (anyone who can open the page), "Replace" and "Remove" (both with `tenants.manage`).
- One agreement per tenancy. Shown for active and ended tenancies.
- Upload / replace: choosing a file opens a confirm dialog — title "Attach this file as the tenancy agreement?"; buttons "Attach agreement" and "Cancel". Success notification: "Agreement uploaded" or "Agreement replaced" (the old file is deleted).
- "View" opens the preview window titled "Tenancy agreement" (PDF shown as a document, PNG/JPEG as an image), with "Open in new tab" and "Download PDF" / "Download".
- "Remove": confirm dialog title "Remove the agreement?"; body "{file name} will be deleted from this tenancy."; buttons "Remove agreement" (red) and "Cancel". Success notification: "Agreement removed".
- Limits and messages (shown in red on the card): over 10 MB — "The agreement is too large. The limit is 10 MB."; not a PDF, PNG or JPEG — "Upload the agreement as a PDF, PNG or JPEG file." (`unsupported_file_type`). The type is decided from the file's content, not its name. On viewing or removing: "This tenancy has no agreement attached." (`no_agreement`); "The agreement file could not be found. Upload it again." (`file_missing`).

**"Rent and recurring charges" card (active tenancy only)**

- Title: "Rent and recurring charges". Description: "Changes apply from the next billing run. Issued invoices are not changed."
- Fields: "Monthly rent" (KSh, required; validation "Enter an amount like 19000") and the recurring-charges editor (as in enrolment step 2: "Category", "Name", "Monthly amount", "Remove charge", "Add charge"; "No recurring charges. Rent and water are billed on their own."; validation "Name is required" / "Enter an amount like 2000").
- Button: "Save changes" (enabled only when something has changed). The form is shown to anyone who can open the page; saving requires `tenants.manage` on the server.
- Confirm dialog: title "Save rent and charges?"; buttons "Save changes" and "Cancel".
- Success notification: "Rent and charges saved. They apply from the next billing run."
- Refusal: "This tenancy has already ended." (`tenancy_ended`).

**"Move-out charges" card (active tenancy only)**

- Title: "Move-out charges". Description: "Damages and other charges to bill when the tenant moves out. Nothing is billed until you end the tenancy; they then go on the final invoice."
- Table columns: "#", "Charge", "Category", "Amount", then unlabelled actions (pencil = edit, bin = remove; both with `tenancies.end`). Under the table: "Total {sum}". Only charges not yet billed are listed.
- With none: "No move-out charges." While loading: "Loading charges…". On failure: "Could not load the move-out charges."
- Button: "Add move-out charge" (with `tenancies.end`).
- Add / edit window — title "Add move-out charge" / "Edit move-out charge":
  - "Category" — "Damages" (default) or "Other".
  - "Description" — required; placeholder "Broken window pane"; max 200 characters. Validation: "Describe the charge"; "Keep it under 200 characters".
  - "Amount" (KSh) — required. Validation: "Enter an amount greater than zero"; "At most KSh 10,000,000.00".
  - Buttons: "Cancel" and "Add charge" / "Save charge".
  - Confirm dialog: title "Save this move-out charge?"; buttons "Save charge" and "Cancel".
  - Success notification: "Charge added" / "Charge updated".
- Remove: confirm dialog title "Remove this charge?"; body "{description} ({amount}) will not be billed at move-out."; buttons "Remove charge" (red) and "Cancel". Success notification: "Charge removed".
- Refusals: "This charge is already on the final invoice and can no longer be changed." (`charge_billed`); "This tenancy has already ended." (`tenancy_ended`).

##### "Statement" tab

- Card "Statement". Description: "{n} entries, oldest first. Charges raise the balance; payments and credits lower it."
- Button "Preview PDF" — opens the preview window titled "Statement of account".
- Table columns: "#", "Date", "Description", "Charges", "Credits", "Balance" (running balance). On phones "Charges"/"Credits" are replaced by a single signed "Amount".
- A late-penalty entry shows a "Waive" button for users with `penalties.waive` ("Waive late penalties"), or a "Waived" badge once waived.
  - "Waive" opens the window "Waive late penalty": field "Reason" (required; description "Kept on the audit trail."; max 200 characters; validation "A reason is required"); buttons "Cancel" and "Waive penalty"; confirm dialog title "Waive this late penalty?" with buttons "Waive penalty" and "Cancel"; success notification "Penalty waived".
- Empty: "No entries yet" / "Invoices, payments and adjustments for this tenancy appear here." Load failure: "Could not load statement."

##### "Invoices" tab

- Card "Invoices". Table columns: "#", "Invoice", "Period", "Kind", "Status", "Charges", "Total", "Balance due", then an unlabelled column with a "PDF" button (only for numbered, i.e. issued, invoices; opens the preview window "Invoice {number}").
  - "Invoice" is the invoice number (or "Draft") and links to the invoice page (`/invoices/{id}`, Billing slice).
  - "Period" as "{Month YYYY}". "Kind": "Move-in", "Monthly" or "Final". "Status" badges: "Draft", "Open", "Closed", "Void".
  - Newest period first.
- Empty: "No invoices yet" / "The move-in invoice and every monthly invoice for this tenancy appear here." Load failure: "Could not load invoices."

##### "Payments" tab

- Card "Payments". Table columns: "#", "Date", "Reference", "Method", "Invoice", "Status", "Amount".
  - "Method": "M-Pesa", "Bank", "Cash", "Other". "Invoice": the invoice number as a link (or "View invoice"), or "—". "Status" badges: "Matched", "Unmatched", "Reversed".
  - Newest first.
- Empty: "No payments yet" / "Payments matched to this account number appear here, newest first." Load failure: "Could not load payments."

##### "Water" tab

- Card "Water readings". Description: "Meter readings during this tenancy, from the opening reading."
- Table columns: "#", "Date", "Reading" ("{value} m³"), "Used" ("Opening" for the first row, then "{difference from the previous row} m³").
- Covers the unit's readings from the tenancy's opening reading up to its end date, oldest first. Read-only here; readings are entered on the Meter readings page.
- Empty: "No readings yet" / "Readings entered on the meter readings page for this unit appear here." Load failure: "Could not load water readings."

---

### Readings

Sources: `frontend/src/pages/readings/ReadingsPage.tsx`, `readings.ts`, `backend/app/readings/router.py`, `service.py`, `schemas.py`.

#### Meter readings page

- Route: `/readings`. Main navigation item "Meter readings". Requires `readings.view` ("View meter readings"). Saving requires `readings.manage` ("Enter meter readings").
- Page title: "Meter readings". No subtitle, no tabs.
- Header: an orange badge "Unsaved readings" while typed values have not been saved; and the save button (only with `readings.manage`) labelled "Save readings", or "Save {n} readings" when more than one reading has changed. The button is disabled when nothing has changed or when any typed value is not a valid number.
- Controls above the grid:
  - "Property" — searchable list of the company's active properties; the first property (alphabetically) is selected when the page opens.
  - "Reading date" — defaults to today (Nairobi date); future dates cannot be chosen; shown as e.g. "16 Nov 2026".
- Grid: one row per active unit of the property (occupied or vacant). Columns, in order: "#", "Unit", "Tenant", "Meter", "Previous", "Read on", "Reading", "Used", "Check".
  - "Tenant": the active tenant's name, or "Vacant".
  - "Meter": the unit's water meter number, or "—".
  - "Previous": the unit's latest reading before the chosen date, as "{value} m³"; "Read on": that reading's date.
  - "Reading": an input box (unit m³) for the reading on the chosen date. If a reading was already saved for that date it is shown in the box and can be corrected.
  - "Used": typed reading − previous reading, as "{value} m³", updated as you type ("—" when either is missing).
  - "Check": warning badges, updated as you type — "Lower than previous" (the reading is below the previous one) and "Unusual jump" (the usage is more than 3 times the unit's recent average usage; the average is taken over up to the last 3 reading-to-reading periods before the date). "—" when there is nothing to check.
  - ("Meter" and "Read on" are hidden in the phone layout.)
- A badly typed value shows under its box: "Enter a reading like 1250 or 1250.5".
- Only rows that are new or changed are saved. Leaving a box blank saves nothing for that unit; clearing a box does not delete a saved reading (there is no delete).
- Saving:
  - Normal case — confirm dialog title "Save {n} reading?" / "Save {n} readings?"; buttons "Save readings" and "Cancel".
  - When any changed reading is lower than its previous reading — a different dialog: title "Save readings lower than before?"; body "{unit labels, comma-separated} reads lower than the previous reading. Save only if the meter was replaced or reset; the lower reading becomes the new starting point and that month's water line is billed at zero for you to adjust." ("read" instead of "reads" for several units); buttons "Save anyway" and "Go back".
  - Success notification: "{n} reading saved" / "{n} readings saved".
  - Saving is all or nothing: if one reading is refused, none is saved; the refused unit's box is focused and shows the message, and the same message appears as a red notification.
  - After a save, the water lines of draft invoices for those units' active tenancies are recalculated (lines that staff edited by hand are left alone).
- Changing the property or the date with unsaved values asks first: title "Discard unsaved readings?"; body "The readings you typed for this property and date have not been saved."; buttons "Discard readings" (red) and "Keep editing". Closing or reloading the browser tab with unsaved values triggers the browser's own leave-page warning. Moving to another page inside the app does not warn (only the "Unsaved readings" badge indicates it).
- Empty / error states:
  - No properties: "No properties yet" / "Add a property and its units before entering meter readings." with the button "Go to properties".
  - Property has no units: "No units in this property" / "Add units to the property to record their water meter readings."
  - Load failure: "Could not load the readings."

#### Reading rules (server)

- One reading per unit per date. Saving again on the same date corrects that date's reading.
- A reading lower than the unit's previous (earlier-dated) reading is refused — "The meter reading is lower than the previous reading." (`reading_below_previous`) — unless it is saved through the "Save anyway" dialog (meter replaced or reset).
- A reading higher than a later-dated reading of the same unit is refused: "The meter reading is higher than a later reading for this unit." (`reading_above_next`). This applies when entering or correcting a reading for a past date.
- A reading that is already on an issued invoice (status "Open" or "Closed") cannot be changed to a different value: "A different reading on that date has already been billed." (`reading_already_billed`). Readings used only by draft invoices can still be corrected.
- Two people saving the same unit and date at the same moment: "Someone saved a reading for this unit and date at the same time. Try again." (`reading_conflict`).
- A unit that has been archived or removed meanwhile: "That unit could not be found." (`unit_not_found`).
- "Each unit can only have one reading per date." (`duplicate_unit`) exists as a server refusal; the page sends each unit once, so it is not expected in normal use.
- Readings are numbers with up to 2 decimals, zero or more.
- Readings also enter the system from two other places in this slice: the "Opening water reading" at enrolment (dated the move-in date) and the "Final water reading" when ending a tenancy (dated the move-out date).

---

#### Error messages seen in this slice

Code -> user-facing text (`frontend/src/pages/auth/errors.ts`). Shown as a red notification unless noted.

| Code | Message | Where it arises in this slice |
|---|---|---|
| `duplicate_name` | "A property with this name already exists." | New / edit property |
| `duplicate_label` | "A unit with this label already exists in this property." | Add / edit unit. ("Add several units" shows its own in-form text instead: "Already in this property: {labels}. Change the label text, prefix/suffix or the starting number.") |
| `unit_occupied` | "That unit already has an active tenant." | Archive property, archive unit, enrol |
| `unit_not_found` | "That unit could not be found." | Enrol, save readings |
| `not_found` | "That record could not be found." | Any record removed meanwhile |
| `forbidden` | "You do not have permission to do that." | Any action the role does not allow |
| `validation_error` | "Please check the details you entered." | Server-side field checks (e.g. too-long text, out-of-range number) |
| `tenancy_overlap` | "The move-in date is before the previous tenancy's move-out date." | Enrol |
| `duplicate_account_number` | "That account number is already in use." | Enrol |
| `duplicate_email` | "Another tenant already uses this email." | Save tenant details (also possible at enrol) |
| `tenant_email_required` | "Add an email address for this tenant to invite them." | Enrol with invite, Invite to portal |
| `already_member` | "That person is already a member of this company." | Invite to portal / enrol with invite |
| `tenant_not_found` | "That tenant no longer exists (an import was rolled back). Refresh and try again." | Enrol (race with an import rollback) |
| `tenancy_ended` | "This tenancy has already ended." | Save rent and charges, end tenancy, move-out charges |
| `end_before_start` | "The move-out date cannot be before the move-in date." | End tenancy |
| `end_before_last_reading` | "The move-out date must be after the last billed meter reading." | End tenancy with a final reading |
| `no_previous_reading` | "There is no earlier meter reading to bill water from." | End tenancy with a final reading |
| `reading_below_previous` | "The meter reading is lower than the previous reading." | Enrol (opening reading), end tenancy (final reading), save readings |
| `reading_above_next` | "The meter reading is higher than a later reading for this unit." | Same three places |
| `reading_already_billed` | "A different reading on that date has already been billed." | Same three places |
| `reading_conflict` | "Someone saved a reading for this unit and date at the same time. Try again." | Save readings |
| `duplicate_unit` | "Each unit can only have one reading per date." | Save readings (not expected in normal use) |
| `charge_billed` | "This charge is already on the final invoice and can no longer be changed." | Edit / remove move-out charge |
| `no_deposit_held` | "No deposit is held for this tenancy." | Apply deposit |
| `deposit_exceeds_held` | "That is more than the deposit held for this tenancy." | Apply deposit |
| `refund_exceeds_credit` | "A refund can only pay back the tenant's credit. Apply the deposit to the balance first if you are returning it." | Refund |
| `unsupported_file_type` | "Upload the agreement as a PDF, PNG or JPEG file." | Agreement upload (shown on the card) |
| `file_too_large` | On the agreement card: "The agreement is too large. The limit is 10 MB." (The generic text for this code elsewhere is "The file is too large. The limit is 5 MB.") | Agreement upload |
| `no_agreement` | "This tenancy has no agreement attached." | View / remove agreement |
| `file_missing` | "The agreement file could not be found. Upload it again." | View agreement |
| (any other) | "Something went wrong. Please try again." | Fallback |

#### Glossary candidates

- **Property** — a building or site the company manages; has a name and optional place details (county, sub-county, estate, location, place description, map pin) and contains units.
- **Unit** — a rentable space in a property, identified by its label (e.g. "A1"); has a type, a default rent and an optional water meter number. Tenants are enrolled into units.
- **Label** — a unit's name within its property; unique within the property (ignoring upper/lower case).
- **Default rent** — the unit's standard monthly rent; offered as the starting "Monthly rent" and "Deposit" when a tenant is enrolled.
- **Archived** — a property or unit taken out of use; hidden unless "Show archived" is on; its records are kept. Only possible when no active tenant is in it.
- **Vacant / Occupied** — an active unit without / with an active tenancy.
- **Tenant** — the person's record (name, contacts, ID, emergency contact, vehicles).
- **Tenancy** — one tenant's stay in one unit, with its own move-in date, monthly rent, deposit, recurring charges, account number and status. A tenant can have several tenancies over time.
- **Status "Active" / "Ended" / "No tenancy"** — a tenancy that is running; one that has been ended (moved out); a tenant record with no tenancy.
- **Enrol** — register a tenant into a vacant unit; starts the tenancy and issues the move-in invoice.
- **Account number** — the tenancy's reference for payments; allocated automatically ("Next number") unless typed; stored in upper case; unique in the company.
- **Move-in invoice** — the first invoice, issued at enrolment: deposit plus rent and recurring charges for the rest of the move-in month.
- **Pro-rated** — the first month's rent and recurring charges charged only for the days from the move-in date to the month end ({days}/{days in month}); not applied when the company bills the full first month or the move-in is on the 1st.
- **Recurring charges** — monthly charges billed with the rent (categories "Internet", "Service charge", "Power", "Garbage", "Other").
- **Deposit charged** — the deposit amount billed on the move-in invoice.
- **Deposit held** — the part of the deposit the company currently holds: what was charged and covered by payments, less amounts applied and refunded.
- **Apply deposit** — credit some or all of the deposit held to the tenant's balance.
- **Refund** — record money paid back to the tenant out of a credit balance.
- **Balance** — what the tenancy owes (positive; "Owed by the tenant"), is owed (negative; "In credit", shown "CR"), or "Settled" (zero).
- **Move-out charges** — "Damages" or "Other" charges recorded during an active tenancy; billed only on the final invoice when the tenancy is ended.
- **End tenancy** — record the move-out: the unit becomes vacant, a final invoice is issued when there is anything to bill.
- **Final invoice** — the invoice issued at move-out with the final water bill, move-out charges and, if chosen, the "Deposit applied" credit.
- **Settling the charges** — the choice at move-out between "Deduct from the deposit" and "Tenant pays the charges".
- **Tenancy agreement** — the signed agreement file (PDF, PNG or JPEG, up to 10 MB) attached to a tenancy.
- **Tenant portal / portal invitation** — the tenant's own sign-in area; "Invite to portal" emails a sign-up link valid for 7 days. Portal status: "Signed up", "Not signed up", "No email on file".
- **Statement** — the tenancy's running account: charges, payments and credits, oldest first, with a running balance.
- **Meter reading / Reading** — a water meter value (m³) for a unit on a date.
- **Opening reading** — the water reading at move-in; the first water bill is measured from it.
- **Final water reading** — the water reading at move-out, billed on the final invoice.
- **Previous** — on the Meter readings page, the unit's latest reading before the chosen date.
- **Used** — the difference between a reading and the previous one, in m³.
- **"Lower than previous"** — check flag: the reading is below the previous reading (expected only when a meter was replaced or reset).
- **"Unusual jump"** — check flag: usage more than 3 times the unit's recent average.
- **Kind (of invoice)** — "Move-in", "Monthly" or "Final".

#### UNSURE items

- UNSURE: "Details" tab and "Rent and recurring charges" form — the frontend shows the forms and their "Save details" / "Save changes" buttons to anyone with `tenants.view`; only the server enforces `tenants.manage` (the user would get "You do not have permission to do that."). I did not find a frontend guard hiding them; confirm on screen with a view-only role.
- UNSURE: Meter readings page for a user with `readings.view` but not `readings.manage` — the code hides only the save button; the reading boxes still appear editable (and the "Unsaved readings" badge would show) but cannot be saved. Not verified on screen.
- UNSURE: the "Download" files of the "Meter readings" table — the export reads cell text and falls back to an input's value for the "Reading" column; not verified what the file actually contains for typed-but-unsaved values.
- UNSURE: exact wording/behaviour of the browser's leave-page warning with unsaved readings (browser-controlled, not app text).
- UNSURE: the format of automatically allocated account numbers (a code comment gives the example "A1001"; the format comes from a company setting outside this slice).
- UNSURE: the full content of the portal invitation email beyond what `create_invitation` shows (subject "You have been invited to TenMS"; body mentions "your tenant portal" and "valid for 7 days"), and what the tenant sees on accepting (Auth/Portal slices).
- UNSURE: the "Record payment" window opened from the tenant page (`RecordPaymentModal`) — belongs to the Payments slice; not documented here.
- UNSURE: where in the app the company's "bill the full first month" option (`move_in_charge_mode`) and the water rate are set (Company settings slice); only their effect on enrolment/final invoice is documented here.
- UNSURE: per-property water rate override (`water_rate_override`) exists in the backend and is used for the final water line, but no field for it appears in the property form in this slice — it does not seem to be settable from these screens.
- UNSURE: whether late-penalty entries and their "Waive" button are otherwise documented (Billing slice owns penalties); only what the Statement tab renders is recorded here.
- UNSURE: in step 3 of enrolment a badly typed opening reading shows "Enter an amount like 19000 or 19000.50" (the money message is reused for the reading); this is what the code does but looks unintended.
- UNSURE: the stacked (phone) layout details of each table were not verified on screen; only the `hideOnMobile` / `mobileOnly` column flags were read.


---

## 2b. Back office: Billing, Invoices, Payments

### Conventions shared by every page in this slice

Sources: `frontend/src/ui/DataTable.tsx`, `Money.tsx`, `format.ts`, `dates.ts`, `confirm.tsx`, `lib.ts`, `auth/RequirePerm.tsx`, `layout/BackOfficeShell.tsx`.

- **Left navigation (group of operations links):** "Billing" (`/billing`), "Invoices" (`/invoices`), "Payments" (`/payments`). "Billing" and "Invoices" are shown only with permission `billing.view`; "Payments" only with `payments.view`.
  - Nav badge on "Billing": the word "Draft" when any billing run has status draft.
  - Nav badge on "Payments": a number = count of unmatched (suspense) payments. The count comes from the dashboard data, so it is only loaded for users who also hold `dashboard.view`.
- **No access:** a user who opens a page without the page permission sees page title "No access", with "Your role does not include this page" / "Ask a company admin to change your role's permissions if you need it."
- **Company admins hold every permission.** Staff hold the permissions of their role.
- **Permissions used in this slice** (key — label — description, from `backend/app/auth/permissions.py`):
  - `billing.view` — "View billing runs and invoices" — "Open billing runs and invoices and download invoice PDFs."
  - `billing.manage` — "Run billing" — "Generate, refresh and issue billing runs."
  - `invoices.edit` — "Edit invoice lines" — "Add, change and remove lines on an invoice."
  - `invoices.void` — "Void invoices" — "Void an issued invoice."
  - `penalties.waive` — "Waive late penalties" — "Waive a late rent penalty." (the waive button itself is on the tenant page, outside this slice)
  - `payments.view` — "View payments" — "See recorded payments and the suspense list."
  - `payments.record` — "Record payments" — "Record payments, upload M-Pesa statements and assign suspense payments."
  - `payments.reverse` — "Reverse payments" — "Reverse a recorded payment."
  - The default "Staff" role starts with all of these except `penalties.waive` (and no `settings.*`).
- **Tables (shared DataTable):**
  - Every table has a leading "#" column numbering rows 1, 2, 3… (continuing across pages).
  - Paged tables show 10 rows per page; when there are more, a pager appears below with "Showing {first}–{last} of {total}".
  - Paged tables that have a caption show, at the top right, "{n} record"/"{n} records" and a "Download" button. Its menu is headed "All {n} record(s)" and offers "CSV", "Excel", "PDF". The download contains every row (not only the page shown), exactly as the cells display, without the actions column. "PDF" opens the PDF preview window (see below); CSV and Excel download directly.
  - There is no column sorting and no built-in table search; search/filter boxes are page-specific (listed per page).
  - Empty cells show a dimmed "—".
  - On phones, tables become stacked label: value blocks; columns marked "hidden on phones" below are left out there.
- **Money:** inside tables amounts print without the "KSh" prefix (e.g. "19,000.00"); elsewhere as "KSh 19,000.00". Balance-type figures that are negative (a credit) print as "{amount} CR" (e.g. "KSh 500.00 CR" / "500.00 CR"). Plain amounts that are negative print with a minus sign.
- **Dates:** shown as "D MMM YYYY" (e.g. "16 Nov 2026"); months as "MMMM YYYY" (e.g. "November 2026"). Business dates are Nairobi (Africa/Nairobi) dates.
- **Confirm-before-save:** almost every write first opens a small confirmation dialog. Unless noted otherwise its body text is "Nothing is saved until you confirm." and the cancel button is "Cancel".
- **Notifications:** success = a teal toast with the message only (no title). Errors = a red toast with the friendly error text (see "Error messages seen in this slice"); unknown errors read "Something went wrong. Please try again."
- **PDF preview window** (`PdfPreviewModal`): a large window titled with the document name, with buttons "Open in new tab" and "Download PDF" (icon-only on phones, with the same tooltips) and a close button. If loading fails: alert titled "Could not load the file" with the error text and a "Try again" button.

### Billing

#### Billing runs list — `/billing`

- **How to get there:** left nav "Billing". Requires `billing.view`.
- **Page title:** "Billing". No subtitle, no tabs.
- **Header action:** button "Generate run" — only with `billing.manage`.
- **Card title:** "Billing runs".
- **Table columns (in order):** "#", "Period", "Status", "Invoices", "Charges", "Generated" (hidden on phones), "Issued".
  - "Period" is the month ("MMMM YYYY") and is a link to the run (`/billing/{id}`).
  - "Status" badge: "Draft" or "Issued".
  - "Invoices" = number of invoices in the run, void invoices excluded. "Charges" = sum of new charges of those invoices (void excluded; balances brought forward not included).
  - "Generated" = date the run was created. "Issued" = date issued, or "—".
  - Rows are ordered newest period first.
  - Table features: 10 per page with pager; "Download" (CSV / Excel / PDF). No search or filters.
- **Empty state:** title "No billing runs yet", text "Generate a run for next month. TenMS drafts an invoice per active tenancy for you to check before issuing.", with a "Generate run" button (only with `billing.manage`).
- **Load failure:** "Could not load billing runs."

#### "Generate billing run" dialog

- **Opened by:** "Generate run" (header or empty state). Requires `billing.manage`.
- **Dialog title:** "Generate billing run".
- **Intro text:** "Creates a draft invoice for every active tenancy: rent, recurring charges and water from the latest meter readings. Nothing is sent until you review and issue the run."
- **Field:** "Billing month" (required; month picker; shown as "MMMM YYYY"). Default: next month (the 1st of the month after today, Nairobi time).
- **Buttons:** "Cancel", "Generate drafts" (disabled while no month is chosen).
- **Confirmation:** title "Generate this billing run?", body "Nothing is saved until you confirm.", buttons "Generate" / "Cancel".
- **On success:** no toast; the dialog closes and the app opens the new run's page (`/billing/{id}`).
- **Errors (shown under the "Billing month" field):**
  - a run already exists for that month — "A billing run for that month already exists."
  - the month is not after the latest existing run — "The billing period must be after the latest billing run."
  - "The billing period must be the first day of a month." (not reachable from the month picker in normal use)

#### How a run is generated (rules, from `backend/app/billing/runs.py`)

- One run per month per company; a new run's month must be later than every existing run's month (you cannot generate an earlier or the same month).
- A draft "Monthly" invoice is created for every tenancy that is **active**, whose move-in (start) date is **before the 1st of the billing month**, and that is **not already billed for that month**. "Already billed" means: it has a non-void invoice (draft included) covering that month (its monthly invoice, or a move-in invoice that already included the month), or it is an imported tenancy whose opening balance was recorded as billed through that month.
- A tenancy that starts in the billing month itself (or later) is not in the run; its move-in invoice covers that month. (The move-in invoice — deposit plus first-month rent and recurring charges, pro-rated by days remaining unless the company charges the full first month — is created when a tenant is enrolled; that is outside this slice.)
- **Lines put on each draft:**
  1. **Rent:** description "Rent {Month YYYY}", amount = the tenancy's monthly rent. Monthly runs do not pro-rate.
  2. **Water** (only if the unit has at least one meter reading): (current reading − previous reading) × water rate. The rate is the property's own water rate if it has one, otherwise the company's water rate. "Current" is the unit's latest reading dated on or before the day the run is generated; "previous" is the reading the tenancy was last billed up to, else its opening reading, else the unit's reading before the current one. Description: "Water (Prev: {prev}, Curr: {curr}) {qty} m³ @ {rate} KSh/m³".
     - No reading newer than the previous one: line "Water (no new meter reading)", amount 0, flag "No new reading".
     - Nothing to measure from: line "Water (first reading: {value})", amount 0, flag "No previous reading".
     - Current lower than previous: line "Water (Prev: {prev}, Curr: {curr}) reading lower than previous", amount 0, flag "Lower than previous".
  3. **Each recurring charge of the tenancy:** description "{charge name} {Month YYYY}", its amount, in its own category.
- **Balance B/F is not a line.** It is the tenancy's running balance. On a draft it is "provisional" (the tenancy's balance right now) and is fixed at the moment of issue.
- **Due date** of each draft = the company's due day in the billing month (company setting, 1–28, default 6). At issue it is moved later if needed (see "What issuing does").
- **Water on drafts updates itself:** when a meter reading is saved for a unit, the water line on that unit's draft invoice is recalculated automatically — unless a person has edited that line by hand.
- Late penalties are **not** added by the run (see "Late payment penalties" under Invoices).

#### Billing run page — `/billing/{id}`

- **How to get there:** click the "Period" link of a run in the Billing list; or "Billing run" link in an invoice's "Details"; or automatically after generating. Requires `billing.view`.
- **Back link:** "Billing" (to `/billing`).
- **Page title:** "{Month YYYY} billing run" (e.g. "December 2026 billing run").
- **Under the title:** "Generated {date}" and "{n} invoice"/"{n} invoices".
- **Not found:** title "Billing run", alert "Billing run not found."
- **Header actions:**
  - "Refresh" — shown when this is the latest run (by month) and the user has `billing.manage`. It is shown for the latest run whether it is draft or issued.
  - "Issue invoices" — shown when the run's status is draft, it has at least one draft invoice, and the user has `billing.manage`. Disabled when no draft is ticked, or when this run is not the latest run and tenancies are missing from it.
- **Orange alert (only when tenancies are missing from the run):**
  - Title: "1 tenancy is not in this run yet" / "{n} tenancies are not in this run yet".
  - If this is the latest run: "A tenancy was added after this run was generated (a move-in or an import). Refresh the run to add its draft before issuing, so nobody goes unbilled for {Month YYYY}." (plural: "Tenancies were added after this run was generated (a move-in or an import). Refresh the run to add their drafts before issuing, so nobody goes unbilled for {Month YYYY}.") with a button "Refresh run" (needs `billing.manage`).
  - If newer runs exist: "Newer runs exist, so this run can't be refreshed. Refresh the latest run, then this run can be issued." with a link "Go to the latest run".
- **Four summary cards:**
  - "Status" — badge "Draft" or "Issued"; hint "Generated {date}".
  - "Invoices" — count (void excluded); hint "{n} draft" while the run is draft, otherwise "Void invoices excluded".
  - "New charges" — total; hint "Excludes balances brought forward".
  - "Flagged" — number of invoices with at least one flag; hint "Invoices with a line to check" or "Nothing to check".
- **Card "By property":** table columns "#", "Property", "Invoices", "Charges" (all rows shown, no paging, no Download; void invoices excluded). Empty: "No invoices in this run" / "No active tenancy needed billing for this month."
- **Card "Invoices"** (shown when the run has invoices). While the run is draft the card description reads "Open an invoice to check its lines. Draft lines can be added, edited or removed."
  - **Select-all row** (while any draft remains): a tick box (accessible name "Select all draft invoices") and the text "{chosen} of {n} draft(s) selected to issue" plus, when some are unticked, "; {held} will stay a draft" / "; {held} will stay drafts".
  - **One expandable row per invoice**, ordered by property name then unit label. Collapsed row shows: a tick box (drafts only; accessible name "Issue the invoice for {unit}, {tenant}"), the unit label, tenant name, the invoice number (once issued), a status badge when not draft ("Open", "Closed", "Void"), any flag badges ("No new reading", "No previous reading", "Lower than previous"), and the invoice's new charges on the right.
  - All drafts start ticked. Unticking a draft leaves it out of the next issue. Drafts added by a refresh start ticked.
  - **Expanded row:** the invoice-lines table (see "Invoice lines" below; editable only when the run is draft, the invoice is draft, and the user has `invoices.edit`), a link "Open invoice" (to `/invoices/{id}`), and a summary: "Balance B/F" (or "Balance B/F (provisional)" for a draft), "New charges", "Total".

#### Refresh a run

- **Buttons:** "Refresh" (header) or "Refresh run" (in the orange alert). Requires `billing.manage`. Only the latest run (highest month) can be refreshed.
- **Confirmation:** title "Refresh the draft invoices in this run?", body "Nothing is saved until you confirm.", buttons "Refresh" / "Cancel".
- **What it does:** adds a draft invoice for every tenancy that now qualifies for the run's month but has no (non-void) invoice for it — e.g. a tenant enrolled or imported after the run was generated, or one whose invoice for the month was voided. It does **not** rebuild or recalculate drafts already in the run. If an already-issued run gains drafts this way, its status goes back to "Draft" until they are issued.
- **Success toast:** "Run refreshed. Tenancies missing an invoice for this month now have drafts." (shown even if nothing needed adding).
- **Refusal:** not the latest run — "Only the most recent billing run can be refreshed."

#### Issue invoices (all or selected)

- **Button:** "Issue invoices". Requires `billing.manage`.
- **Confirmation dialog:**
  - Title: "Issue {n} invoice?" / "Issue {n} invoices?" (n = ticked drafts).
  - Body: "{n} draft invoice(s) totalling {KSh amount} in new charges will be numbered, posted to tenant statements and emailed. Issued invoices can only be voided, not edited."
  - If any ticked invoice has a flag (bold): "{n} invoice still has flags to check." / "{n} invoices still have flags to check."
  - If some drafts are unticked: "{n} unticked invoice stays a draft in this run, to issue later." / "{n} unticked invoices stay drafts in this run, to issue later."
  - Always (dimmed): "Drafts for tenancies that have ended since the run was generated are voided instead."
  - Buttons: "Issue {n} invoice(s)" / "Cancel".
- **Success toast:**
  - All drafts issued: "Invoices issued. Tenants with an email address have been sent theirs."
  - Only some issued and drafts remain: "{n} invoice(s) issued. {m} draft(s) left in this run to issue later."
- **What issuing does to each ticked draft** (`backend/app/billing/service.py::issue_invoice`, `runs.py::issue_run`):
  1. The invoice gets the next invoice number (see "Invoice numbers").
  2. "Balance B/F" is fixed as the tenancy's balance just before this invoice is posted.
  3. "Billed on" is set to today. For a monthly invoice the due date becomes the later of (a) the company's due day in the billing month and (b) 7 days after the issue date — so an invoice is never due sooner than 7 days after it is issued.
  4. Each line is posted as a charge on the tenant's statement, described "{invoice number}: {line description}".
  5. The invoice's status becomes "Open". Any earlier "Open" invoice of the same tenancy becomes "Closed" (its paid figure is frozen at that moment).
  6. If the tenant has an email address, an email is queued: subject "Invoice {number} issued", saying "{company} has issued invoice {number} for {Month YYYY}.", "Amount due: KSh {balance due} (due {dd Mon YYYY}).", and a link to the tenant portal invoices page. Tenants without an email get nothing. The email is plain text; the PDF is not attached.
  - A ticked draft whose tenancy is no longer active is **voided** instead (reason recorded: "tenancy ended"); it gets no number and nothing is posted.
- **Run status after issuing:** if every draft was issued (none left unticked) the run becomes "Issued" with today's date in the "Issued" column. If some were left unticked the run stays "Draft" until none is left.
- **Refusals:**
  - Tenancies are missing from the run — "Some tenancies were added after this run was generated and have no invoice in it yet. Refresh the run, check the new drafts, then issue." (For a run that is not the latest, the button is simply disabled; the latest run must be refreshed first.)
  - Run already issued — "This billing run has already been issued."
  - A ticked invoice stopped being a draft of this run meanwhile — "One of the selected invoices is no longer a draft in this run. Refresh the page and try again."
  - Nothing selected — "Select at least one invoice to issue." (the button is disabled in that case).

#### Billing run statuses

| Badge | Meaning (from code) |
|---|---|
| "Draft" | The run still has draft invoices to issue (newly generated, partly issued, or an issued run that gained drafts from a refresh). Nothing in a draft invoice has been numbered, posted or emailed. |
| "Issued" | Every draft in the run has been issued (or voided because its tenancy ended). |

### Invoices

#### Invoices list — `/invoices`

- **How to get there:** left nav "Invoices". Requires `billing.view`.
- **Page title:** "Invoices". No subtitle, no tabs, no header buttons (invoices are not created from this page).
- **Search and filters (above the table):**
  - Search box, placeholder "Invoice no., tenant, account or unit" (it also matches the property name). Matches part of the text, any case.
  - Status select, placeholder "Any status"; options "Draft", "Open", "Closed", "Void"; clearable.
  - Month picker, placeholder "Any month" (shown "MMM YYYY"); clearable. Filters on the invoice's period.
  - Property select, placeholder "All properties"; searchable; clearable (lists non-archived properties).
- **Table columns (in order):** "#", "Invoice", "Tenant", "Account", "Unit", "Period", "Status", "Total" (hidden on phones), "Balance due".
  - "Invoice" = the invoice number, or the word "Draft" for a draft; it is a link to `/invoices/{id}`.
  - "Unit" = "{unit label} · {property name}".
  - "Period" = "{Month YYYY}"; for non-monthly invoices followed by " · Move-in" or " · Final".
  - "Total" = balance B/F plus new charges. "Balance due" = total minus payments; shows "—" for a void invoice. Credits print as "{amount} CR".
  - Ordered newest period first.
  - Table features: 10 per page with pager; "Download" (CSV / Excel / PDF).
- **Empty states:** no invoices at all — "No invoices yet" / "Move-in invoices appear when you enrol a tenant; monthly invoices when you issue a billing run." With a search/filter and no result — "No invoices match" / "Try a different search, or clear a filter."
- **Load failure:** "Could not load invoices."

#### Invoice page — `/invoices/{id}`

- **How to get there:** the "Invoice" link in the Invoices list; "Open invoice" in a billing run; invoice links in the Payments list. Requires `billing.view`.
- **Back link:** "Invoices".
- **Page title:** "Invoice {number}" (e.g. "Invoice INV1042KE"), or "Draft invoice" for a draft.
- **Under the title:** tenant name; "{unit label}, {property name}"; "Account {account number}"; "{Month YYYY}".
- **Not found:** title "Invoice", alert "Invoice not found."
- **Header actions:**
  - "View PDF" — always. Opens the PDF preview window titled "Invoice {number}" (or "Invoice draft").
  - "Receipt" — only when the invoice is "Open" or "Closed", something has been paid against it, and its balance due is zero or less. Opens the PDF preview titled "Receipt for {number}".
  - "Void" — only when status is "Open" and the user has `invoices.void`.
  - "Record payment" — only when status is "Open", balance due is above zero, and the user has `payments.record`. Opens the "Record payment" dialog with the tenant fixed ("{tenant name} · {account number}") and the amount pre-filled with the balance due (see Payments).
- **Four summary cards:**
  - "Balance B/F" — hint "The balance before this invoice". For a draft the label is "Balance B/F (provisional)" and the hint "The current balance; fixed when the invoice is issued".
  - "Total" — hint "B/F plus {amount} new charges".
  - "Paid" — hint "No payments yet" / "{n} payment against this invoice" / "{n} payments against this invoice" (counts matched payments only).
  - "Balance due" — hint "Due {date}"; for a void invoice the value is "—" and the hint "Void: nothing is owed on it".
- **Void notice (void invoices only):** alert titled "This invoice is void": "{reason} Its charges were reversed on the tenant's statement." (or "No reason recorded." in place of the reason).
- **Card "Lines":** description "New charges {amount}", plus for a draft ". This is a draft: lines can still be changed." Contains the invoice-lines table (below).
- **Card "Details"** (label: value): "Status", "Kind" ("Move-in" / "Monthly" / "Final"), "Period", "Billed on", "Due on", "Issued", "Tenant" (link to the tenant's page), and — when the invoice came from a run — "Billing run" (link "{Month YYYY} run").
- **Card "Payments":** table columns "#", "Date", "Reference", "Method", "Status", "Amount" (10 per page; "Download" available). Method shows "M-Pesa" / "Bank" / "Cash" / "Other"; status "Matched" or "Reversed". Empty: "No payments yet" / "Payments matched to this invoice appear here."

#### Invoice lines (on the invoice page and inside a billing run)

- **Table columns:** "#", "Line", "Category", "Qty" (hidden on phones), "Rate" (hidden on phones), "Amount". All lines are shown (no paging, no Download). Flag badges ("No new reading", "No previous reading", "Lower than previous") appear beside the category.
- **No lines:** "No lines on this invoice."
- **Editing is possible only on a draft invoice and only with `invoices.edit`.** Then each line has two icon buttons (pencil = "Edit {description}", bin = "Remove {description}") and there is a button "Add line" under the table.
- **Categories:** "Rent", "Water", "Power", "Internet", "Service charge", "Garbage", "Deposit", "Damages", "Other".

**"Add line" / "Edit line" dialog**

- Dialog title "Add line" or "Edit line".
- Fields:
  - "Category" — select with the nine categories above; default "Other". Cannot be changed when editing an existing line.
  - "Description" — required.
  - "Quantity" — optional number.
  - "Rate" — optional, in KSh.
  - "Amount" — in KSh. Help text: "Leave blank to use quantity × rate. Other and damages lines may be negative (a credit)." When left blank with a quantity and rate entered, the help text becomes "Blank: quantity × rate = {amount}".
- Buttons: "Cancel"; "Add line" (adding) or "Save line" (editing).
- Confirmation: title "Save this invoice line?", buttons "Save line" / "Cancel".
- Success toast: "Line added" / "Line updated".
- Validation messages:
  - "Describe the line, e.g. "Rent December 2026""
  - "Enter a quantity like 12 or 12.5"
  - "Enter a rate like 180"
  - "Enter an amount like 2000 or -500"
  - "Enter an amount, or both a quantity and a rate"
  - "{Category} cannot be negative. Use an "Other" line for a credit." (only "Other" and "Damages" lines may be negative)
  - "The amount cannot be zero" (a "Water" line may be zero; no other line may)
- Number format accepted: digits with optional thousands commas and up to 2 decimals (up to 10 digits before the decimal point).
- Editing a line clears its flags and marks it as hand-edited: a hand-edited water line is no longer recalculated when new meter readings are saved. Lines added by hand are also never recalculated.

**Remove a line**

- Confirmation: title "Remove this line?", body "{description} ({amount}) is removed from the draft invoice.", buttons "Remove line" (red) / "Cancel".
- Success toast: "Line removed".

**Refusal for any line change on a non-draft invoice:** "Only draft invoices can be changed."

#### Void an invoice

- **Button:** "Void" on the invoice page — only for an "Open" invoice, with `invoices.void`.
- **Dialog title:** "Void invoice {number}".
- **Text:** "Reverses its {amount} of charges on the tenant's statement and re-opens the invoice it closed. The number stays used. An invoice with payments against it cannot be voided."
- **Extra orange warning on a final invoice:** "This is the final invoice. Move-out charges, the final water bill and the deposit applied on it are reversed and cannot be billed again."
- **Field:** "Reason" — required; placeholder "Billed the wrong unit". Validation: "Say why the invoice is being voided".
- **Buttons:** "Cancel", "Void invoice" (red).
- **Confirmation:** title "Void invoice {number}?", body "Nothing is saved until you confirm.", buttons "Void invoice" (red) / "Cancel".
- **Success toast:** "Invoice {number} voided".
- **What voiding does:** posts a reversing entry for each line on the tenant's statement (described "Void {number}: {line description}", dated today); sets status "Void" and stores the reason; the invoice that this one had closed becomes "Open" again; an unwaived late payment penalty charged for this invoice is waived automatically (reason "Invoice voided"). The invoice number is not reused.
- **Refusals:**
  - Not open (draft, closed or already void) — "Only an open invoice can be voided." A "Closed" invoice therefore cannot be voided while a newer invoice exists (void the newer one first, which re-opens it).
  - Has a matched payment against it — "This invoice has payments against it and cannot be voided." (Reverse the payment first.)
  - The same tenancy has a draft invoice — "This tenancy has a draft invoice. Issue or remove it before voiding."
  - The invoice carries an unwaived late payment penalty and the user is not a company admin — "Only an admin can void an invoice that has a late payment penalty."
- **Drafts cannot be voided or deleted by a user from these pages.** A draft is voided only automatically, at issue time, when its tenancy has ended.

#### Invoice statuses

| Badge | Meaning (from code) |
|---|---|
| "Draft" | Created but not issued: no number, nothing posted to the tenant's statement, not emailed. Lines can be changed. Balance B/F is provisional. |
| "Open" | Issued and the tenancy's current invoice. New payments are linked to it. Can be voided (if no payments). A tenancy has at most one open invoice: issuing a new one closes the previous one. |
| "Closed" | Issued, then replaced by a newer invoice of the same tenancy. It does **not** mean paid: any unpaid amount is carried into the newer invoice's "Balance B/F". Its "Paid" figure is frozen as at the moment it was closed. |
| "Void" | Cancelled (shown struck through). Its charges were reversed; nothing is owed on it; "Balance due" shows "—". |

Invoice kinds: "Move-in" (created when a tenant is enrolled), "Monthly" (created by a billing run), "Final" (created at move-out).

#### Invoice numbers

- Assigned only when an invoice is issued; drafts have none (shown as "Draft").
- Format is a company setting containing `{n}` for the running number. Default format "INV{n}KE", starting at 1001 — so "INV1001KE", "INV1002KE", …
- Numbers are per company and are never reused, including for void invoices.

#### Invoice PDF ("View PDF")

- A4 document headed "INVOICE", "No. {number}" (or "No. DRAFT"), with a status pill (OPEN / CLOSED / VOID / DRAFT), company logo (or name block), company name, email, phone, P.O. box and address.
- Panel "BILLED TO": tenant name, "Apartment: {property} - {unit}", "Email: …", "Contact: …".
- Panel "INVOICE DETAILS": "Invoice No", "Account No", "Month Billed", "Due Date", "Status".
- "CHARGES" table ("Description", "Amount (KSh)"): first row "Balance B/F" (or "Balance B/F (provisional)"), then rows that are always printed even at 0.00 — "Rent", "Water", "Power", "Internet", "Service Charge", "Deposit", "Damages" — replaced by the invoice's own line descriptions where it has such lines; garbage and other lines print only when present.
- Panel "PAYMENT DETAILS": "MPesa: PayBill No: {paybill}" (if the company has one), "A/C. No: {account number}", and "Buy Electricity Token via M-Pesa PayBill: {number}" (if set).
- Totals: "Total Amount:", "Amount Paid:", "Balance Due:".
- A barcode of the invoice number (issued invoices only), footer "Thank you for your prompt payment!" and "Printed: {date, time}".
- Download file name: "{invoice number}.pdf" (or "draft-{id}.pdf").

#### Receipt PDF ("Receipt")

- Available only for a fully paid invoice: status "Open" or "Closed", paid amount above zero, balance due zero or less. Otherwise the server answers "A receipt is available once the invoice is paid in full." (the button is hidden in that case).
- Receipt number: "RCT-{invoice number}" (e.g. "RCT-INV1042KE"). One receipt per invoice, not per payment.
- Headed "RECEIPT", "No. RCT-{number}", pill "PAID". Panel "RECEIVED FROM" (tenant, apartment, email, contact). Panel "RECEIPT DETAILS": "Receipt No", "For Invoice", "Account No", "Month Billed", "Paid In Full On" (date of the latest matched payment).
- "PAYMENTS RECEIVED" table: "Date", "Method", "Reference", "Amount (KSh)" — matched payments only.
- Panel "PAYMENT FOR": "Invoice {number}, {Month YYYY}", "{property} - {unit}", "A/C. No: {account}".
- Totals: "Invoice Total:", "Amount Received:", then "Balance Due:" or, when overpaid, "Credit Carried Forward:".
- Footer "Received with thanks."
- Download file name: "RCT-{invoice number}.pdf".
- The receipt PDF is not emailed. What tenants are emailed when a payment is recorded is a plain-text "Payment received" message (see Payments).

#### Late payment penalties (rules; `backend/app/billing/penalties.py`, `jobs/late_penalties.py`, `company/router.py`)

- **Off unless the company sets a penalty rate** (company setting; a percentage above 0 and up to 50). Grace days are a company setting from 0 to 15, default 3.
- **Applied automatically by a background job**, not by a person and not by the billing run.
- **Which invoices:** "Monthly" invoices only, issued ("Open" or "Closed"), whose due date has passed by more than the grace days, whose due date is on or after the day the company switched penalties on, and not more than 90 days ago. Not charged if the tenancy already has a final invoice, or if the tenancy ended on or before the due date.
- **How much:** rate % of the **rent still unpaid at the end of the due day**, rounded to cents. Older arrears are treated as paid first and, within the month, rent before other charges: unpaid rent = the smaller of (the invoice's rent) and (the tenancy balance at the due day minus the invoice's non-rent charges), never below zero. Nothing is charged when that is zero.
- **How often:** once per invoice. It is not repeated or compounded for the same invoice.
- **Grace days only delay the charge;** the deadline stays the due day. Payments dated on or before the due day count even if they are recorded during the grace days. A payment that is later reversed does not count as paid on time.
- **How it appears:** a charge on the tenant's statement dated the day after the due date, described "Late payment penalty — {invoice number} ({rate}% of KES {unpaid rent})". It is **not** a line on the invoice; it raises the tenancy balance and so appears in the next invoice's "Balance B/F".
- **Waiving** needs permission `penalties.waive` and is done from the tenant's page (outside this slice). Voiding the invoice waives its penalty automatically, but only a company admin may void an invoice that has an unwaived penalty.

### Payments

#### Payments page — `/payments`

- **How to get there:** left nav "Payments". Requires `payments.view`. The dashboard's "Record payment" button opens this page with the "Record payment" dialog already open; dashboard suspense links open the "Suspense" tab.
- **Page title:** "Payments". No subtitle.
- **Header actions (both need `payments.record`):** "Upload statement", "Record payment".
- **Tabs:** "All payments" and "Suspense" (the Suspense tab shows the number waiting in brackets, e.g. "Suspense (3)").

**Tab "All payments"**

- Search box, placeholder "Reference, payer, tenant, account or unit" (matches the reference, payer name, payer phone, the account the payer typed, tenant name, account number and unit label; part of the text, any case).
- Status select, placeholder "Any status"; options "Matched", "Unmatched", "Reversed"; clearable.
- **Table columns (in order):** "#", "Reference", "Paid", "Tenant", "Account", "Unit", "Invoice" (hidden on phones), "Method" (hidden on phones), "Status", "Amount", and an unlabelled actions column.
  - "Reference" = the payment reference, or the method name when there is none.
  - "Paid" = payment date.
  - "Tenant" = link to the tenant's page; for a payment not yet assigned it shows the payer's name instead.
  - "Account" = the tenant's account number; for an unassigned payment "Typed {what the payer typed}".
  - "Invoice" = link showing the invoice number the payment was linked to, or "—".
  - "Method" = "{method} · {source}". Methods: "M-Pesa", "Bank", "Cash", "Other". Sources: "Entered" (recorded by hand), "Statement" (from an uploaded statement), "M-Pesa API" (arrived automatically from Safaricom), "Import" (data import).
  - "Status" = "Matched", "Unmatched" or "Reversed"; a reversed payment shows its reason underneath.
  - Actions: "Reverse" — only on "Matched" payments, only with `payments.reverse`.
  - Unmatched rows are tinted orange. Ordered newest payment first.
  - Table features: 10 per page with pager; "Download" (CSV / Excel / PDF).
- **Empty states:** "No payments yet" / "Record a payment by hand, or upload an M-Pesa statement to import a month of payments at once."; with search/filter — "No payments match" / "Try a different search, or clear the status filter."
- **Load failure:** "Could not load payments."

**Tab "Suspense"**

- Lists every payment with status "Unmatched".
- Search box, placeholder "Reference, payer, tenant, account or unit".
- **Table columns (in order):** "#", "Reference", "Paid", "Payer", "Phone", "Account typed", "Amount", and an unlabelled actions column.
  - "Account typed" = what the payer entered as the account. Underneath, when the system has a likely owner, an amber chip: "Suggested: {account number} · {tenant name} ({reason})".
  - Actions: "Assign" — needs `payments.record`.
  - Table features: 10 per page with pager; "Download" (CSV / Excel / PDF).
- **Empty states:** "Suspense is clear" / "Statement payments whose account number matched no tenant wait here until you assign them."; with a search — "No suspense payments match" / "Try a different search."
- **Load failure:** "Could not load suspense payments."

#### "Record payment" dialog

- **Opened from:** "Record payment" on the Payments page (tenant chosen in the dialog); "Record payment" on an invoice page (tenant fixed, amount pre-filled with the balance due); the tenant page (outside this slice; tenant fixed, amount pre-filled with the balance when the tenant owes something). Requires `payments.record`.
- **Dialog title:** "Record payment".
- **Fields:**
  - "Tenant" — required. A search box with placeholder "Search name, account no. or unit". Before 2 characters are typed it says "Type at least 2 letters of a name, account no. or unit"; then "Searching…" or "No tenant matches". Each result shows the tenant's name (with an "Ended" badge if the tenancy has ended) and "{account number} · {unit}, {property}". Tenants with ended tenancies can be chosen. Up to 30 results are listed. When opened from an invoice or tenant page this field is read-only and shows "{tenant name} · {account number}".
  - "Amount" — required, in KSh.
  - "Date paid" — required; default today; future dates cannot be picked.
  - "Method" — one of "M-Pesa", "Bank", "Cash", "Other"; default "M-Pesa".
  - "Reference" — required only when the method is M-Pesa. Help text for M-Pesa: "The M-Pesa receipt number, e.g. SLK4H7XQ2P"; for other methods: "Cheque, slip or receipt number, if any".
- **Note in the dialog:** "The payment is matched to the tenant's open invoice and posted to their statement. Tenants with an email get a receipt."
- **Buttons:** "Cancel", "Record payment".
- **Confirmation:** title "Record this payment?", body "Nothing is saved until you confirm.", buttons "Record payment" / "Cancel".
- **Success toast:** "{KSh amount} recorded for {tenant name}".
- **Validation messages:** "Pick the tenant who paid"; "Enter an amount greater than zero"; "Enter the payment date"; "The payment date cannot be in the future"; "Enter the M-Pesa receipt number".
- **Refusals from the server (shown under the matching field):** under "Reference" — "A payment with this reference has already been recorded."; under "Date paid" — "The payment date cannot be in the future."; under "Amount" — "Amount must not be zero."
- **Duplicate rule:** a reference can be used only once in the company, whatever the method or source and ignoring upper/lower case — including references of reversed payments and of payments waiting in suspense. Payments without a reference are not checked against each other.

#### What recording a payment does (allocation rules; `service.py::record_payment`, `_post_payment`)

- The payment is posted to the tenant's statement as a credit dated on the payment date (Nairobi date), described "Payment {reference}" (or "Payment").
- It is linked to the tenancy's **current "Open" invoice** (a tenancy has at most one). If the tenancy has no open invoice the payment is still recorded against the tenancy, with no invoice shown.
- **There is no splitting of a payment across invoices and no oldest-first allocation between invoices.** The model is a running balance: each new invoice starts with "Balance B/F" (everything still owed, or a credit) and the newest issued invoice is the one payments attach to. The whole payment amount counts as "Paid" on that one invoice.
- **Overpayment:** nothing is refused. The tenancy balance goes negative, shown as "{amount} CR"; the invoice's "Balance due" shows as a credit, and the credit is carried into the next invoice's "Balance B/F". On a receipt it prints as "Credit Carried Forward:".
- **Part payment:** allowed; the invoice stays "Open" with the remaining "Balance due". (Status does not change to anything like "paid": an invoice stays "Open" until a newer invoice closes it.)
- **Email:** if the tenant has an email address, a plain-text email is queued — subject "Payment received: KSh {amount}", saying "{company} has received your payment of KSh {amount} (ref {reference}) on {dd Mon YYYY HH:MM}." followed by "Your balance is now KSh {balance}." or "Your account is fully paid." or "Your account is fully paid (credit KSh {amount})." and a link to the tenant portal. No PDF is attached.
- Payments are never deleted; there is no delete or edit of a recorded payment. A wrong payment is reversed and re-entered.

#### "Reverse payment" dialog

- **Opened by:** "Reverse" on a "Matched" row in "All payments". Requires `payments.reverse`.
- **Dialog title:** "Reverse payment".
- **Text:** "Adds {amount} back to {tenant name}'s balance for {reference}. The payment stays on record as reversed; this cannot be undone." ("for {reference}" appears only when the payment has a reference.)
- **Field:** "Reason" — required; placeholder "Cheque bounced". Validation: "Say why the payment is being reversed".
- **Buttons:** "Cancel", "Reverse payment" (red).
- **Confirmation:** title "Reverse this payment?", body "Nothing is saved until you confirm.", buttons "Reverse payment" (red) / "Cancel".
- **Success toast:** "{KSh amount} reversed".
- **What it does:** the payment's status becomes "Reversed" and the reason is shown under the status. The amount is added back to the tenant's statement as an entry dated today, described "Reversal of payment {reference}: {reason}". The payment stays linked to its invoice. An "Open" invoice's "Paid" drops (only matched payments count). A "Closed" invoice's figures do not change; the added-back amount reaches the tenant through the tenancy balance and the next invoice's "Balance B/F".
- **Refusals:** "This payment has already been reversed."; "This payment was changed by someone else. Refresh and try again."
- No email is sent to the tenant for a reversal.
- A reversed payment's reference stays "used": recording a new payment with the same reference is refused as a duplicate.
- The screen offers "Reverse" only for matched payments; a suspense (unmatched) payment has no reverse button.

#### "Upload M-Pesa statement" dialog

- **Opened by:** "Upload statement". Requires `payments.record`.
- **Dialog title:** "Upload M-Pesa statement".
- **Text:** "Download the PayBill statement from M-Pesa as CSV or Excel. You will see every row matched to a tenant before anything is imported."
- **Field:** "Statement file" — required; placeholder "Choose a .csv or .xlsx file"; help text "Up to 5 MB"; clearable.
- **Buttons:** "Cancel", "Preview".
- **Validation:** "Choose the statement file".
- **On success:** no toast; the dialog closes and the statement check page opens (`/payments/statements/{id}`). Nothing has been imported yet.
- **Limits and refusals (shown under the file field):**
  - Larger than 5 MB, or more than 20,000 rows — "The file is too large. The limit is 5 MB."
  - Not a readable CSV or .xlsx — "Upload the statement as a CSV or Excel (.xlsx) file." (Old-format .xls is not accepted. For an Excel workbook only the first sheet is read.)
  - No header row found — "No "Receipt No." header row was found in the file."
  - Required columns missing — "The statement needs the Receipt No., Completion Time and Paid In columns."
- **What the file must look like** (`backend/app/payments/statements.py`): this is specifically the Safaricom M-Pesa PayBill statement layout. There is no separate bank-statement format; any file must have these columns.
  - The header row is the first row containing a cell that starts with "Receipt No". Rows above it (the statement's title block) are ignored.
  - Columns recognised (capitalisation, extra spaces and a trailing full stop are ignored): "Receipt No.", "Completion Time", "Details", "Transaction Status", "Paid In", the account column ("A/C No.", "Account No" or "Account Number"), and "Other Party Info".
  - Required: "Receipt No.", "Completion Time", "Paid In". Without an account column every row will be unmatched.
  - Only money received is read: rows are kept only if "Transaction Status" is "Completed" (when that column exists) and "Paid In" is above zero. Withdrawals, charges and failed transactions are skipped silently and are not counted.
  - "Other Party Info" like "254722000111 - JOHN DOE" is split into payer phone and payer name.
  - "Completion Time" is read as Nairobi time; common formats are accepted (e.g. "2026-11-30 10:00:00", "30-11-2026 10:00:00", "30/11/2026 10:00", "30/11/2026 10:00:00 AM", date only).

#### Statement check page — `/payments/statements/{id}`

- **How to get there:** automatically after "Preview". Requires `payments.record`. (The Payments page has no list of past statement uploads; the page is reached only right after uploading, or by its address.)
- **Back link:** "Payments".
- **Page title:** "Check statement" before importing; "Statement imported" afterwards.
- **Under the title:** the file name; "Uploaded {date}"; after importing also "Imported {date}".
- **Not found:** title "Statement import", alert "Statement import not found."
- **Header action:** "Import payments" — shown only before importing; disabled when there is nothing importable.
- **Four summary cards:**
  - "Matched" — hint "Account number found: posted to the tenant".
  - "Unmatched" — hint "No tenant with that account: goes to Suspense".
  - "Duplicates" — hint "Receipt already recorded: skipped".
  - "Invalid" — hint "Missing or unreadable fields: skipped".
- **Notices:**
  - Before importing, nothing importable: "Nothing to import: every row is a duplicate or invalid."
  - After importing: green alert titled "Import complete": "{n} payment(s) posted to tenant statements and {m} payment(s) sent to Suspense." followed, when any went to suspense, by the link "Assign suspense payments" (opens the Suspense tab).
- **Card "Rows":** description "{n} payment row(s) read from the file, in file order."
  - **Table columns (in order):** "#", "Receipt", "Status", "Paid", "Account", "Tenant", "Unit", "Payer" (hidden on phones), "Row" (hidden on phones), "Amount".
  - "Receipt" = the receipt number, or "Row {n}" when the row has none. "Row" = the row number in the file. "Account" = what the payer typed. "Payer" = payer name, else phone.
  - "Status" badge: "Matched", "Unmatched", "Duplicate" or "Invalid", with a reason underneath where relevant: "Reference already recorded", "Repeated in this file", "No receipt number", "Date not recognised", "Amount not valid".
  - Table features: 10 per page with pager; "Download" (CSV / Excel / PDF).
  - Empty: "No payment rows" / "The file has no completed payments received. Check it is the PayBill statement, not a withdrawal report."
- **Import confirmation:** title "Import {n} payment(s)?"; body "{matched} payment(s) will be posted to tenant statements (tenants with an email address are receipted by email); {unmatched} payment(s) will go to Suspense for you to assign." plus, when rows will be skipped, "{k} row(s) (duplicate or invalid) will be skipped."; buttons "Import {n} payment(s)" / "Cancel".
- **Success toast:** "Imported {n} payment(s)" (matched + unmatched).
- **Refusal:** already imported (e.g. by a colleague) — "This statement has already been imported." and the page reloads to show the imported result.

#### How statement rows are matched (rules)

- **Only by account number.** A row is "Matched" when the account the payer typed equals a tenancy's account number, ignoring upper/lower case and ignoring all spaces (" a 1001 " matches "A1001"). Hyphens and other characters are not ignored ("A-1001" matches only an account written with the hyphen).
- **Phone number, payer name and amount are not used for matching.**
- If both an active and an ended tenancy share an account number, the active one wins. A payment can match an ended tenancy.
- "Duplicate": the receipt number (ignoring case) is already a payment in the company ("Reference already recorded"), or appeared earlier in the same file ("Repeated in this file"). Duplicates are skipped, so uploading the same or overlapping statements twice does not double-post.
- "Invalid": no receipt number, unreadable date, or unreadable amount. Skipped.
- "Unmatched": a valid, non-duplicate row whose account matched no tenancy (or that has no account). It is imported into Suspense.
- At the moment of import every row is checked again, so payments recorded and tenants enrolled since the preview are taken into account (counts can change from the preview).
- Imported payments are recorded with method "M-Pesa" and source "Statement". Matched ones behave exactly like a hand-recorded payment (linked to the tenant's open invoice, posted to the statement, tenant emailed if they have an email address). Unmatched ones post nothing to any tenant until assigned.

#### Suspense: what lands there and how it is cleared

- **Lands in Suspense (status "Unmatched"):**
  - statement rows whose account number matched no tenancy;
  - payments arriving automatically from M-Pesa whose account matched no tenancy, or whose transaction time could not be read (or was more than a day in the future).
- A suspense payment belongs to no tenant and is on nobody's statement.
- **Suggested match (chip in the "Account typed" column):** shown when the typed account, after ignoring spaces, hyphens and dots and treating look-alike characters as the same (O/0, I and L/1, S/5, B/8, Z/2), equals the account number of exactly one **active** tenancy (and is not already an exact match). Reason text is "Typed {x} for {y}" (e.g. "Typed O for 0, I for 1") or "Similar account number". It is a hint only: nothing is assigned automatically and the Assign dialog does not pre-fill the suggested tenant.
- **Cleared by "Assign".** There is no other action on a suspense payment in the screen (no delete, no reverse button).

**"Assign payment" dialog**

- Opened by "Assign" on a Suspense row. Requires `payments.record`.
- Dialog title: "Assign payment".
- Text: "{amount} paid {date} · {reference} · {payer name} · {payer phone}" (parts that are missing are left out) and, when the payer typed an account, ". The payer typed account **{account typed}**."
- Field: "Tenant" — required; the same tenant search as in "Record payment". Validation: "Pick the tenant this payment belongs to".
- Buttons: "Cancel", "Assign".
- Confirmation: title "Assign this payment to the tenant?", body "Nothing is saved until you confirm.", buttons "Assign payment" / "Cancel".
- Success toast: "{KSh amount} assigned to {tenant name}".
- What it does: the payment becomes "Matched", is linked to that tenancy's open invoice (as at the time of assigning), and is posted to the tenant's statement dated on the original payment date. The tenant is emailed "Payment received" if they have an email address.
- Refusal: "This payment has already been assigned or reversed."

#### Payment statuses

| Badge | Meaning (from code) |
|---|---|
| "Matched" | Belongs to a tenant, is on their statement, and counts as paid. |
| "Unmatched" | In Suspense: money received that is not yet tied to any tenant; on nobody's statement. |
| "Reversed" | Cancelled with a reason; kept on record; the amount was added back to the tenant's balance. |

Statement-row statuses: "Matched", "Unmatched", "Duplicate", "Invalid" (see above).

#### M-Pesa collected automatically (what back-office users see)

- When the company's M-Pesa PayBill integration is set up (Settings → "M-Pesa"; setup is outside this slice), each PayBill payment Safaricom confirms is recorded by itself, with no action by staff. In the Payments list it shows as "M-Pesa · M-Pesa API", with the M-Pesa receipt number as the reference, the payer's name and phone, and the account they typed.
- Matching is the same rule as statements: the account number the payer typed (case and spaces ignored) must equal a tenancy's account number; an active tenancy wins over an ended one. Matched → posted to the tenant and linked to their open invoice, and the tenant is emailed if they have an email address. Not matched → Suspense.
- TenMS accepts every payment at Safaricom's validation step (it never rejects a payer for a wrong account number); wrong accounts simply land in Suspense.
- A receipt number already recorded is not recorded twice. This also means a payment that arrived automatically will show as "Duplicate" / "Reference already recorded" if the same statement is uploaded later, and typing the same M-Pesa receipt by hand is refused.
- The amount must be above zero; a transaction time that cannot be read sends the payment to Suspense dated at the time it was received.
- The invoice PDF tells tenants how to pay: "MPesa: PayBill No: {paybill}" and "A/C. No: {account number}".
- No STK push ("prompt the tenant's phone to pay") exists in the code: no screen, button or endpoint for it was found in the back office.

#### Error messages seen in this slice

Code → text shown to the user (`frontend/src/pages/auth/errors.ts`). Any code not listed there shows "Something went wrong. Please try again."

| Code | User-facing text | Where it arises |
|---|---|---|
| `run_exists` | "A billing run for that month already exists." | Generate run |
| `period_not_after_last_run` | "The billing period must be after the latest billing run." | Generate run |
| `invalid_period` | "The billing period must be the first day of a month." | Generate run |
| `run_not_latest` | "Only the most recent billing run can be refreshed." | Refresh run |
| `run_issued` | "This billing run has already been issued." | Issue invoices |
| `run_needs_refresh` | "Some tenancies were added after this run was generated and have no invoice in it yet. Refresh the run, check the new drafts, then issue." | Issue invoices |
| `nothing_selected` | "Select at least one invoice to issue." | Issue invoices |
| `invoice_not_in_run` | "One of the selected invoices is no longer a draft in this run. Refresh the page and try again." | Issue invoices |
| `invoice_not_draft` | "Only draft invoices can be changed." | Add/edit/remove a line |
| `amount_required` | "Enter an amount, or both a quantity and a rate." | Add a line |
| `invalid_amount` | "Amount must not be zero." | Line amount; payment amount |
| `negative_amount_not_allowed` | "Only "other" and "damages" lines can be negative." | Line amount |
| `invoice_not_open` | "Only an open invoice can be voided." | Void |
| `invoice_has_payments` | "This invoice has payments against it and cannot be voided." | Void |
| `tenancy_has_draft` | "This tenancy has a draft invoice. Issue or remove it before voiding." | Void |
| `penalty_void_admin_only` | "Only an admin can void an invoice that has a late payment penalty." | Void |
| `invoice_not_paid` | "A receipt is available once the invoice is paid in full." | Receipt PDF |
| `duplicate_reference` | "A payment with this reference has already been recorded." | Record payment |
| `paid_at_in_future` | "The payment date cannot be in the future." | Record payment |
| `payment_not_unmatched` | "This payment has already been assigned or reversed." | Assign |
| `payment_already_reversed` | "This payment has already been reversed." | Reverse |
| `payment_changed` | "This payment was changed by someone else. Refresh and try again." | Reverse |
| `file_too_large` | "The file is too large. The limit is 5 MB." | Upload statement (also when over 20,000 rows) |
| `unsupported_file` | "Upload the statement as a CSV or Excel (.xlsx) file." | Upload statement |
| `statement_header_not_found` | "No "Receipt No." header row was found in the file." | Upload statement |
| `statement_columns_missing` | "The statement needs the Receipt No., Completion Time and Paid In columns." | Upload statement |
| `statement_committed` | "This statement has already been imported." | Import payments |
| `not_found` | "That record could not be found." | Any record that no longer exists |
| `forbidden` | "You do not have permission to do that." | Action without the permission |
| `validation_error` | "Please check the details you entered." | Malformed input rejected by the server |

#### Glossary candidates

- **Billing run** — the monthly batch that creates one draft invoice per active tenancy for a chosen month, to be checked and then issued. One per month.
- **Period / Billing month** — the month an invoice or run bills, shown as "MMMM YYYY".
- **Draft** (invoice) — an invoice not yet issued: no number, not on the tenant's statement, not emailed; its lines can still be changed. **Draft** (run) — a run that still has draft invoices to issue.
- **Issue / Issued** — the step that numbers a draft invoice, posts its charges to the tenant's statement, makes it "Open" and emails the tenant. A run is "Issued" when no drafts are left in it.
- **Refresh** (a run) — add drafts for tenancies that joined after the run was generated; only for the latest run.
- **Flag / Flagged** — a marker on a water line for staff to check before issuing: "No new reading", "No previous reading", "Lower than previous".
- **New charges** — the sum of an invoice's own lines, excluding the balance brought forward.
- **Balance B/F** (balance brought forward) — the tenancy's balance just before the invoice was issued: earlier unpaid amounts (or a credit). "(provisional)" on a draft means it is today's balance and will be fixed at issue.
- **Total** — Balance B/F plus new charges.
- **Paid** — matched payments linked to the invoice.
- **Balance due** — Total minus Paid. Negative = credit, shown "CR".
- **CR** — credit: the tenant has paid more than is owed.
- **Open** — the tenancy's current issued invoice; payments attach to it.
- **Closed** — an issued invoice replaced by a newer one; not the same as paid.
- **Void** — a cancelled invoice whose charges were reversed; its number stays used.
- **Kind** — "Move-in", "Monthly" or "Final" invoice.
- **Line** — one charge on an invoice, with a category ("Rent", "Water", "Power", "Internet", "Service charge", "Garbage", "Deposit", "Damages", "Other").
- **Invoice number** — assigned at issue from the company's format, default "INV{n}KE" from 1001.
- **Account / Account number** — the tenancy's account number; what the tenant types as the account when paying by PayBill, and the only thing payments are matched on.
- **Account typed** — what the payer actually entered as the account on an M-Pesa payment.
- **Reference** — a payment's receipt/slip number; for M-Pesa the M-Pesa receipt number. Unique per company.
- **Method** — "M-Pesa", "Bank", "Cash", "Other". **Source** — "Entered", "Statement", "M-Pesa API", "Import".
- **Matched** — a payment tied to a tenant and on their statement.
- **Unmatched / Suspense** — money received that could not be tied to a tenant; waits in the "Suspense" tab until assigned.
- **Assign** — give a suspense payment to a tenant.
- **Suggested** — the system's hint for the likely owner of a suspense payment, based on look-alike account numbers.
- **Reverse / Reversed** — cancel a recorded payment with a reason; it stays on record and the amount is added back to the tenant's balance.
- **Statement** (two meanings in the UI) — (1) the M-Pesa PayBill statement file uploaded on the Payments page; (2) the tenant's statement of account that charges and payments are "posted to".
- **Duplicate** (statement row) — a receipt already recorded, or repeated in the file; skipped. **Invalid** — a row with a missing receipt number or unreadable date/amount; skipped.
- **Receipt** — the "RCT-{invoice number}" PDF for a fully paid invoice. Separately, the "Payment received" email tenants get per payment.
- **Late payment penalty** — an automatic one-off charge of a percentage of the rent still unpaid after the due day (plus grace days), when the company has set a penalty rate.
- **Due day / Due on** — the day of the month invoices fall due (company setting); "Due on" is the invoice's actual due date, never less than 7 days after issue for a monthly invoice.

#### UNSURE items

- UNSURE: how often the late-penalty job really runs in production. The in-process scheduler runs it hourly (`backend/app/jobs/runner.py`), but `vercel.json` schedules `/api/cron/jobs` once a day ("0 3 * * *", time zone not stated in the file) and I did not read the cron endpoint in `backend/app/main.py` or the deployment settings. The manual should say "automatically" rather than give a frequency.
- UNSURE: whether emails (invoice issued, payment received) are actually delivered in a given deployment — the code queues them to an outbox after commit; mail configuration was not examined. The on-screen wording ("Tenants with an email address have been sent theirs.", "Tenants with an email get a receipt.") is quoted as written.
- UNSURE: the dialog note "Tenants with an email get a receipt." — the code sends a plain-text "Payment received" email, not the "RCT-" receipt PDF. The manual should not promise a PDF receipt by email.
- UNSURE: exact value format the "Billing month" picker sends; the "must be the first day of a month" error looks unreachable from the screen but was not exercised.
- Confirmed, not UNSURE: the dashboard button that opens `/payments?record=1` is labelled "Record payment"; one dashboard link to `/payments?tab=suspense` is labelled "Assign now" (`DashboardPage.tsx` lines 322 and 428). UNSURE only: the visible label of the per-row suspense link at line 81 (its accessible name is "Assign {reference}"); the dashboard belongs to another slice.
- UNSURE: where/how the late-penalty waive action looks on screen (`frontend/src/pages/tenants/TenancyRecords.tsx`, another slice), and the user-facing text for `penalty_already_waived` (no entry in errors.ts, so it would show "Something went wrong. Please try again.").
- UNSURE: the labels of the company settings that drive this slice (due day, water rate, invoice number format, late penalty rate and grace days, move-in charge mode, PayBill number) — they live on the Company settings page (another slice). Ranges quoted here (due day 1–28 default 6; penalty rate >0–50%; grace 0–15 default 3; number format default "INV{n}KE" from 1001) are from the backend.
- UNSURE: whether a draft "Move-in" or "Final" invoice is issued automatically at enrolment/move-out or can sit as a draft outside a run (those flows are in the tenants slice). The invoice page has no "Issue" button for a single invoice; the only issue action in this slice is on the billing run.
- UNSURE: the server-side maximum lengths for "Reason" and "Description" text (only "must not be empty" is enforced in the schemas read) and the over-limit message for amounts above 10 digits (would surface as "Please check the details you entered." or a field message).
- UNSURE: "unusual_jump" ("Unusual jump") exists as a badge label but in the code read it is produced only for meter readings, not for invoice lines; it is therefore not listed as a billing-run flag.
- UNSURE: payments with source "Import" — the label exists ("Import") but which import creates them was not traced (import feature is another slice).
- Not UNSURE but worth a manual note: the backend also accepts a `.txt` file with CSV content for statement upload, although the file chooser only offers .csv and .xlsx.
- Not UNSURE but worth a manual note: the Suspense empty-state text mentions only "Statement payments", yet automatic M-Pesa payments with an unknown account also land there.


---

## 2c. Back office: Maintenance, Reports, Inbox, Settings

### Conventions shared by every page in this slice

Source: `frontend/src/ui/DataTable.tsx`, `tableExport.ts`, `confirm.tsx`, `PdfPreviewModal.tsx`, `auth/RequirePerm.tsx`, `auth/permissions.ts`, `lib.ts`.

#### Who can do what (permission model)
- A company admin always holds every permission. Company staff hold the permissions of their staff role. (`usePermissions`: `can(key)` is true for admins, else when the key is in the role.)
- A page wrapped in `RequirePerm` shows, to someone without the permission, a page titled "No access" with a panel: title "Your role does not include this page", description "Ask a company admin to change your role's permissions if you need it."
- Sidebar: the main links are listed first with no group heading; then a group headed "Settings" containing, in order: "Inbox" (company admins only), "Company" (every staff member), "Users" (every staff member), "Roles & permissions" (permission `settings.roles`), "M-Pesa" (permission `settings.mpesa`), "Import" (permission `settings.import`). "Maintenance" (permission `maintenance.view`) and "Reports" (permission `reports.view`) are in the main list.
- Sidebar badges: "Inbox" shows the number of unread invoices; "Maintenance" shows the number of open requests (statuses Open + In progress, company-wide; only loaded for users who hold `dashboard.view`).
- Foot of the sidebar (only for holders of `settings.mpesa`): a status block "M-Pesa Paybill". When set up: "Connected" and "Paybill {shortcode}: payments post automatically" (or "Payments post automatically"). When not set up it is a link to /settings/mpesa reading "Not connected" and "Set up Daraja so payments post automatically".

#### Confirmation before every write (`confirmAction`)
- Almost every Save/Create button first opens a small confirm dialog: the title is the question quoted per action below; the body is the quoted message, or when none is given the default text "Nothing is saved until you confirm."; buttons are the quoted confirm label and "Cancel".
- Success is a teal toast with just the quoted message (no title). Failure is a red toast with the user-facing error text (see "Error messages" at the end); an unknown error reads "Something went wrong. Please try again."

#### Standard table (`DataTable`)
- Every standard table has a leading "#" column numbering rows 1, 2, 3… (continuing across pages).
- 10 rows per page. With more than 10 rows a pager appears underneath with the text "Showing {first}–{last} of {total}".
- Tables with a caption and paging (every `DataTable` in this slice) show, above the table, "{n} record" / "{n} records" on the left and a "Download" button on the right. The Download menu is headed "All {n} record(s)" and offers "CSV", "Excel", "PDF". It exports every row currently passed to the table (i.e. after on-screen search/filters), not just the visible page; action columns are left out. CSV downloads directly, named `{table-title-slug}-{YYYY-MM-DD}.csv`; Excel downloads an .xlsx; PDF opens the PDF preview window (below) titled with the table's caption. Server limits for Excel/PDF: 5,000 rows, 40 columns.
- There is no built-in search box or column sorting in `DataTable`; search boxes and filters, where present, are listed per page below.
- On phones a table becomes a stacked list (first column as the heading, then "label: value" pairs); columns marked "(hidden on phones)" below are left out there.
- Empty cells show a dimmed em dash "—".

#### PDF preview window (`PdfPreviewModal`)
- Opens over the page with the quoted title. Buttons: "Open in new tab", "Download PDF" (just "Download" when the file is an image), and a close button. While loading it shows a placeholder. On failure: an alert titled "Could not load the file" with the error text and a "Try again" button.

#### Status badges used in this slice (`StatusBadge`)
- Maintenance status: `open` "Open", `in_progress` "In progress", `resolved` "Resolved", `closed` "Closed".
- Maintenance priority: `urgent` "Urgent", `high` "High", `normal` "Normal", `low` "Low".
- Tenancy / member: `active` "Active", `ended` "Ended" (the reports override this label to "Moved out"), `inactive` "Inactive", `none` "No tenancy", `vacant` "Vacant".
- TenMS invoices in the Inbox: `sent` "Unpaid", `paid` "Paid".
- Imports: `preview` "Preview", `committed` "Imported", `rolled_back` "Rolled back"; import rows: `ready` "Ready", `invalid` "Invalid".
- M-Pesa callbacks: `recorded` "Recorded", `duplicate` "Duplicate", `failed` "Failed", `pending` "Pending"; plus the payment's own badge: `matched` "Matched", `unmatched` "Unmatched", `reversed` "Reversed".

---

### Maintenance

Source: `frontend/src/pages/maintenance/MaintenancePage.tsx`, `maintenance.ts`; `backend/app/maintenance/*`; `backend/app/portal/router.py` (tenant-reported requests).

#### Maintenance page
- Route: `/maintenance`. Reached from the sidebar link "Maintenance". Requires permission `maintenance.view` ("View maintenance requests"); otherwise the "No access" page.
- Page title: "Maintenance". No subtitle, no tabs.
- Header button: "New request" (only with permission `maintenance.manage`, "Manage maintenance requests").
- One card titled "Requests". Its description, when there are rows: "{n} request(s), newest first." (e.g. "1 request, newest first.", "12 requests, newest first.").
- Filters (three dropdowns, each clearable, applied by the server):
  - Status: placeholder "Any status"; options "Open", "In progress", "Resolved", "Closed".
  - Property: placeholder "All properties"; options are the company's non-archived properties.
  - Kind: placeholder "Any kind"; options "Maintenance", "Complaint".
- There is no text search box on this page.
- Table (caption "Maintenance requests"; standard Download menu available). Columns in order:
  1. "#"
  2. "Request" – the title, underlined; clicking it opens the request window (see "Update a request").
  3. "Location" – "{unit label}, {property name}" or, with no unit, "{property name} (common area)".
  4. "Tenant" – tenant name or "—".
  5. "Kind" – "{Kind} · {Category}", e.g. "Maintenance · Plumbing".
  6. "Priority" – badge.
  7. "Status" – badge.
  8. "Assigned to" – the name, or dimmed "Unassigned" (hidden on phones).
  9. "Reported" – date, format "D MMM YYYY" (hidden on phones).
  10. "Age" – whole days since it was reported: "Today", "1 day", "{n} days". (Age keeps counting from the reported date even after the request is resolved; the report's "Days open" is the figure that stops at resolution.)
  11. Actions (no visible header) – an "Update" button, only with `maintenance.manage`.
- States: loading skeleton; on error an alert "Could not load maintenance requests."; empty with no filter: title "No requests yet", description "Log a repair or complaint, or wait for tenants to report one from their portal."; empty with a filter: title "No requests match", description "Clear a filter to see more."
- Note: the request title is clickable for everyone who can see the page, so a user with only `maintenance.view` can open the request window and read it; saving there is refused by the server ("You do not have permission to do that.").

#### New request (window)
- Opened by "New request". Window title: "New request". Requires `maintenance.manage`.
- Fields:
  - A two-way switch (no visible label; accessible name "Kind"): "Maintenance" (default) / "Complaint".
  - "Property" – required, searchable dropdown of non-archived properties. Error if empty: "Choose a property".
  - "Unit" – optional, searchable, clearable; placeholder "Common area"; disabled until a property is chosen; lists the property's active units as "{unit label}" or "{unit label} · {tenant name}" when occupied. Changing the property clears the unit. Leaving it blank logs the request against the property's common area.
  - "Category" – required; options "Plumbing" (default), "Electrical", "Water", "Internet", "Security", "Cleaning", "Structural", "Noise", "Other".
  - "Priority" – required; options "Low", "Normal" (default), "High", "Urgent".
  - "Title" – required, max 120 characters, placeholder "Kitchen sink leaking". Errors: "Give the request a short title", "Keep the title to 120 characters".
  - "Description" – required, max 4000 characters. Errors: "Describe the problem", "Keep the description to 4000 characters".
- Buttons: "Cancel", "Log request".
- Confirmation: title "Log this request?", body "Nothing is saved until you confirm.", buttons "Log request" / "Cancel".
- Success: toast "Request logged"; the window closes; the list, the dashboard count and the maintenance report refresh.
- Behaviour from the backend: when a unit is chosen, the request is linked automatically to that unit's active tenancy (so the tenant's name shows, and the tenant sees it in their portal as a new update). A request logged by the office starts with status Open.
- Refusals: unit not in the chosen property → "That unit is not in the chosen property."; unit missing → "That unit could not be found."

#### Update a request (window)
- Opened by the "Update" button or by clicking the request title. Window title: the request's title.
- Read-only summary line at the top, template: "{Kind} · {Category} · {Location}{ · tenant name}. Reported {D MMM YYYY, HH:mm}{ through the tenant portal}." – the words " through the tenant portal" appear only when the tenant reported it from the portal. Below it the full description.
- Fields (none marked required):
  - "Status" – "Open", "In progress", "Resolved", "Closed".
  - "Priority" – "Low", "Normal", "High", "Urgent".
  - "Assigned to" – free text, placeholder "A person or contractor" (server limit 200 characters).
  - "Their email" – placeholder "name@example.com". Error: "Enter a valid email address".
  - Checkbox "Email this request to the responsible person" – description "Sends the request details when you save", or once it has been sent before "Last emailed {D MMM YYYY, HH:mm}". Always starts unticked. If ticked with no email: "Add an email address to send the request to".
  - "Resolution note" – free text, placeholder "What was done" (server limit 4000 characters).
- Buttons: "Cancel", "Save".
- Confirmation without the email tick: title "Save changes to this request?", body "Nothing is saved until you confirm.", buttons "Save changes" / "Cancel".
- Confirmation with the email tick: title "Save and email the responsible person?", body "The request is emailed to {email}.", buttons "Save and send" / "Cancel".
- Success toast: "Request updated", or with the email tick "Request updated and emailed to {email}". The window closes.
- Requires `maintenance.manage`.

#### Statuses, transitions and notifications (from the backend)
- Statuses: Open, In progress, Resolved, Closed. There is no enforced order: any status can be chosen from any other in the Update window.
- "Open" and "In progress" count as open (sidebar badge, dashboard, "Open requests"); "Resolved" and "Closed" count as done.
- Moving to Resolved or Closed records the resolution time (kept when moving between those two). Moving back to Open or In progress clears it (reopens the request).
- Requests reported by a tenant from the portal arrive with status Open, priority Normal, linked to the tenant's active tenancy and unit; the tenant chooses kind, category, title and description only.
- Who is notified:
  - The responsible person, by email, only when staff tick "Email this request to the responsible person" and save. Email subject: "{company name}: {request title} ({property}, unit {unit})" or "… ({property}, common area)". The body greets "Hello {assigned to}," (or "Hello,"), says "{company name} has assigned you this {kind} request." and lists Request, Where, Category, Priority, Status, Reported date, Tenant name (if any) and the Details, ending "Questions? Contact {company name} on {company phone or email}." The tenant's phone and email are not included.
  - The tenant: no email is sent. Any office change to the request (or the office logging a request on their unit) marks it as an unseen update for the tenant in their portal until they open their requests there.
  - Staff: no email or Inbox item is sent when a tenant reports a request. It appears in the Maintenance list and in the sidebar "Maintenance" count badge.
- There is no delete action for a request and no way to edit its title, description, kind, category, property or unit after it is logged.

---

### Reports

Source: `frontend/src/pages/reports/*`; `backend/app/reports/router.py`.

#### Reports page (frame)
- Route: `/reports`. Sidebar link "Reports". Requires permission `reports.view` ("View reports"); otherwise the "No access" page. The dashboard links here with `?tab=executive` and `?tab=arrears`.
- Page title: "Reports". No subtitle.
- Header control: a property dropdown (shown once the company has at least one non-archived property), first option "All properties" (default) then each property. It applies to every tab and stays while switching tabs (kept in the address as `?property={id}`).
- Tabs, in on-screen order, in three groups separated by a thin rule: "Executive summary" | "Rent roll", "Collections", "Arrears", "Deposits" | "Occupancy", "Tenant register", "Maintenance". The page opens on "Arrears" unless the address names another tab (`?tab=executive|rent-roll|collections|arrears|deposits|occupancy|register|maintenance`).
- Tab count badges: "Arrears" shows the number of tenancies owing (red); "Maintenance" shows the number of open requests (amber); both for the chosen property, shown only when above zero.
- Common report-card buttons (`ReportActions`): "Download CSV" (downloads straight away, with the current server-side filters; the CSV's column headings are technical field names, e.g. `tenant_name`, `days_0_30`) and "Preview PDF" (opens the PDF preview window, from which the PDF is downloaded). In addition every table has the standard "Download" menu (CSV / Excel / PDF of the rows on screen).
- Small search boxes inside reports narrow the table on screen only.
- Common states: loading skeleton; error alert "Could not load the report."

#### Executive summary tab
- Top line: "{property name}" or "{n} property/properties, {n} unit(s)" followed by " · as at {D MMM YYYY}". Button: "Preview PDF" (PDF window titled "Executive summary"). No "Download CSV" button on this tab.
- Error state: "Could not load the executive summary."
- Four cards:
  - "Collected this month" – amount; badge "{n}% of billed" (green from 90%, yellow from 60%, else red); hint "Of {KSh billed} billed ({rate}%)".
  - "Still to collect" – this month's billed minus collected, never below zero; hint "This month's billing not yet paid" or "This month's billing is covered".
  - "Arrears" – amount; badge "{n}% over 90 days" when any; hint "{KSh} over 90 days".
  - "Occupancy" – "{rate}%"; hint "{occupied} of {units} units let, {vacant} vacant" (the vacant part only when above zero).
- Card "Billed against collected" – description "Last 6 months: billed {KSh}, collected {KSh} ({n}%)." with a chart of billed vs collected per month.
- Card "Portfolio" – description "Where things stand today." Facts: "Expected a month", "Deposits held", "Vacant units" (with link "Rent roll" to the Rent roll tab), "Open requests" (with link "View" to /maintenance), "Urgent requests".
- Card "By property" – description "Billed {KSh}, collected {KSh}, arrears {KSh} this month." Table (caption "Executive summary by property") columns: "#", "Property" (links to the property page), "Let" ("{occupied} / {units}"), "Occupancy" (bar and %), "Expected / month" (hidden on phones), "Billed", "Collected", "Collected %" (hidden on phones; "–" when nothing billed), "Arrears".
- Filters: only the page's property dropdown.

#### Rent roll tab
- Cards: "Units let" ("{let} of {total}"; hint "{n} unit(s) vacant" or "Fully let"); "Expected a month" (hint "Rent {KSh} plus {KSh} other charges"); "Vacant potential" (hint "Asking rent of {n} vacant unit(s), a month" or "No vacant units"); "Balance owed" (hint "Across {n} unit(s)" or "Every let unit is paid up").
- Card title "Rent roll". Description with rows: "{let} of {total} units let. Expected {KSh} a month (rent {KSh}); balance {KSh}. Vacant potential {KSh}." Without rows: "Every active unit with its tenant, rent, recurring charges and balance."
- Buttons: "Download CSV", "Preview PDF" (PDF titled "Rent roll").
- Filters (shown when there are rows): search box placeholder "Unit, tenant or account"; switch "All" (default) / "Let" / "Vacant". Both are on-screen only.
- Table columns: "#", "Unit" (links to the property page), "Property", "Type" (hidden on phones; "Bedsitter", "Studio", "1 bedroom", "2 bedroom", "3 bedroom", "4+ bedroom", "Shop", "Office", "Other"), "Tenant" (links to the tenant; a "Vacant" badge for an empty unit), "Account", "Rent", "Other charges" (hidden on phones), "Expected / month", "Asking rent" (hidden on phones), "Balance".
- Covers one row per active unit of an active property, vacant units included.
- Empty: title "No units", description "Add units to a property to build the rent roll." No match: "No matching units" / "Clear the filter to see every unit."

#### Collections tab
- Period pickers at the top: "From" and "To" (month pickers, shown as "MMM YYYY", each clearable). Default: the last six months (this month and the five before). "From" cannot be after "To".
- Cards (when there are rows): "Billed" (hint "New charges over {n} month(s), deposits excluded"); "Collected" (badge "{n}% of billed"; hint "Every payment received in the period"); "Billed, not collected" (hint "The gap between billing and receipts" or "Receipts cover the billing"); "Best month" (month name; hint "{KSh} collected").
- Card "Billed against collected" (when more than one month) – description "Each month's new charges beside the payments received in it." with a chart.
- Card title "Collections". Description with rows: "Billed {KSh}, collected {KSh}. Billed counts new charges by invoice month, deposits excluded." Without rows: "Billed and collected per property and month."
- Buttons: "Download CSV", "Preview PDF" (PDF titled "Rent collection").
- Table columns: "#", "Month" (e.g. "November 2026"), "Property", "Billed", "Collected", "Collected %" (hidden on phones; "–" when nothing billed). One row per month and property.
- Empty: title "Nothing billed or collected", description "Pick a different range of months."

#### Arrears tab (the default tab)
- Cards: "Active tenancies" (hint "Unpaid charges of {n} current tenant(s), deposits excluded"); "Over 90 days old" (hint "{n}% of all arrears: the hardest to recover" or "Nothing has been owed that long"); "Moved out" (hint "Left owed by {n} former tenant(s), deposits excluded"); "Deposits unpaid" (hint "Deposits billed but not yet covered by payments").
- Card "Ageing" (when anything is owed) – description "{KSh} owed by {n} tenancy/tenancies, by how long each charge has gone unpaid. Deposits excluded." A stacked bar and four bands, each with its amount and "{n}% of arrears": "0–30 days", "31–60 days", "61–90 days", "Over 90 days".
- Card title "Arrears". Description: "Tenancies that owe money, aged by the date of the unpaid charge. Payments clear the oldest charges first; unpaid deposits are shown apart."
- Buttons: "Download CSV", "Preview PDF" (PDF titled "Arrears and ageing").
- Filters (shown when there are rows; on-screen only): search box placeholder "Tenant, account or unit"; switch "All" (default) / "Current" / "Moved out". When a filter is on, the note "Showing {n} of {total}. The CSV and PDF include every row." appears.
- Table columns: "#", "Tenant" (links to the tenant; a "Moved out" badge for an ended tenancy), "Account", "Unit", "Property" (hidden on phones), "Balance", a small age bar (no heading; hidden on phones), "0–30 days", "31–60 days", "61–90 days", "Over 90 days", "Deposit unpaid" (hidden on phones).
- Empty: title "No arrears", description "Every tenancy is paid up." No match: "No matching tenancies" / "Clear the filter to see everyone who owes."

#### Deposits tab
- Cards (when there are rows): "Held now" (hint "Paid, less applied to final bills and refunded"); "Paid of required" (hint "Of {KSh} required ({n}%)"); "Unpaid" (hint "Still due from {n} tenant(s)" or "Every deposit is paid"); "Applied and refunded" (hint "Applied {KSh}, refunded {KSh}").
- Card title "Security deposits". Description with rows: "Required {KSh}, paid {KSh}, unpaid {KSh}, held {KSh}." Without rows: "Deposits required, paid, applied to final bills, refunded and still held."
- Buttons: "Download CSV", "Preview PDF" (PDF titled "Security deposits").
- Filters: search box placeholder "Tenant, account or unit" (on-screen only); switch "All" (default) / "Active" / "Moved out" (applied by the server, so it also applies to the CSV and PDF).
- Table columns: "#", "Tenant" (links to the tenant; "Moved out" badge for an ended tenancy), "Account", "Unit", "Property" (hidden on phones), "Required", "Paid", "Unpaid", "Applied" (hidden on phones), "Refunded" (hidden on phones), "Held".
- Empty: title "No deposits", description "No tenancy with a deposit matches this status." No match: "No matching deposits" / "Clear the search to see every deposit."

#### Occupancy tab
- Cards (when there are rows): "Occupancy" ("{n}%"; hint "{let} of {n} active unit(s) let"); "Units let" (hint "Across {n} property/properties"); "Vacant units" (hint "Most at {property} ({n})" or "Nothing to let"); "Fully let" ("{full} of {properties}"; hint "Every property is full" or "{n} property has / properties have vacancies").
- Card title "Occupancy". Description with rows: "{let} of {total} active units let across {n} property/properties." Without rows: "Let and vacant units per active property."
- Buttons: "Download CSV", "Preview PDF" (PDF titled "Occupancy and vacancy").
- Table columns: "#", "Property" (links to the property page), "Units", "Occupied", "Vacant", "Occupancy" (bar and "{rate}%").
- Filters: only the page's property dropdown.
- Empty: title "No properties yet", description "Add a property and its units to see occupancy.", with a button "Properties" (goes to /properties).

#### Tenant register tab
- Cards (when there are rows): "Tenants" (hint lists what applies: "{n} active", "{n} moved out", "{n} without a tenancy"); "Monthly rent" (hint "Rent of the tenancies listed"); "Balance owed" (hint "Owed by {n} tenant(s)" or "Nobody listed owes"); "Paid up" (hint "Of {n} tenant(s), with nothing owing").
- Card title "Tenant register". Description with rows: "{n} row(s): monthly rent {KSh}, balance {KSh}." Without rows: "Every tenant with their unit, contacts, rent and balance."
- Buttons: "Download CSV", "Preview PDF" (PDF titled "Tenant register").
- Filters: search box placeholder "Name, phone, account or unit" (on-screen only; it also matches email and ID number); switch "Active" (default) / "Moved out" / "All" (applied by the server). With "All", tenants who have no tenancy are listed too (but not when a single property is chosen).
- Table columns: "#", "Tenant" (links to the tenant), "Phone", "Email", "Unit" ("{unit}, {property}"), "Account", "ID number" (hidden on phones), "Since" ("{start date}" or "{start} – {end}"; hidden on phones), "Rent", "Deposit" (hidden on phones), "Status" (badge "Active", "Ended" or "No tenancy"), "Balance".
- Empty: title "No tenants", description "No tenancies match this status." No match: "No matching tenants" / "Clear the search to see everyone."

#### Maintenance tab
- Cards (when there are rows): "Reported" (hint "{n} complaint(s), {n} maintenance request(s)"); "Resolved" (hint "{n}% of requests, in {x.x} days on average" or "Nothing resolved in this period"); "Still open" (hint "Oldest has waited {Today | 1 day | n days}" or "Nothing is waiting"); "Urgent and open" (hint "Needs attention now" or "No urgent request is open").
- Card "Resolution analytics" (when there are rows) with a switch "Complaints" (default) / "Maintenance" / "Both". Description is one of: "No {complaint|maintenance request|request}s were reported in this period."; "{resolved} of {n} {noun}(s) resolved ({n}%), in {x.x} days on average; half within {n} day(s), {n} within 2 days."; "None of the {n} {noun}(s) is resolved yet." Two side-by-side tables:
  - "By category" – columns "#", "Category", "Reported", "Resolved", "Open", "Resolved %", "Avg days", "Longest open".
  - "By responsible person" – columns "#", "Assigned to" (or "Unassigned"), "Reported", "Resolved", "Open", "Resolved %", "Avg days", "Longest open".
  - "Resolved" here counts both Resolved and Closed.
- Card title "Complaints and maintenance". Description with rows, template: "{n} request(s) ({n} complaints): {n} open, {n} in progress, {n} resolved, {n} closed. Average {x.x} days to resolve." (only statuses with a count are listed; the average only when something is done). Without rows: "Requests reported in the period, with how long each stayed open."
- Buttons: "Download CSV", "Preview PDF" (PDF titled "Complaints and maintenance").
- Filters: "From" and "To" date pickers (shown as "D MMM YYYY", clearable; default the 90 days up to today); "Status" dropdown, placeholder "Any status", options "Open", "In progress", "Resolved", "Closed" (dates and status are applied by the server); search box placeholder "Title, unit, tenant or category" (on-screen only). The period filters on the date the request was reported.
- Table columns: "#", "Request", "Location", "Tenant", "Kind" ("{Kind} · {Category}"), "Priority", "Status", "Reported" (hidden on phones), "Days open" ("Today", "1 day", "{n} days": from reported to resolved, or to today while still open). Rows here are not clickable.
- Empty: title "No requests", description "Nothing was reported in this period." No match: "No matching requests" / "Clear the search to see every request in the period."

---

### Inbox

Source: `frontend/src/pages/inbox/InboxPage.tsx`, `frontend/src/pages/platform/InvoiceEmailModal.tsx`; `backend/app/platform/billing.py` (inbox section).

#### Inbox page
- Route: `/inbox`. Sidebar link "Inbox" under "Settings", shown to company admins only (with an unread-count badge). Admin only: for anyone else the server refuses and the page shows "Could not load your inbox".
- Page title: "Inbox". Subtitle: "Invoices for your TenMS subscription. Each is also emailed to your company's admins with the same PDF attached."
- What lands here: only the invoices TenMS (the platform) has sent to this company for its subscription. Nothing else (no maintenance, payment or tenant messages) appears in the Inbox. Voided invoices are left out. Newest first; the most recent 100.
- Table (caption "TenMS invoices"; standard Download menu). Columns: "#", "Invoice" (the invoice number; unread ones are visually marked), "Month" (e.g. "November 2026"), "Units", "Total" (amount, shown without "KSh" in the table), "Status" ("Unpaid" or "Paid"), "Sent" (date), "Due" (date), then action buttons:
  - "View invoice" – opens the PDF preview window titled "Invoice {number}" (download name "Invoice-{number}.pdf") and marks the invoice as read.
  - "Receipt" – only when the status is Paid; opens the PDF preview window titled "Receipt for {number}" (download name "Receipt-{number}.pdf").
  - "View email" – opens the email window (below) and marks the invoice as read.
- States: loading skeleton; error: title "Could not load your inbox", description "Refresh the page to try again."; empty: title "Nothing here yet", description "Your TenMS invoices appear here when they are sent."
- There is no pay button, no delete and no "mark unread".

#### Email window
- Title: "Email for invoice {number}". Shows "Subject" with the subject line, then the email text. Buttons: an attachment button labelled "Invoice-{number}.pdf" (opens the invoice PDF preview) and "Close".
- Subject template: "TenMS invoice {number} for {Month YYYY}".
- Body template: "Hello {company name}," / "Your TenMS invoice {number} for {Month YYYY} is ready." / optional "Subscription: {n} units x KSh {rate} = KSh {amount}" / optional "Onboarding fee (one-off): KSh {amount}" / "Total due: KSh {total}" / "Due by: {D Month YYYY}" / "The invoice is attached as a PDF." / "You can also read it in TenMS: {site address}/inbox" / the platform owner's name.

---

### Settings

How the settings pages are reached: the sidebar group "Settings" (see "Conventions"). There is no single settings hub page and no tabs; each item is its own page.

#### Company settings

Source: `frontend/src/pages/settings/CompanySettingsPage.tsx`; `backend/app/company/router.py`.

- Route: `/settings/company`. Sidebar link "Company". Every staff member can open and read it. Changing anything requires permission `settings.company` ("Company settings"); without it every field is disabled, there is no "Upload logo" or "Save" button, and a grey notice reads "Only company admins can change these settings."
- Page title: "Company settings". No subtitle. Load error: "Could not load the company settings. Refresh the page to try again."
- Section "Logo" – description "Printed on invoices and shown in the tenant portal. PNG or JPEG."
  - Shows the current logo, or a dashed box "No logo uploaded".
  - Button "Upload logo" (file picker limited to PNG and JPEG). After choosing a file: confirmation title "Use this file as the company logo?", body "Nothing is saved until you confirm.", buttons "Upload logo" / "Cancel". Success toast: "Logo updated".
  - Limits: PNG or JPEG only (checked from the file's content), at most 1 MB. Refusal: "Logo must be a PNG or JPEG image under 1 MB." A file well over the limit (more than about 1 MB + 64 KB) is cut off earlier and shows the generic message "The file is too large. The limit is 5 MB." even though the logo limit is 1 MB.
  - A new logo replaces the old one. There is no "remove logo" button.
- The rest is one form saved with a single "Save" button at the bottom (confirmation title "Save company settings?", body "Nothing is saved until you confirm.", buttons "Save settings" / "Cancel"; success toast "Settings saved").
- Section "Contact details":
  - "Company name" – required; error "Name is required".
  - "Email", "Phone", "P.O. Box", "Address" – optional free text.
- Section "M-Pesa" – description "PayBill numbers tenants pay into. Both print on invoices and in the tenant portal."
  - "PayBill" – description "Rent and charges, paid with the account number".
  - "Token PayBill" – description "Prepaid electricity tokens".
  - (These are display numbers only; the automatic M-Pesa connection is set up on the separate M-Pesa page.)
- Section "Numbering" – description "Write {n} where the running number goes. Changing a format only affects numbers issued from now on."
  - "Invoice number format" – live description "Prints like {format with 1001 in place of {n}}" (e.g. format "INV{n}KE" shows "Prints like INV1001KE"); when the format is not valid the description is "For example INV{n}KE".
  - "Account number format" – live description "Prints like …" with 1001; fallback "For example A{n}".
  - Rules: the only token is `{n}`; it must appear exactly once (error "Include {n} exactly once, where the number goes"); at most 40 characters (error "Keep it to 40 characters or fewer"). The server also allows only letters, digits, space and the characters `_ . / # -` around `{n}`; any other character is refused on save with the generic message "Please check the details you entered."
- Section "Billing":
  - "Water rate (KSh per unit)" – a number with up to 2 decimals; error "Enter an amount like 150 or 150.50".
  - "Billing day" – whole number 1 to 28; error "Must be between 1 and 28".
  - "Due day" – whole number 1 to 28; error "Must be between 1 and 28".
  - "Move-in charge" – switch "Pro-rated" / "Full month".
- Section "Late payment penalty":
  - Switch "Charge a late payment penalty" – description "Charged automatically on rent still unpaid at the end of the due day (the {due day as 1st/2nd/3rd…}). Only months due on or after the day you switch this on are charged."
  - When a penalty is already switched on: the line "Charging since {D MMM YYYY}" (the date it was switched on; changing only the rate keeps this date; switching off clears it).
  - Shown only while the switch is on:
    - "Penalty rate (%)" – above 0 and at most 50, up to 2 decimals; error "Enter a rate between 0.01 and 50". It is a percentage of the unpaid rent (backend definition). There is no fixed-amount option: the penalty type is always a percentage.
    - "Days to wait before charging" – whole number 0 to 15 (starts at 3 in the form until the company's saved value loads); error "Enter 0 to 15 days". Its description changes with the values: "Payments dated by the due day but recorded later still count; charged on the {due day + days + 1, as an ordinal}." when that day is the 28th or earlier; otherwise "Payments dated by the due day but recorded later still count; charged {days + 1} days after the due day."; and while the entry is not a valid number just "Payments dated by the due day but recorded later still count."
  - Switching the switch off and saving turns the penalty off.

#### M-Pesa (Daraja) settings

Source: `frontend/src/pages/settings/MpesaSettingsPage.tsx`; `backend/app/mpesa/router.py`, `daraja.py`, `service.py`.

- Route: `/settings/mpesa`. Sidebar link "M-Pesa" (and the "M-Pesa Paybill … Not connected" block at the foot of the sidebar). Requires permission `settings.mpesa` ("M-Pesa integration"). Without it the page shows only: "Your role does not include the M-Pesa connection. Ask a company admin if you need it."
- Page title: "M-Pesa". No subtitle.
- Step 1 – section "Daraja app" – description "From your app on developer.safaricom.co.ke. The key and secret are stored encrypted and never shown again."
  - "Shortcode" – description "Your PayBill number"; must be 5 to 10 digits; error "Enter the 5 to 10 digit PayBill shortcode".
  - "Environment" – description "Sandbox for testing with Safaricom's test credentials"; switch "Sandbox" (default) / "Production". Sandbox talks to Safaricom's test system (sandbox.safaricom.co.ke); Production talks to the live one (api.safaricom.co.ke).
  - "Consumer key" – required the first time; error "Enter the consumer key". Once saved the box is empty with the placeholder "Saved. Leave blank to keep it".
  - "Consumer secret" – password box; required the first time; error "Enter the consumer secret". Once saved: placeholder "Saved. Leave blank to keep it".
  - Button "Save". Confirmation: title "Save M-Pesa settings?", body "Nothing is saved until you confirm.", buttons "Save settings" / "Cancel". Success toast: "M-Pesa settings saved".
  - Saved keys and secrets are never displayed again; leave them blank on later saves to keep them, or type new ones to replace them.
  - Changing the shortcode or the environment clears the registration, so the URLs must be registered again.
- Step 2 – section "Callback URLs" (appears only after the settings have been saved once) – description "Safaricom sends each PayBill payment here. Register them once, and again after changing the shortcode or environment or issuing new URLs."
  - Two read-only boxes with a copy icon each: "Confirmation URL" and "Validation URL" (tooltip "Copy confirmation url" / "Copy validation url", then "Copied").
  - Status line: "Registered {D MMM YYYY, HH:mm}." or "Not registered yet: register these URLs so payments arrive." always followed by "Keep these URLs private: anyone with them can post payments to your account."
  - Button "Register URLs" – confirmation title "Register the callback URLs with Safaricom?", body "Nothing is saved until you confirm.", buttons "Register URLs" / "Cancel".
    - Success: a teal notice in the section "Safaricom accepted the URLs: {Safaricom's reply}" and the status line changes to "Registered …".
    - Failure: a red notice with the error text, followed where Safaricom gave a reason by " Safaricom said: {Safaricom's message}". Possible error texts: "Safaricom could not be reached. Try again in a few minutes."; "Safaricom refused the consumer key and secret. Check them and the environment."; "Safaricom refused to register the URLs."; "Save your M-Pesa settings before registering the URLs."; "TenMS is not reachable at a public https address, so Safaricom cannot call it. Contact TenMS support."; "The saved consumer key and secret can no longer be read. Enter them again and save."; "The M-Pesa settings changed while registering. Register the URLs again."
  - Button "New URLs" – confirmation title "Issue new callback URLs?", body "The current URLs stop working immediately: payments Safaricom sends to them are refused until you register the new URLs. Do this if the URLs may have leaked.", buttons "Issue new URLs" (red) / "Cancel". Success toast: "New callback URLs issued. Register them now." The status returns to "Not registered yet…".
- Section "Recent callbacks" (appears once the settings are saved) – description "The last 50 payments Safaricom sent, newest first. Matched ones are on the tenant's account; the rest wait in Payments › Unmatched."
  - Table (caption "Recent M-Pesa callbacks"; standard Download menu). Columns: "#", "Transaction" (the M-Pesa transaction ID, or "No ID"), "Received" (date and time), "Account" (the account number the payer typed, or "—"), "Amount", "Status".
  - Status cell: a callback badge – "Recorded" (a payment was created), "Duplicate" (that transaction was already recorded), "Failed" (could not be processed), "Pending" (received, not processed yet) – plus the payment's badge ("Matched", "Unmatched", "Reversed") when a payment exists, and a note where relevant:
    - Duplicate: "Already recorded".
    - Failed: "{reason}: enter it by hand", where the reason is "The amount is not valid", "No transaction ID" or "Could not be processed".
    - Recorded with a warning: "The transaction time is not valid: held in Unmatched at the time received".
  - Empty: title "No callbacks yet", description "Payments into your PayBill appear here once the URLs are registered."
- How incoming payments are handled (backend): every payment Safaricom sends is accepted and logged. If the account number typed by the payer matches a tenancy's account number the payment is recorded on that tenancy (Matched, and the receipt email is queued); otherwise it is held as Unmatched. Nothing Safaricom sends is lost; a failed one can be entered by hand from Payments.
- There is no "test connection" button other than "Register URLs", and no button to disconnect/remove the M-Pesa setup.

#### Users (staff)

Source: `frontend/src/pages/settings/StaffPage.tsx`; `backend/app/staff/router.py`.

- Route: `/settings/staff`. Sidebar link "Users". Every staff member can open the page and see the lists. Adding users, changing roles and deactivating require permission `settings.staff` ("Manage staff").
- Page title: "Users". Subtitle (only for those who can manage): "Add the people who work in this company and choose the role each one has."
- Header button (with `settings.staff`): "Add user".
- Load error: "Could not load the staff list. Refresh the page to try again."
- Section "Members" – table (caption "Members"; standard Download menu). Columns: "#", "Name", "Email", "Role", "Status" ("Active" / "Inactive"), and an action column.
  - "Role" shows "Admin" for a company admin. For staff it shows the staff role's name (the default role's name, normally "Staff", when none is assigned). For someone with `settings.staff`, an active staff member's role is a dropdown of all staff roles when the company has two or more roles. Choosing another role asks: title "Change the role of {name}?", body "Nothing is saved until you confirm.", buttons "Change role" / "Cancel". Success toast: "Role changed". An admin's role cannot be changed here (there is no control to turn staff into an admin or an admin into staff).
  - Action: a "Deactivate" icon button (tooltip "Deactivate") on active members, for those with `settings.staff`; only a company admin sees it on an admin's row. Confirmation: title "Deactivate member", body "Deactivate {name}? They will no longer be able to access this company.", buttons "Deactivate" (red) / "Cancel". Success toast: "Member deactivated". The member stays in the list with status "Inactive".
- Section "Pending invitations" – table (caption "Pending invitations"; standard Download menu). Columns: "#", "Name", "Email", "Role", "Expires" (date). Lists invitations not yet accepted and not yet expired; an invitation is valid for 7 days and disappears from the list when it expires or is accepted. Empty: title "No pending invitations", description (for managers) "People added without a starting password appear here until they accept their email invitation."

##### Add user (window)
- Window title: "Add user". Requires `settings.staff`.
- Fields:
  - "Full name" – required; error "Name is required".
  - "Email" – required; error "Enter a valid email".
  - "Role" – dropdown, defaults to the first choice. Choices: each staff role by name (if no roles have loaded, a single "Staff"), and – only when the person adding is a company admin – "Admin (can do everything)".
  - "Starting password" – optional; description "Set one to add the user right away and pass it on to them. Leave it blank to email an invitation link instead, so they choose their own." Error if shorter than 8 characters: "Use at least 8 characters, or leave it blank to send an invitation".
- The submit button reads "Send invitation" while the password is blank and "Add user" once a password is typed. "Cancel" closes the window.
- Without a password (invitation): confirmation title "Send this invitation?", button "Send invitation"; success toast "Invitation sent". The person is emailed (subject "You have been invited to TenMS") a link valid for 7 days and appears under "Pending invitations" until they accept.
- With a password (immediate): confirmation title "Add this user?", button "Add user"; success toast "User added. Give them the starting password." No email is sent; the user is a member at once and signs in with that password.
- Both confirmations use the body "Nothing is saved until you confirm." and a "Cancel" button.
- Refusals:
  - Inviting someone who is already an active member: "That person is already a member of this company."
  - Using a starting password for an email that already has a TenMS account: "That email already has a TenMS account. Leave the starting password blank to send them an invitation instead."
  - Giving a role (or Admin) that carries permissions you do not hold yourself: "You can only give or change permissions that you hold yourself." Only a company admin can add an admin.
  - Password under 8 characters (server check): "Password must be at least 8 characters."

##### Limits and things the page does not offer
- The last active admin cannot be deactivated: "A company needs at least one active admin."
- A non-admin with `settings.staff` cannot deactivate an admin (no button; the server answers "You can only give or change permissions that you hold yourself.").
- Changing a staff member's role is refused when either the old or the new role holds a permission the person making the change does not hold ("You can only give or change permissions that you hold yourself.").
- Nothing in the code stops an admin deactivating their own membership, provided another active admin exists (the Deactivate button is shown on one's own row).
- There is no "Reactivate" button, no "Remove/Delete user" button, no "Resend invitation" and no "Cancel invitation" button on this page. A deactivated person regains access when they are invited again and accept (accepting an invitation re-activates the existing membership). A lapsed or lost invitation is replaced by sending a new one with "Add user".
- There is no control to edit a member's name or email.

#### Roles & permissions

Source: `frontend/src/pages/settings/RolesPage.tsx`; `backend/app/roles/router.py`; `backend/app/auth/permissions.py`.

- Route: `/settings/roles`. Sidebar link "Roles & permissions". Requires permission `settings.roles` ("Manage roles and permissions"); otherwise the "No access" page.
- Page title: "Roles & permissions". Subtitle: "Choose what each staff role can see and do. Hover a permission to see what it covers. Company admins can always do everything."
- Header buttons: "Discard" (only while there are unsaved ticks; drops them), "New role", and the save button, which reads "Save changes" (disabled) when nothing has changed and "Save 1 change" / "Save {n} changes" when ticks have changed.
- Load error: "Could not load the roles. Refresh the page to try again."

##### Built-in and custom roles
- "Admin" is not an editable role: it is a locked column (lock icon, every box ticked and disabled). Company admins always hold every permission.
- Every company has one built-in default staff role named "Staff" (created automatically). It starts with every permission except the five Settings permissions and "Waive late penalties". It can be renamed and its permissions changed, but it cannot be deleted. Staff with no specific role assigned get the default role.
- Any other role is a custom role created with "New role". A company can have at most 30 roles in total ("This company has reached the limit of 30 roles.").
- Role columns are ordered: default role first, then the others alphabetically.

##### The permission matrix (desktop)
- A grid headed "#" and "Permission", then a column "Admin", then one column per staff role (hovering a role name shows "{role}: {No one yet | 1 person | n people}{, default role}"). Each role name has a "…" menu (see below).
- Rows are grouped; each group row has a tick box per role that ticks or clears the whole group for that role. Hovering a permission label shows its description.
- Ticking or clearing boxes only changes the screen until the save button is pressed. Confirmation: title "Save the permission changes?", body "Nothing is saved until you confirm.", buttons "Save changes" / "Cancel". Success toast: "Permissions saved".
- A box for a permission you do not hold yourself is disabled, with the tooltip "You can only change permissions you hold yourself".
- On phones the grid is replaced by a "Role" dropdown (with the same "…" menu), a line "{No one yet | 1 person | n people}" plus " · default role" for the default role, and the permissions as a list of tick boxes labelled "{number}. {label}" with the description underneath, grouped under the group names.

##### The permission catalogue (exact numbering, groups, labels and descriptions as shown)
Group "Dashboard"
1. "View dashboard" (`dashboard.view`) – "See the dashboard figures: collections, arrears and occupancy."

Group "Properties"
2. "Manage properties and units" (`properties.manage`) – "Add, edit and archive properties and units."

Group "Tenants"
3. "View tenants" (`tenants.view`) – "See tenants, their tenancies, statements and agreements."
4. "Manage tenants" (`tenants.manage`) – "Enrol tenants, edit their details and tenancy, invite them to the portal and attach agreements."
5. "End tenancies" (`tenancies.end`) – "Record move-out charges, end a tenancy, apply the deposit and refund it."

Group "Meter readings"
6. "View meter readings" (`readings.view`) – "See water meter readings."
7. "Enter meter readings" (`readings.manage`) – "Enter and correct water meter readings."

Group "Billing"
8. "View billing runs and invoices" (`billing.view`) – "Open billing runs and invoices and download invoice PDFs."
9. "Run billing" (`billing.manage`) – "Generate, refresh and issue billing runs."
10. "Edit invoice lines" (`invoices.edit`) – "Add, change and remove lines on an invoice."
11. "Void invoices" (`invoices.void`) – "Void an issued invoice."
12. "Waive late penalties" (`penalties.waive`) – "Waive a late rent penalty."

Group "Payments"
13. "View payments" (`payments.view`) – "See recorded payments and the suspense list."
14. "Record payments" (`payments.record`) – "Record payments, upload M-Pesa statements and assign suspense payments."
15. "Reverse payments" (`payments.reverse`) – "Reverse a recorded payment."

Group "Maintenance"
16. "View maintenance requests" (`maintenance.view`) – "See maintenance requests."
17. "Manage maintenance requests" (`maintenance.manage`) – "Log maintenance requests and update their status."

Group "Reports"
18. "View reports" (`reports.view`) – "Open and download all reports."

Group "Settings"
19. "Company settings" (`settings.company`) – "Change the company profile, billing settings and logo."
20. "Manage staff" (`settings.staff`) – "Invite and deactivate staff and change their role."
21. "Manage roles and permissions" (`settings.roles`) – "Create roles and change what each role can do."
22. "M-Pesa integration" (`settings.mpesa`) – "Change the M-Pesa settings and see callbacks."
23. "Import data" (`settings.import`) – "Import tenants and opening balances from a spreadsheet."

Default "Staff" role starts with numbers 1–11 and 13–18 ticked (everything except 12 and 19–23).

Open to every staff member regardless of role (backend note): the property and unit lists, the list of billing periods, the company profile (read-only) and the staff list.

##### New role (window)
- Opened by "New role" (blank) or by "Duplicate" in a role's menu (pre-filled). Window title: "New role".
- Fields:
  - "Role name" – required, placeholder "Caretaker, Accountant, Front desk". When duplicating it starts as "{role name} copy". Errors: "Name is required", "Keep the name under 60 characters" (up to 60 characters are accepted), "Another role already has this name" (names compare without regard to capital letters).
  - "Start with" – description "Copy another role's permissions, or start with none and tick what the role needs."; options "No permissions" (default for a blank new role) and "Same as {role name}" for each existing role (pre-selected when duplicating).
- Buttons: "Cancel", "Create role". Confirmation: title "Save this role?", body "Nothing is saved until you confirm.", buttons "Save role" / "Cancel". Success toast: "Role created".
- Refusals: copying a role that holds permissions you do not hold: "You can only give or change permissions that you hold yourself."; "Another role already has this name."; "This company has reached the limit of 30 roles."

##### Role menu ("…" beside a role name)
- "Rename" – opens the window titled "Rename role" with the single field "Role name"; buttons "Cancel", "Rename"; confirmation title "Save this role?", buttons "Save role" / "Cancel"; success toast "Role renamed".
- "Duplicate" – opens the "New role" window pre-filled as above.
- "Delete" – for the default role the item is disabled and reads "Default role cannot be deleted". Otherwise it asks: title "Delete role", body "Delete the {role name} role? This cannot be undone." or, when people hold the role, "Delete the {role name} role? Move its people to another role first: a role that is in use cannot be deleted."; buttons "Delete" (red) / "Cancel". Success toast: "Role deleted".
  - Refusals: "This role is still given to someone or to a pending invitation. Move them to another role first." (this counts deactivated members who still carry the role and pending invitations too); "The default role cannot be deleted."; "You can only give or change permissions that you hold yourself." (the role holds a permission you do not).
- Which role is the default cannot be changed from this page.

#### Import from spreadsheet ("Import portfolio")

Source: `frontend/src/pages/settings/ImportPage.tsx`, `imports.ts`; `backend/app/imports/*`; `backend/app/payments/statements.py` (file reading).

- Route: `/settings/import`. Sidebar link "Import". Requires permission `settings.import` ("Import data"). Without it the page shows only: "Your role does not include importing a portfolio. Ask a company admin if you need it."
- Page title: "Import portfolio". No subtitle.
- Purpose: bring a company's existing tenants into TenMS in one go – properties, units, tenants, tenancies, recurring charges, the last meter reading, the opening balance and the deposit already held.

##### Section "Upload a spreadsheet"
- Description: "One row per tenancy. You will check every row before anything is imported."
- Instruction text: "Fill in the template: property, unit and unit type; the tenant; the start date and monthly rent; the deposit you already hold and the opening balance (arrears positive, credit negative); the last meter reading with its date; and the tenant's existing account number (left blank, TenMS allocates one). Rows with the same property or email share the property or tenant, and existing properties and vacant units are matched by name."
- Link: "Download the template (CSV)" – downloads `tenms-import-template.csv`. There is one template and one sheet: a single header row with these columns (one row per tenancy is then added underneath): `property`, `location`, `unit`, `unit_type`, `default_rent`, `meter_number`, `tenant_title`, `tenant_name`, `email`, `phone`, `id_number`, `start_date`, `monthly_rent`, `deposit_held`, `opening_balance`, `last_reading`, `last_reading_date`, `account_number`, `internet`, `service_charge`, `garbage`.
- The page names these columns: "Property", "Location", "Unit", "Unit type", "Default rent", "Meter number", "Title", "Tenant name", "Email", "Phone", "ID number", "Start date", "Monthly rent", "Deposit held", "Opening balance", "Last reading", "Last reading date", "Account number", "Internet", "Service charge", "Garbage".
- File box: label "Spreadsheet" (required), placeholder "Choose a .csv or .xlsx file", description "Up to 5 MB". If nothing is chosen: "Choose the spreadsheet file".
- Button: "Preview" (uploads and checks the file; nothing is imported yet; no confirmation dialog at this step).
- Accepted files: CSV (.csv) or Excel (.xlsx; only the first sheet is read), up to 5 MB and 20,000 rows. Column headings are matched by name ignoring capitals, spaces and hyphens; unknown columns are ignored; blank rows are skipped; the heading row is the first non-blank row.
- Upload refusals (shown under the file box):
  - Missing required columns: "Missing columns: {column names}." – the columns that must be present in the header are Property, Unit, Tenant name and Start date.
  - "The file has no rows to import. Fill in one row per tenancy under the template header."
  - "The file is too large. The limit is 5 MB." (also shown for more than 20,000 rows)
  - "Upload the statement as a CSV or Excel (.xlsx) file." (wrong file type – the wording mentions "statement" because the message is shared with statement uploads)

##### What each row needs (validation rules from the backend)
- Required on every row: Property, Unit, Tenant name, Start date.
- Unit type is required when the row creates a new unit. Accepted values: bedsitter, studio, one_bedroom, two_bedroom, three_bedroom, four_bedroom_plus, shop, office, other (capitals ignored; spaces or hyphens instead of underscores are accepted).
- Monthly rent: if blank it falls back to the existing unit's default rent, or to the row's Default rent; if none of these exists it is an error (required). For a new unit with no Default rent, the default rent is set to the Monthly rent.
- Dates (Start date, Last reading date) are accepted as YYYY-MM-DD, DD/MM/YYYY, DD-MM-YYYY, DD.MM.YYYY or YYYY/MM/DD (or a real Excel date) and cannot be in the future.
- Amounts may contain thousands commas. Only Opening balance may be negative (arrears positive, credit negative).
- Last reading and Last reading date must be given together or both left blank.
- Email is optional; rows with the same email are one tenant and must carry the same tenant name; an email that already belongs to a tenant of the company reuses that tenant (the name must match).
- Account number is optional: 1–20 letters, digits or hyphens (stored in capitals), not already used by another tenancy and not repeated in the file. Left blank, TenMS allocates one on import.
- An existing property is matched by name (capitals ignored) and must not be archived; an existing unit is matched by its label within the property, must not be archived, must be vacant, and the start date must not be before the previous tenant's move-out. The same unit cannot appear on two rows.
- Internet, Service charge and Garbage: an amount in any of these becomes a monthly recurring charge on the tenancy.

##### Preview (after "Preview", or "Review"/"View" on a past import)
- Four cards: "Ready" (count; hint "{n} new property/properties, {n} new unit(s), {n} new tenant(s)"); "With errors" (count; hint "Fix these in the spreadsheet"); "Opening balances" (total; hint "Brought forward on the first invoice"); "Deposits held" (total; hint "Already paid: not billed again").
- If any row has errors: a red notice titled "{n} row(s) with errors" – "Fix them in your spreadsheet and upload it again. Nothing is imported until every row is valid."
- Section "Rows" – description "{n} row(s) read from {file name}, in file order." Table (caption "Import rows"; standard Download menu). Columns: "#", "Row" ("Row {line number in the file}"), "Check" (badge "Ready", or "Invalid" with one red line per problem as "{Column}: {problem}"), "Tenant", "Email", "Property", "Unit", "Creates" (any of "tenant", "property", "unit", comma-separated, or "—"), "Start", "Account" (the account number, or the hint "allocated on import"), "Rent" (hidden on phones), "Deposit held" (hidden on phones), "Opening balance".
- Row problem wordings (after the column name and a colon): "required"; "not a date (use YYYY-MM-DD or DD/MM/YYYY)"; "in the future"; "not a valid amount"; "cannot be negative"; "not a unit type (e.g. studio, two_bedroom, shop)"; "not a valid email"; "property is archived"; "unit is archived"; "unit already has an active tenant"; "before the previous tenant's move-out"; "unit appears on an earlier row"; "already used by another tenancy"; "used on an earlier row"; "use 1–20 letters, digits or hyphens"; "this email belongs to a tenant with another name"; "a different reading is recorded on that date"; "lower than the previous reading"; "higher than a later reading". Example: "Start date: in the future".
- An import still in preview is re-checked against current data each time it is opened.
- There is no way to edit rows on screen: fix the spreadsheet and upload it again.

##### Commit
- While a preview is open, the header shows the button "Commit import". It is disabled unless every row is valid and there is at least one valid row.
- Confirmation: title "Import {n} tenancy/tenancies?"; body "Creates {n} property/properties, {n} unit(s) and {n} tenant(s), and posts opening balances of {KSh} and deposits held of {KSh}." and "No invoices are created: these tenancies are billed from the next billing run. You can roll the import back until they have invoices, payments, move-out charges or an agreement."; buttons "Import" / "Cancel".
- Success: toast "Imported {n} tenancy/tenancies"; the preview is replaced by a green notice titled "Import complete" – "{n} tenancy/tenancies imported. They are billed from the next billing run, with the opening balance brought forward."
- The import is all-or-nothing. What it creates per row: the property and unit (unless they exist), the tenant (unless matched by email), an active tenancy with its account number, recurring charges, the last meter reading, an opening-balance entry dated the import date, and the deposit held (recorded as already charged and paid, so it does not change the balance and is not billed again).
- Refusals: "Some rows are no longer valid (the data changed since the preview). Check the errors and upload the file again."; "This import has already been committed."

##### Section "Past imports"
- Description: "A committed import can be rolled back until its tenancies have invoices, payments, move-out charges or an agreement."
- Table (caption "Past imports"; standard Download menu), newest first. Columns: "#", "File", "Status" ("Preview", "Imported", "Rolled back"), "Uploaded" (date), "Uploaded by", "Tenancies" (number of valid rows), "Opening balances" (hidden on phones), and actions:
  - "Review" (for an import still in Preview) or "View" (otherwise) – shows that import's cards and rows above.
  - "Roll back" – only for status Imported. Disabled, with the hint "Billing or tenancy records exist", once an invoice, payment, move-out charge, agreement or any other ledger entry exists for one of its tenancies.
- Empty: title "No imports yet", description "Upload your spreadsheet above to bring in your current tenants."
- Previews that were never committed stay in the list with status "Preview"; there is no delete button for them.

##### Roll back (undo)
- Confirmation: title "Roll back this import?"; body "This deletes the {n} tenancy/tenancies imported from {file name}, with the tenants, units, properties, meter readings, opening balances and deposits held that the import created. Records that existed before the import stay."; buttons "Roll back" (red) / "Cancel".
- Success: toast "Import of {file name} rolled back". When viewed, a rolled-back import shows a grey notice titled "Rolled back" – "Everything this import created was removed on {date}."
- Refusals: "Invoices, payments, move-out charges or agreements already exist for these tenancies, so the import can no longer be rolled back."; "Some imported records are now in use (a tenant was invited, or units or readings were added), so the import cannot be rolled back."; "Only a committed import can be rolled back."
- A rolled-back import cannot be re-committed; upload the file again to import it afresh.

---

#### Error messages seen in this slice

Code → user-facing text (from `frontend/src/pages/auth/errors.ts`; shown as a red toast unless noted). Any code not in the list, and network failures, show "Something went wrong. Please try again."

General
- `forbidden` → "You do not have permission to do that."
- `validation_error` (any server-side field check without its own message) → "Please check the details you entered."
- `not_found` → "That record could not be found."
- `file_too_large` → "The file is too large. The limit is 5 MB."
- `csrf_failed` → "Your session could not be verified. Refresh the page and try again."
- `invalid_token` → "Your session has expired. Please sign in again."

Maintenance
- `unit_not_in_property` → "That unit is not in the chosen property."
- `unit_not_found` → "That unit could not be found."
- `assignee_email_required` → "Add the responsible person's email address before sending them the request."

Reports
- `invalid_date_range` → "The start date must be before the end date." (the pickers normally prevent this)

Inbox
- `invoice_not_paid` → "A receipt is available once the invoice is paid in full."

Company settings
- `invalid_logo` → "Logo must be a PNG or JPEG image under 1 MB."

M-Pesa
- `mpesa_credentials_required` → "Enter the consumer key and consumer secret from your Daraja app."
- `mpesa_not_configured` → "Save your M-Pesa settings before registering the URLs."
- `mpesa_unreachable` → "Safaricom could not be reached. Try again in a few minutes."
- `mpesa_auth_failed` → "Safaricom refused the consumer key and secret. Check them and the environment."
- `mpesa_register_failed` → "Safaricom refused to register the URLs."
- `mpesa_public_url_invalid` → "TenMS is not reachable at a public https address, so Safaricom cannot call it. Contact TenMS support."
- `mpesa_credentials_unreadable` → "The saved consumer key and secret can no longer be read. Enter them again and save."
- `mpesa_config_changed` → "The M-Pesa settings changed while registering. Register the URLs again."

Users
- `already_member` → "That person is already a member of this company."
- `account_exists` → "That email already has a TenMS account. Leave the starting password blank to send them an invitation instead."
- `password_too_short` → "Password must be at least 8 characters."
- `last_admin` → "A company needs at least one active admin."
- `membership_not_found` → "That staff member could not be found."
- `not_staff` → "Only staff members have a staff role."
- `role_not_allowed` → "An admin does not take a staff role."
- `cannot_grant` → "You can only give or change permissions that you hold yourself."
- (For the invited person) `invitation_not_found` → "This invitation link is not valid."; `invitation_expired` → "This invitation has expired. Ask your administrator to send a new one."; `invitation_used` → "This invitation has already been used."

Roles
- `role_name_taken` → "Another role already has this name."
- `role_in_use` → "This role is still given to someone or to a pending invitation. Move them to another role first."
- `role_is_default` → "The default role cannot be deleted."
- `role_limit` → "This company has reached the limit of 30 roles."
- `role_not_found` → "That role could not be found. Refresh and try again."
- `cannot_grant` → "You can only give or change permissions that you hold yourself."

Import
- `unsupported_file` → "Upload the statement as a CSV or Excel (.xlsx) file."
- `import_empty` → "The file has no rows to import. Fill in one row per tenancy under the template header."
- `import_columns_missing` → on the Import page shown as "Missing columns: {names}." (generic text: "The file is missing required columns. Start from the TenMS template.")
- `import_invalid` → "Some rows are no longer valid (the data changed since the preview). Check the errors and upload the file again."
- `import_not_preview` → "This import has already been committed."
- `import_not_committed` → "Only a committed import can be rolled back."
- `import_has_activity` → "Invoices, payments, move-out charges or agreements already exist for these tenancies, so the import can no longer be rolled back."
- `import_in_use` → "Some imported records are now in use (a tenant was invited, or units or readings were added), so the import cannot be rolled back."
- Possible at commit when two people work at once: `duplicate_name` → "A property with this name already exists."; `duplicate_label` → "A unit with this label already exists in this property."; `duplicate_email` → "Another tenant already uses this email."; `unit_occupied` → "That unit already has an active tenant."; `duplicate_account_number` → "That account number is already in use."

#### Glossary candidates

- Request – a maintenance request or a complaint logged by the office or reported by a tenant from the portal; the "Kind" is "Maintenance" or "Complaint".
- Common area – a request logged against a property with no unit chosen; shown as "{property} (common area)".
- Responsible person / "Assigned to" – the person or contractor named on a request; they can be emailed the request details from the Update window.
- Open requests – requests with status "Open" or "In progress" (the sidebar badge and report counts).
- Resolved (in report figures) – requests with status "Resolved" or "Closed".
- Age / Days open – "Age" (Maintenance page) is whole days since the request was reported; "Days open" (report) is days from reported to resolved, or to today while still open.
- Arrears – unpaid non-deposit charges of a tenancy; aged in bands "0–30 days", "31–60 days", "61–90 days", "Over 90 days" by the date of the unpaid charge (payments clear the oldest charges first).
- Deposit unpaid – a deposit that was billed but not yet covered by payments; shown apart from arrears.
- Held (deposit) – deposit paid, less what was applied to final bills and refunded.
- Rent roll – every active unit with its tenant, rent, recurring ("other") charges, expected monthly amount and balance.
- Expected / month – a let unit's monthly rent plus its recurring charges.
- Asking rent / Vacant potential – a unit's default rent; the total asking rent of vacant units per month.
- Let / Vacant – a unit with / without an active tenant.
- Billed / Collected – new charges by invoice month (deposits excluded) / every payment received in the period.
- Moved out – label used in reports for a tenancy that has ended.
- Tenant register – list of tenants with unit, contacts, rent, deposit, status and balance.
- Executive summary – one-screen overview: this month's collection, arrears, occupancy, six-month billed-vs-collected, per-property table.
- Inbox – the company admins' list of TenMS subscription invoices sent by the platform (with the emailed text, PDF and receipt).
- PayBill / Token PayBill – the M-Pesa numbers printed on invoices and shown in the tenant portal: one for rent and charges (paid with the account number), one for prepaid electricity tokens.
- Account number – a tenancy's number, used by tenants as the M-Pesa account when paying; the format is set under "Numbering".
- {n} – the placeholder in a number format that is replaced by the next running number.
- Billing day / Due day – day of the month (1–28) for billing and for payment being due.
- Move-in charge – "Pro-rated" or "Full month": how the first month is charged.
- Late payment penalty – an automatic percentage charge on rent still unpaid after the due day plus the "Days to wait before charging".
- Daraja – Safaricom's developer service through which M-Pesa PayBill payments are sent to TenMS.
- Shortcode – the company's PayBill number as entered in the Daraja settings.
- Consumer key / Consumer secret – the credentials of the company's Daraja app; stored encrypted and never shown again.
- Sandbox / Production – Safaricom's test environment / the live environment.
- Callback URLs (Confirmation URL, Validation URL) – the private addresses Safaricom sends each PayBill payment to; they must be registered with Safaricom.
- Callback – one payment notification received from Safaricom ("Recorded", "Duplicate", "Failed", "Pending").
- Matched / Unmatched – a payment placed on a tenant's account / a payment waiting in Payments › Unmatched because no account matched.
- User / Member – a person with access to the company's back office (Admin or Staff).
- Admin – a company admin: holds every permission and is not limited by roles.
- Staff role – a named set of permissions given to staff; "Staff" is the built-in default role.
- Default role – the role staff get when none is assigned; cannot be deleted.
- Permission – one thing a role may see or do (23 in total, in 9 groups).
- Invitation – an emailed link, valid 7 days, with which a person sets their own password and joins.
- Starting password – a password set by the person adding a user so that the user exists at once, without an invitation email.
- Deactivate – switch off a member's access to this company (status "Inactive").
- Import / Portfolio import – bringing existing tenancies in from a spreadsheet: upload, preview, commit, optional roll back.
- Template – the CSV header row listing the import columns.
- Preview – an uploaded import that has been checked but not yet imported.
- Commit – carry out the import of a fully valid preview.
- Roll back – delete everything a committed import created (possible until invoices, payments, move-out charges or agreements exist).
- Opening balance – what a tenant owed (positive) or had in credit (negative) at the time of import; brought forward on the first invoice.
- Deposit held (import) – a deposit the landlord already holds; recorded as paid and not billed again.

#### UNSURE items

- UNSURE: whether the "Download CSV" files of reports are meant for end users as-is: their column headings are internal field names (e.g. `tenant_name`, `days_90_plus`, `property_id`); confirmed from the backend, but the exact file names seen by the user (`arrears.csv`, `collections.csv`, `occupancy.csv`, `tenant-register.csv`, `rent-roll.csv`, `deposits.csv`, `maintenance.csv`) come from the server header and were not verified in a browser.
- UNSURE: the exact layout/content of the report PDFs beyond their titles and column headings (rendered by `backend/app/reports/pdf.py`, which I did not read in full). PDF titles in the document itself are "Tenant arrears and ageing", "Rent collection", "Occupancy and vacancy", "Tenant register", "Rent roll", "Security deposits", "Executive summary", "Complaints and maintenance"; the PDF tenant register also has a "Vehicles" column that the on-screen table lacks.
- UNSURE: exact definitions behind some report figures (how "billed", "collected", "arrears" buckets and "deposit held" are computed) – taken from on-screen wording and router docstrings only; `backend/app/reports/service.py` was not read.
- UNSURE: the staff invitation email body says "You have been invited to join as {role}." where {role} is the internal value (`company_staff` or `company_admin`), per `backend/app/staff/router.py`; not verified against a real email. What the invited person sees on the accept page belongs to another slice.
- UNSURE: whether a user can lock themselves out by deactivating their own membership – the code shows no self-check (only the last-admin rule), but this was not exercised.
- UNSURE: how the late penalty amount is computed and posted (only the settings-side description and the backend comment "Percent of unpaid rent" were read; the billing job is in another slice).
- UNSURE: what "Pro-rated" vs "Full month" move-in charge does in detail (only the setting's labels are in this slice).
- UNSURE: the visual marking of unread Inbox rows (a CSS style on the invoice number; the exact appearance, e.g. bold or a dot, is in the stylesheet, not read).
- UNSURE: the logo oversize behaviour – from the code, a file over roughly 1 MB + 64 KB is refused by the upload-size guard with the generic "The file is too large. The limit is 5 MB." rather than the logo message; not verified in a browser.
- UNSURE: on the Import page the server also accepts a `.txt` file containing CSV text, but the file picker only offers .csv/.xlsx; treat as unsupported for the manual.
- UNSURE: the sidebar "Maintenance" badge only loads for users with `dashboard.view`; a user with `maintenance.view` but not `dashboard.view` would see no badge (inferred from the code, not exercised).


---

<!-- Sections 3 and 4: Tenant portal and Platform admin -->

Source: read in full from `frontend/src/layout/PortalShell.tsx`, `frontend/src/pages/portal/*`, `frontend/src/pages/platform/*`, `frontend/src/layout/BackOfficeShell.tsx`, `frontend/src/auth/{RequirePlatformAdmin,RequireAuth,home}`, `frontend/src/App.tsx`, `frontend/src/ui/{DataTable,StatusBadge,confirm,PdfPreviewModal,Money,StatCard,Copyright}`, `frontend/src/pages/auth/errors.ts`, and backend `app/portal/router.py`, `app/platform/{router,billing,invoice_pdf}.py`, `app/maintenance/{service,schemas}.py`, `app/signup/router.py`, `app/jobs/{runner,email_outbox}.py`, `app/reports/statement.py`. Nothing was run.

Conventions that apply to every page in this slice (from shared components):

- **Dates** print as `D MMM YYYY` (e.g. "16 Nov 2026"); months as `MMMM YYYY` (e.g. "November 2026"); date-times as `D MMM YYYY, HH:mm` (Nairobi time).
- **Money**: inside a table (desktop layout) figures print without the "KSh" prefix (e.g. `19,000.00`); elsewhere (cards, label/value pairs, phone stacked rows) as `KSh 19,000.00`. A balance in credit prints as `KSh 500.00 CR`.
- **Empty cell** is an em dash "—".
- **Tables** (shared `DataTable`): a leading "#" column numbers rows 1, 2, 3… continuing across pages; 10 rows per page; when there are more, a pager appears below with the text "Showing {first}–{last} of {total}". On phones each row becomes a stacked block of label: value pairs.
- **Download menu**: a paged table with rows shows, above the table, "{n} record" / "{n} records" on the left and a "Download" button on the right. Its menu is headed "All {n} record(s)" and offers "CSV", "Excel", "PDF". The file holds every row (not only the visible page) and omits action-button columns. CSV downloads directly, named `{table-title-slug}-{YYYY-MM-DD}.csv`; Excel downloads an .xlsx; PDF opens in the PDF preview window. No table in this slice has a built-in search; where search exists it is a separate box in the card header (noted per page).
- **Confirmation dialog** (shared `confirmAction`): title = the question; body = the given message, or by default "Nothing is saved until you confirm."; buttons: the action's own label and "Cancel". Nothing is sent until confirmed.
- **Success / failure messages** are toast notifications with a message only (no title): green/teal for success, red for errors. Unknown errors read "Something went wrong. Please try again."
- **PDF preview window** (shared `PdfPreviewModal`): large modal titled with the document name; buttons "Open in new tab" and "Download PDF" (icon-only on phones, with the same tooltips), and a close button. On failure: alert titled "Could not load the file" with the error text and a "Try again" button.
- Footer of every page: "© Double KG Technologies LTD".

---

## 3. Tenant portal

### 3.0 Who gets the portal and how they arrive

- Routes `/portal`, `/portal/invoices`, `/portal/payments`, `/portal/water`, `/portal/requests`.
- Access requires being signed in, with an active company whose membership includes the **tenant** role. A user whose only role in the active company is tenant lands on `/portal` after sign-in and is sent to `/portal` if they try a back-office page. A user without the tenant role who opens a portal URL is sent to `/dashboard`.
- If the active company is **pending**, the user is sent to `/pending`; if it is not active (suspended), to `/suspended` (page title "Access suspended", text "This company's TenMS access is suspended. Contact TenMS support.", button "Sign out"). This applies to tenants too.
- The backend additionally requires a tenant record linked to the signed-in user in that company; otherwise every portal request fails with `tenant_not_linked` ("Your tenant account is not linked yet. Ask your property manager to invite you again.").
- The portal is **read-only except for reporting an issue** (backend module docstring). There is **no online payment / "pay now" / STK push** anywhere in the code; tenants are shown the PayBill and account number and pay from their own M-Pesa menu.
- Tenants never see **draft** or **void** invoices; only invoices with status "Open" or "Closed". Only **matched** payments are shown (unmatched and reversed ones never appear).

### 3.1 Portal frame (header, navigation, account menu)

- **Top left**: the property-management company's logo if it uploaded one; otherwise the TenMS mark followed by the company name (falls back to "TenMS" when there is no active company). It links to `/portal`.
- **Navigation** (top bar on desktop/tablet; a tab bar with icons at the bottom of the screen on phones), in order: "Overview" (`/portal`), "Invoices" (`/portal/invoices`), "Payments" (`/portal/payments`), "Water" (`/portal/water`), "Requests" (`/portal/requests`).
- **Requests badge**: a small number on "Requests" = the count of the tenant's requests that the office logged or changed since the tenant last opened the Requests page (screen-reader text: ", {n} with an update from the office"). Opening the Requests page clears it.
- **Top right**: a light/dark colour scheme toggle (aria-label "Toggle color scheme") and the user pill (the user's full name, or email if no name; aria-label "Account menu").
- **Account menu** items, in order:
  - the user's email (label, not clickable);
  - only when the user belongs to more than one company: heading "Switch company", then one item per company by name (the current one has a tick). Picking another company switches to it and goes to that company's home (portal if tenant-only there, otherwise the dashboard);
  - "Back office" (only when the user also holds a staff/admin role in the active company) → `/dashboard`;
  - "Platform" (only for a platform admin) → `/platform`;
  - "Log out" → signs out and goes to `/login`.
- **Footer**: "TenMS" wordmark and "© Double KG Technologies LTD".
- A back-office user who also holds the tenant role reaches the portal from the back-office user menu item "My tenancy".

### 3.2 Overview (`/portal`, nav "Overview")

- **Page title**: "Welcome, {first name}" (first word of the tenant's full name). No subtitle.
- **Header action**: button "Statement (PDF)" — shown only when the tenant has at least one active tenancy. Opens the PDF preview window titled "Statement of account". See 3.3.
- **Load failure**: title "Welcome" and red alert "Could not load your tenancy. Check your connection and try again."

**Three summary cards**

| Card label | Value | Hint text |
|---|---|---|
| "Balance" | total balance across all the tenant's tenancies (credit shown as `KSh x CR`) | owed: "Pay by M-Pesa to the PayBill and account number below"; in credit: "In credit: it comes off your next invoice"; zero: "Nothing owed right now" |
| "Open invoices" | number of open invoices | "Next due {date}" or, when the earliest due date among invoices with a balance is before today, "Overdue since {date}"; when none: "Nothing waiting to be paid" |
| "Tenancies" | number of active tenancies | when there are ended ones too: "{n} ended tenancy too" / "{n} ended tenancies too"; otherwise "Active" or, with none, "None active" |

**Tenancy card(s)** — one card per tenancy (active first, then newest first). Card title "{unit label}, {property name}", with a status badge ("Active" or "Ended"). Label: value pairs in order:

- "Property", "Unit", "Monthly rent", "Since" (start date), "Ended" (only if the tenancy has an end date), "Balance" (that tenancy's balance), "M-Pesa PayBill" (with a copy button; "—" if the company has not set one), "Account number" (with a copy button).
- Text under the pairs:
  - with a PayBill: "In M-Pesa, choose Lipa na M-Pesa, PayBill, enter {paybill} as the business number and {account number} as the account number."
  - without: "{Company name} has not set a PayBill number yet. Ask them how to pay, and quote account {account number}."
- Copy buttons: tooltip "Copy PayBill number" / "Copy account number"; after copying the tooltip reads "Copied" for 2 seconds. If the browser cannot copy, the text "Press and hold to copy" appears under the value.
- When the tenant has **no tenancy at all**: a card titled "Your tenancy" with empty state "No tenancy yet" — "{Company name} has not linked a unit to your account yet. Your rent, PayBill and account number appear here once they do."

**Company card** — title = the company's name, description "Your property manager." Pairs: "Phone" (tap-to-call link, or "—"), "Email" (mailto link, or "—"), and "Electricity tokens" (the company's token PayBill number with a copy button, tooltip "Copy token PayBill number") only when the company has set one.

**"Open invoices" card** — header link "All invoices" (→ `/portal/invoices`). Table columns: "#", "Invoice" (the invoice number; a link that opens the invoice detail window on the Invoices page), "Month", "Due" (or "—"), "Balance due". Download menu available. Empty state: "No open invoices" — "When {Company name} issues your next invoice, it appears here."

**"Recent payments" card** — header link "All payments" (→ `/portal/payments`). Shows the latest 5 matched payments. Columns: "#", "Paid" (date), "Reference" (the payment reference, or the payment method — "M-Pesa", "Bank", "Cash", "Other" — when there is no reference), "For month" (month of the invoice the payment was applied to, or "—"), "Amount". Download menu available. Empty state: "No payments yet" — "Payments to your account number appear here once they are matched to your tenancy."

**"Your details" card** — description "Wrong or out of date? Ask {Company name} to correct it." Read-only pairs: "Name" (title + full name), "Email", "Phone", "ID number", "Emergency contact" (name · phone). Missing values show "—". The tenant cannot edit any of these.

### 3.3 Statement of account PDF (button "Statement (PDF)" on Overview)

- Opens in the PDF preview window (title "Statement of account"); downloading is done from that window ("Download PDF" / "Open in new tab").
- Content (backend `reports/statement.py`): report title "Statement of account" under the company name; detail items "Tenant", "Account", "Property", "Unit", "Period", "Opening balance", "Closing balance", "Status"; table columns "Date", "Description", "Debit", "Credit", "Balance"; first row "Opening balance", totals row "Closing balance".
- It covers **one tenancy only**: the tenant's active tenancy, otherwise the most recent one. The portal offers no date range (the whole ledger is included, period ends "today") and no way to choose a different tenancy.
- File name served: `statement-{account number}.pdf` (UNSURE on exact final form; built by `pdf_response`, not read).

### 3.4 Invoices (`/portal/invoices`, nav "Invoices")

- **Page title**: "Invoices".
- **Load failure**: red alert "Could not load your invoices."

**Three summary cards**

| Card label | Value | Hint |
|---|---|---|
| "Total invoiced" | sum of new charges on the listed invoices | "New charges on {n} invoice(s)" |
| "Total paid" | sum of the tenant's matched payments | "Payments matched to your invoices" |
| "Outstanding" | the tenant's balance across all tenancies | "Your balance today" |

**"Your invoices" card**

- **Search box** (shown only when there is at least one invoice): placeholder "Invoice no., month, unit". Filters as you type on invoice number, property name, unit label, account number, month text and status.
- **Table columns** (in order): "#", "Invoice" (number; link opening the detail window), "Month" (e.g. "November 2026"; for non-monthly invoices followed by " · Move-in" or " · Final"), "Status" (badge "Open" or "Closed"), "Rent", "Water", "Internet", "Service", "Total", "Paid", "Balance due", and an unlabelled documents column. "Rent", "Water", "Internet", "Service" are hidden on phones. Charges in other categories have no column of their own (they are included in "Total").
- **Documents column buttons**: "Preview" (opens the invoice PDF, window title "Invoice {number}") and, only when the invoice is paid in full (something paid and nothing left to pay), "Receipt" (window title "Receipt for {number}").
- Newest month first. Download menu available.
- **Empty states**: no invoices: "No invoices yet" — "Your invoices appear here as soon as your property manager issues them."; search finds nothing: "No invoices match" — "Nothing matches “{search text}”. Try an invoice number or a month."

### 3.5 Invoice detail window (opened from an invoice number link; URL `/portal/invoices?invoice={id}`)

- Modal title "Invoice {number}" ("Invoice" while loading). Full screen on phones. Not found / not visible: red alert "This invoice could not be found."
- **Pairs**: "Status" (badge), "Month", "Unit" ("{unit}, {property}"), "Billed on" (or "—"), "Due on" (or "—").
- **"Charges"** section: table columns "#", "Charge" (description), "Category" ("Rent", "Water", "Power", "Internet", "Service charge", "Garbage", "Deposit", "Damages", "Other"), "Quantity" (shown as "{quantity} × KSh {rate}"; for water "{quantity} m³ × KSh {rate}"; "—" when there is no quantity/rate), "Amount". If there are no lines: "No new charges on this invoice."
- **Summary** under the charges, in order: "Balance B/F", "New charges", "Total", "Paid", "Balance due".
- **"Payments"** section (only when the invoice has matched payments): columns "#", "Paid" (date), "Reference" (or the method label), "Amount".
- **"How to pay"** section: "M-Pesa PayBill" (copy button, or "—"), "Account number" (copy button), and "Electricity tokens" (only when the company has a token PayBill).
- **Buttons**: "Close"; "Receipt" (only when paid in full); "View PDF" (opens the invoice PDF).
- The charges and payments tables in this window have no Download menu and no pager.

### 3.6 Payments (`/portal/payments`, nav "Payments")

- **Page title**: "Payments".
- **Load failure**: red alert "Could not load your payments."
- **Summary cards**: "Total paid" (hint "Matched to your tenancy"); "Payments" (count; hint "{n} payment(s) received" or "None received yet").
- **"Your payments" card**, description: "A payment shows here once it is matched to your account number. Paid but not listed? Check the account number you used."
- **Search box** (only when there is at least one payment): placeholder "Reference, month, invoice". Matches reference, property, unit, invoice number, month, payment date and amount.
- **Table columns**: "#", "Date", "Amount", "Property" ("{unit}, {property}"), "For month" (or "—"), "Reference" (or the method label when there is no reference), "Invoice" (the invoice number as a link that opens that invoice's detail window; "—" when the payment is not tied to a visible invoice). Newest first. Download menu available.
- **Empty states**: none: "No payments yet" — "Pay by M-Pesa to your PayBill and account number (see Overview). The payment appears here once it is matched."; search finds nothing: "No payments match" — "Nothing matches “{search text}”. Try an M-Pesa reference or a month."
- There is no action on this page: a tenant cannot record, upload proof of, or dispute a payment here. There is no per-payment receipt; receipts are per paid invoice (3.4/3.5).

### 3.7 Water (`/portal/water`, nav "Water")

- **Page title**: "Water".
- **Load failure**: red alert "Could not load your water readings."
- **Summary card**: "Total consumption" — "{x} m³"; hint "Across {n} reading(s)" or "No readings yet".
- **One card per tenancy**. Card title: "Water use" when the tenant has one tenancy; "Water: {unit}, {property}" when there are several. Description: "{x} m³ over {n} billed reading(s)" plus ", until {end date}" for an ended tenancy, ending with a full stop.
  - **Trend chart** of water used per reading (area chart, series "Used", values in m³). With fewer than two readings that have a usage figure it is replaced by the text "The trend appears once there are two billed readings."
  - **Readings table**, newest first: "#", "Date", "Meter reading" ("{value} m³"), "Used" ("{x} m³"; "—" for the first reading, which has nothing earlier to compare with). Download menu available.
  - No readings for the tenancy: "No meter readings yet" — "Readings appear here once your property manager records them, usually before each billing day."
- Tenant with no tenancy: a "Water use" card with "No meter readings yet" — "Readings appear here once you have a tenancy and your property manager records your meter."
- **Rules (backend)**: readings shown run from the tenancy's opening reading to its end date. "Used" is the difference from the previous reading. Totals count only positive usage (a lower reading is treated as a replaced meter, not negative use). The page is view-only; a tenant cannot submit a reading.

### 3.8 Requests (`/portal/requests`, nav "Requests")

- **Page title**: "Requests". **Header button**: "Report an issue".
- **"Your requests" card**. Table columns: "#", "Issue" (the title; a dot marks a row with a new update from the office), "Details" (description, clipped to two lines), "Kind" ("{Maintenance|Complaint} · {category}"), "Reported" (date), "Status" (badge), "Update" (the office's note; "No update yet" when there is none; this column is hidden on phones). Newest first. Download menu available.
- **Statuses the tenant sees**: "Open", "In progress", "Resolved", "Closed". Only office staff change status and write the update note.
- **Which requests are listed**: those attached to the tenant's own tenancies — the ones the tenant reported, and ones the office logged against the tenant's unit while the tenancy was active (those arrive flagged as a new update).
- **Empty state**: "No requests yet" — "Something broken or a complaint? Report an issue and your property manager will follow it up." **Load failure**: "Could not load your requests."
- **Not available to the tenant** (no such control or endpoint exists): editing, cancelling/withdrawing or deleting a request, adding a comment or reply, attaching a photo, choosing a priority (portal requests are always created with priority normal, and priority is not shown in the portal), choosing which unit the request is for.

### 3.9 "Report an issue" window

- Modal title: "Report an issue" (full screen on phones).
- **Fields**:
  - Kind — a two-way switch: "Maintenance" (default) / "Complaint".
  - "Category" (required; default "Plumbing"): "Plumbing", "Electrical", "Water", "Internet", "Security", "Cleaning", "Structural", "Noise", "Other".
  - "Title" (required; max 120 characters; placeholder "Bathroom tap leaking").
  - "What is wrong?" (required; max 4000 characters; placeholder "Where it is, since when, anything that helps").
- **Buttons**: "Cancel", "Send".
- **Validation messages**: "Give the issue a short title"; "Keep the title to 120 characters"; "Describe the issue"; "Keep the description to 4000 characters".
- **Confirmation** after pressing "Send": title "Send this report to your property manager?", body "Nothing is saved until you confirm.", buttons "Send report" / "Cancel".
- **On success**: toast "Issue reported. Your property manager has been told."; the window closes and the request appears in the list with status "Open".
- **Refusal**: a tenant with no active tenancy gets "You have no active tenancy to report an issue against. Contact your property manager."
- **Rule**: the request is filed against the unit of the tenant's active tenancy. With more than one active tenancy the first one in the portal's order is used (the most recently started); the form offers no choice.
- Note on "has been told": the code creates the request for the office to see in its Maintenance list; no email to the office is sent by this action (none in `portal/router.py` or `maintenance/service.create`).

### 3.10 A tenant with several tenancies or several companies

- **Several tenancies in one company**: Overview shows one tenancy card each (active first), each with its own balance and account number; the "Balance" card and "Outstanding" are the sum across all of them; Invoices and Payments list everything together (Payments has a "Property" column; Invoices search matches unit/property); Water shows one card per tenancy; the statement PDF covers only the active (else most recent) tenancy; a new request goes against the first active tenancy.
- **Several companies** (e.g. renting from two managers that both use TenMS): the account menu shows "Switch company"; the portal always shows one company at a time.

---

## 4. Platform admin (TenMS owner)

### 4.0 Who this is and how they get there

- The platform area is for users flagged as platform admin (`is_platform_admin`). The frontend routes `/platform`, `/platform/companies`, `/platform/billing` redirect a signed-out visitor to `/login` and a non-platform-admin to `/properties`. The backend refuses every platform call from anyone else with `forbidden` ("You do not have permission to do that.").
- **Landing page**: a platform admin with no company of their own lands on `/platform`. A platform admin who also belongs to a company lands on that company's home and finds the platform pages in the side rail.
- **Navigation**: the back-office side rail shows a group headed "Platform" with, in order: "Platform overview" (`/platform`), "Companies" (`/platform/companies`), "Billing" (`/platform/billing`). A platform admin without an active company sees only this group (no operations or "Settings" items). From the tenant portal a platform admin has the account-menu item "Platform".
- **Top bar** (shared back-office shell): clock, "Quick search…" button, colour scheme toggle, user pill; user menu: the email, "My tenancy" (only if they hold a tenant role in the active company), "Log out".
- **Who the platform owner is, as printed**: the footer of every page reads "© Double KG Technologies LTD". The platform invoice/receipt PDF and the closing line of the invoice email print the configured owner name, default "Double KG Technologies LTD" (setting `platform_owner_name`).

### 4.1 Company statuses (what each means)

| Status (badge) | Meaning in code |
|---|---|
| "Pending" | Set when a company signs up. Its users are sent to the "Awaiting approval" page ("Your company has been registered and is waiting for approval. We will email you as soon as it is active.") and every company request is refused (`company_pending`: "This company is still waiting for approval."). Not billed. |
| "Active" | Approved (or reactivated). Normal access. Billed monthly when billing is on for it. |
| "Suspended" | Its users (staff and tenants) are sent to the "Access suspended" page ("This company's TenMS access is suspended. Contact TenMS support.") and every company request is refused (`company_suspended`: "This company's access is suspended. Contact TenMS support."). Not billed while suspended. Data is not deleted (the action only changes the status). |

Allowed moves only: Pending → Active ("Approve"), Active → Suspended ("Suspend"), Suspended → Active ("Reactivate"). There is no reject or delete action for a company.

### 4.2 Companies (`/platform/companies`, rail "Companies"; also the "Manage companies" button and the "Review" link on the platform overview)

- **Page title**: "Companies".
- **Tabs**: "Pending" (opens first), "Active", "Suspended". Each lists the companies in that status, most recently signed up first.
- **Table columns**: "#", "Company", "Admin" (email of the company's first admin, or "—"), "Phone" (or "—"), "Signed up" (date), and an unlabelled actions column. Download menu available (table titles "Pending companies", "Active companies", "Suspended companies").
- **Row action** (one button per row, depends on the tab):

| Tab | Button | Confirmation title | Confirm button | Success toast |
|---|---|---|---|---|
| "Pending" | "Approve" | "Approve {company name}?" | "Approve" | "Company approved" |
| "Active" | "Suspend" | "Suspend {company name}?" | "Suspend" | "Company suspended" |
| "Suspended" | "Reactivate" | "Reactivate {company name}?" | "Reactivate" | "Company reactivated" |

  Confirmation body in all three: "Nothing is saved until you confirm."; other button "Cancel". After the action the company leaves the current tab's list.
- **Empty states**: "No pending companies" / "No active companies" / "No suspended companies". Load failure: "Could not load companies" — "Refresh the page to try again."
- **Refusal**: if the company is no longer in the expected status (e.g. someone else already acted): "That company is no longer in the expected state. Refresh and try again." Unknown company: "That record could not be found."
- **What approval does**: sets the company to Active, records the approval time, and emails every active admin of the company. Subject: "{Company name} is approved on TenMS". Body:

  ```
  Hello {Company name},

  Your registration of {Company name} on TenMS has been approved. Your account is now active.

  Sign in here: {site address}/login

  Start by adding your properties and their units, then enrol your tenants.
  ```
- **Suspending and reactivating send no email** (no email code on those paths).
- There is no company detail page, no search box and no edit of company details in the platform area.

### 4.3 Platform overview (`/platform`, rail "Platform overview")

- **Page title**: "Platform overview". **Header button**: "Manage companies" (→ `/platform/companies`).
- **Load failure**: "Could not load the platform dashboard" — "Refresh the page to try again."

**Eight cards**

| Card label | Value | Hint |
|---|---|---|
| "Companies enrolled" | all companies, any status | "{n} active · {n} suspended · {n} new this month" |
| "Awaiting approval" | pending companies | "Sign-ups waiting for you" with a "Review" link (→ Companies) when above zero; otherwise "Nothing waiting" |
| "Units managed" | active units in active properties, all companies; with a progress bar | "{occupied} let ({percent}%) in {n} properties" |
| "Collected this month" | matched payments dated in the current month (Nairobi), all companies | "{n} payments across all companies" |
| "Active tenancies" | count | "{n} tenants with portal access" |
| "Staff users" | active admin and staff memberships | "Company admins and staff" |
| "Open maintenance" | requests that are open or in progress | "Open or in progress, all companies" |
| "Properties" | active properties | "Active properties, all companies" |

**"Sign-ups" card** — description "New companies per month, last 12 months." A bar chart (series "Sign-ups", month labels are the first three letters of the month) and the line "{n} sign-ups in the last 12 months."

**"Waiting for approval" card** — description "Oldest first." Lists at most 5 pending companies: "Company", "Admin", "Signed up". Empty: "No sign-ups waiting". View only (no approve button here; no Download menu); approve from the Companies page.

**"Companies" card** — description "Usage per company, most units first." Every company of any status. Columns: "#", "Company", "Status" (badge "Pending" / "Active" / "Suspended"), "Admin" (hidden on phones), "Properties", "Units let" ("{occupied} / {units}"), "Staff", "Collected this month", "Signed up", "Last activity" (date and time of the company's latest audit-log entry, or "—"; hidden on phones). Download menu available. Empty: "No companies yet". Rows are not clickable.

### 4.4 Billing (`/platform/billing`, rail "Billing")

- **Page title**: "Billing". **Description**: "What each company pays for TenMS. Invoices go out by email, with the PDF attached, on each company's invoice day."
- **Tabs**: "Charges" (default) and "Invoices" (URL `/platform/billing?tab=invoices`).
- **Header button** (on both tabs): "Send due invoices".
  - Confirmation: title "Send the invoices that are due?", body "Every active company whose invoice day has come this month, and that has no invoice yet, gets one by email and in its inbox.", buttons "Send invoices" / "Cancel".
  - Result toast: "{n} invoice sent" / "{n} invoices sent", or "No invoices are due today".

**Billing rules (backend `platform/billing.py`)**

- **What is charged**: every month, the company's number of active units (in active properties, let or vacant) × one rate per unit. The rate is that of the band the unit count falls in, and that single rate applies to every unit: 1 to 10 units, 11 to 20 units, 21 units and above. Plus a one-off **onboarding fee** on the company's first invoice only.
- **Default charges** (a company with no charges of its own): onboarding fee KSh 5,000; KSh 500 per unit (1 to 10 units); KSh 400 per unit (11 to 20); KSh 300 per unit (21 and above); invoice day 10; monthly invoice on.
- **When invoices are raised**: automatically (an hourly background job) and by "Send due invoices". A company gets this month's invoice when: it is Active; its "Send this company a monthly invoice" switch is on; today's day of the month is on or after its invoice day; and it has no non-void invoice for this month yet. If the total would be zero (no units and no onboarding fee due) no invoice is raised.
- **Invoice facts**: number "TMS" + five digits (e.g. `TMS00012`); billing period = the current month; the unit count and rate are fixed at the moment it is raised; due date = 7 days after the invoice date.
- **Delivery**: emailed to every active admin of the company with the PDF attached, and shown in the company admin's "Inbox" in the app. Email subject: "TenMS invoice {number} for {Month YYYY}".
- **Statuses**: "Unpaid" (sent, not yet paid), "Paid", "Void" (shown struck through). Only the platform admin marks an invoice paid or voids it; only an Unpaid invoice can be marked paid or voided. There is no action to undo a payment or a void, to edit an invoice, to resend its email, or to create an invoice by hand for a chosen company or month.
- A voided invoice disappears from the company's inbox.

### 4.5 Billing → "Charges" tab

- **Cards**: "Monthly subscriptions" (sum of the "Monthly" figure of the companies billed; hint "Across the companies billed"); "Companies billed" (active companies with monthly invoicing on; hint "{n} with their own charges"); "Units billed" (hint "Active units, let or vacant").
- **Table** (every company, any status, by name). Columns: "#", "Company", "Status" (company status badge), "Units", "Rate per unit" (the band rate at the current unit count; "—" when the company has no units), "Monthly" (units × rate), "Onboarding" (the onboarding fee set), "Invoice day" (as "10th", or "Off" when monthly invoicing is switched off), "Unpaid" (total of the company's unpaid invoices, or "—"), and an unlabelled actions column with the button "Edit charges". Download menu available (title "Company charges").
- Empty: "No companies yet". Load failure: "Could not load billing" — "Refresh the page to try again."

### 4.6 "Charges for {company name}" window (button "Edit charges")

- **Fields** (pre-filled with the company's current or default figures):
  - "Onboarding fee" — description "Charged once, on the first invoice", or "Already billed on the first invoice" once the company has an invoice (money, KSh, not negative).
  - "Invoice day" — description "Day of the month the invoice is sent"; whole number 1 to 28.
  - "1 to 10 units", "11 to 20 units", "21 units and above" — each with description "Per unit per month" (money, KSh, not negative).
  - Explanatory text: "One rate applies to every unit: the rate of the band the company's unit count falls in. {Company name} has {n} unit(s) now."
  - Switch: "Send this company a monthly invoice".
- **Buttons**: "Cancel", "Save charges".
- **Validation**: "Choose a day from 1 to 28". A blank money field is saved as 0. Backend limit per money field: 0 to 9,999,999.99.
- **Confirmation**: title "Save charges for {company name}?", body "They apply from the next invoice.", buttons "Save charges" / "Cancel".
- **Success toast**: "Charges for {company name} saved". Invoices already raised are not changed.

### 4.7 Billing → "Invoices" tab

- **Cards**: "Unpaid" (total of unpaid invoices; hint "{n} invoice(s), {n} overdue" or "Nothing outstanding"; overdue = due date before today); "Invoiced for {Month YYYY}" (non-void invoices for the current month; hint "{n} invoice(s)"); "Paid for {Month YYYY}" (hint "{paid} of {n} invoice(s)").
- **Table** (every invoice ever raised, newest first). Columns: "#", "Invoice" (number), "Company", "Month", "Units", "Rate", "Onboarding" (or "—"), "Total", "Status" ("Unpaid" / "Paid" / "Void"), "Sent" (invoice date), "Due", "Paid" (date paid, or "—"), "Opened" ("Yes" once a company admin has opened it in their inbox, otherwise "No"), and an unlabelled actions column. Download menu available (title "Platform invoices").
- **Row buttons**:
  - "View invoice" — always; opens the invoice PDF (window title "Invoice {number}", file `Invoice-{number}.pdf`).
  - "Receipt" — only for a Paid invoice; opens the receipt PDF (window title "Receipt for {number}", file `Receipt-{number}.pdf`).
  - "View email" — always; see 4.10.
  - "Mark paid" and "Void" — only for an Unpaid invoice.
- Empty: "No invoices yet" — "They are sent on each company's invoice day." Load failure: "Could not load invoices" — "Refresh the page to try again."

### 4.8 "Mark {number} paid" window (button "Mark paid")

- Text: "{Company name} paid {amount} for {Month YYYY}."
- **Fields**: "Date paid" (required; defaults to today; cannot be a future date); "Paid by" (options "M-Pesa" (default), "Bank transfer", "Cheque", "Cash"); "Reference" (optional; placeholder "M-Pesa code or bank reference"; max 80 characters).
- **Buttons**: "Cancel", "Mark paid". Validation: "Choose the date it was paid".
- **Confirmation**: title "Mark {number} paid?", body "{Company name}, KSh {total}.", buttons "Mark paid" / "Cancel".
- **Success toast**: "{number} marked paid". The invoice becomes "Paid" (always for its full total; there is no part payment) and gains a "Receipt" button.
- **Refusals**: future date: "The payment date cannot be in the future."; invoice no longer Unpaid: "That company is no longer in the expected state. Refresh and try again." (this generic wording is what the code shows for the `invalid_status` code here too).

### 4.9 "Void {number}" window (button "Void")

- Text: "The invoice leaves {Company name}'s inbox. A new one for {Month YYYY} is sent the next time invoices are generated."
- **Field**: "Reason" (required; max 300 characters). Validation: "Say why the invoice is being voided".
- **Buttons**: "Cancel", "Void invoice" (red).
- **Confirmation**: title "Void {number}?", body "Nothing is saved until you confirm.", buttons "Void invoice" (red) / "Cancel".
- **Success toast**: "{number} voided".
- **Refusal**: invoice already paid or void: "That company is no longer in the expected state. Refresh and try again."
- Code note: a replacement is only ever raised for the **current** month (the billing run always bills the month of today's date), and only if the company is still due under the rules in 4.4. Also, if every earlier invoice of the company is void, the replacement counts as the first invoice and carries the onboarding fee again.

### 4.10 "Email for invoice {number}" window (button "View email")

- Shows "Subject" and the subject line, then the email text, then two buttons: "Invoice-{number}.pdf" (paperclip icon; opens the invoice PDF preview and closes this window) and "Close".
- It is view-only (no resend). The text is rebuilt from the invoice's figures. Template:

  ```
  Subject: TenMS invoice {number} for {Month YYYY}

  Hello {Company name},

  Your TenMS invoice {number} for {Month YYYY} is ready.

  Subscription: {units} units x KSh {rate} = KSh {subscription}      (only when there is a subscription amount)
  Onboarding fee (one-off): KSh {fee}                                (only on the first invoice)
  Total due: KSh {total}
  Due by: {D Month YYYY}

  The invoice is attached as a PDF.
  You can also read it in TenMS: {site address}/inbox

  {platform owner name, default "Double KG Technologies LTD"}
  ```

### 4.11 Platform invoice and receipt PDF (what is printed)

- One A4 page. Heading: the owner's logo (when the logo file is present) and name (default "Double KG Technologies LTD"), the line "TenMS property management software", optional owner detail lines (configured; empty by default), and the document word "INVOICE" or "RECEIPT" with a status word "UNPAID", "PAID" or "VOID".
- Left block "BILLED TO" (receipt: "RECEIVED FROM"): company name, email, phone.
- Right block, invoice: "Invoice number", "Invoice date", "Due date", "Billing period", and "Date paid" once paid. Receipt: "Receipt number" (`RCT-{invoice number}`), "For invoice", "Date paid", "Billing period".
- Charges table headings: "DESCRIPTION", "UNITS", "RATE (KSH)", "AMOUNT (KSH)". Lines: "TenMS subscription for {Month YYYY}" with the note "Charged per active unit, per month"; and, on the first invoice, "Onboarding fee" with the note "One-off, on the first invoice".
- "Subtotal", then "TOTAL DUE (KSH)" (unpaid or void) / "TOTAL PAID (KSH)" (paid invoice) / "TOTAL RECEIVED (KSH)" (receipt); then "AMOUNT IN WORDS" (e.g. "Kenya Shillings ten thousand six hundred only").
- Bottom section: unpaid: "PAYMENT TERMS" — "Payment is due on or before {date}." and "Please quote invoice number {number} with your payment.", plus configured payment instructions if any (none by default); paid: "PAYMENT RECEIVED" — "Received on {date} by {method}, reference {reference}. Thank you." (method and reference parts only when recorded); void: "VOID" — "This invoice has been cancelled and is not payable."
- Footer: "{Owner name}. This is a computer-generated invoice and requires no signature." (or "…receipt…") and "Generated {D Mon YYYY, HH:MM}".

---

### Error messages seen in this slice

| Code | User-facing text | Where it can occur |
|---|---|---|
| (unknown / no code) | "Something went wrong. Please try again." | any action |
| `forbidden` | "You do not have permission to do that." | portal without the tenant role; platform pages without platform admin |
| `tenant_not_linked` | "Your tenant account is not linked yet. Ask your property manager to invite you again." | any portal request when no tenant record is linked to the user |
| `no_active_tenancy` | "You have no active tenancy to report an issue against. Contact your property manager." | "Report an issue" |
| `invoice_not_paid` | "A receipt is available once the invoice is paid in full." | receipt PDF (tenant or platform) requested for an unpaid invoice |
| `not_found` | "That record could not be found." | invoice PDF/receipt, company action, platform invoice action |
| `invalid_status` | "That company is no longer in the expected state. Refresh and try again." | Approve / Suspend / Reactivate; also "Mark paid" and "Void" on an invoice that is no longer Unpaid |
| `paid_at_in_future` | "The payment date cannot be in the future." | "Mark paid" |
| `validation_error` | "Please check the details you entered." | server-side rejection of a form (e.g. charges out of range) — UNSURE that this is the code returned for schema validation failures; the handler was not read |
| `company_pending` | "This company is still waiting for approval." | any company request while the company is Pending |
| `company_suspended` | "This company's access is suspended. Contact TenMS support." | any company request while the company is Suspended |
| `no_company` | "You don't have access to any company. Ask your company admin to invite you." | a user with no active company (see UNSURE on platform Excel/PDF downloads) |
| `not_a_member` | "You are not a member of that company." | switching to a company the user does not belong to |
| `not_authenticated` / `invalid_token` | "Please sign in to continue." / "Your session has expired. Please sign in again." | expired session |
| `no_tenancy` | no specific message → "Something went wrong. Please try again." | statement PDF when the tenant has no tenancy (the button is hidden unless there is an active tenancy, so normally unreachable) |

In-page (not code-mapped) messages: "Could not load your tenancy. Check your connection and try again."; "Could not load your invoices."; "This invoice could not be found."; "Could not load your payments."; "Could not load your water readings."; "Could not load your requests."; "Could not load companies"; "Could not load the platform dashboard"; "Could not load billing"; "Could not load invoices" (the last four with "Refresh the page to try again."); PDF window: "Could not load the file" + "Try again".

### Glossary candidates

- **Portal** — the tenant's own area of TenMS (`/portal`): Overview, Invoices, Payments, Water, Requests.
- **Tenancy** — one tenant's stay in one unit; has a status "Active" or "Ended", a monthly rent, a start date and its own account number and balance.
- **Account number** — the number the tenant enters as the M-Pesa account when paying; payments are matched to the tenancy by it.
- **M-Pesa PayBill** — the company's PayBill (business) number shown to the tenant for paying rent.
- **Electricity tokens** — a separate PayBill number the company may set for buying electricity tokens; shown only when set.
- **Balance** — what the tenant owes across their tenancies; a negative balance is credit, shown as "KSh x CR" and described as "In credit: it comes off your next invoice".
- **Balance B/F** — balance brought forward onto an invoice from before it.
- **New charges** — the charges added by this invoice (excluding the balance brought forward).
- **Balance due** — what remains to pay on an invoice (total less payments).
- **Open / Closed (invoice)** — the two invoice statuses a tenant can see; drafts and voided invoices are hidden. (Exact rule for when an invoice becomes Closed is in the back-office billing code, outside this slice.)
- **Receipt** — a PDF available for an invoice once it is paid in full (payments received and nothing left to pay). Receipt number is "RCT-" + the invoice number.
- **Statement of account** — PDF ledger for one tenancy: opening balance, debits, credits, running and closing balance.
- **Matched (payment)** — a payment that has been tied to the tenant's tenancy; only matched payments appear in the portal.
- **For month** — the month of the invoice a payment was applied to.
- **Meter reading / Used** — the water meter value on a date, and the difference from the previous reading, in m³.
- **Billed reading** — a reading that has a usage figure (every reading except the first).
- **Request** — a maintenance issue or complaint; kinds "Maintenance" and "Complaint"; statuses "Open", "In progress", "Resolved", "Closed".
- **Update (on a request)** — the note the office writes on the request; "No update yet" until then.
- **Platform** — the TenMS owner's area: "Platform overview", "Companies", "Billing".
- **Pending / Active / Suspended (company)** — waiting for approval / approved and usable / access blocked for all its users.
- **Approve / Suspend / Reactivate** — the three company actions.
- **Charges** — what TenMS charges a company: onboarding fee, three per-unit monthly rates by band, invoice day, and whether a monthly invoice is sent.
- **Onboarding fee** — one-off amount on a company's first TenMS invoice.
- **Rate per unit / band** — the monthly price per active unit; the band (1 to 10, 11 to 20, 21 and above) of the company's unit count sets one rate for all its units.
- **Invoice day** — day of the month (1 to 28) from which a company's monthly TenMS invoice is sent; "Off" when monthly invoicing is switched off.
- **Units billed** — active units in active properties, let or vacant.
- **Unpaid / Paid / Void (TenMS invoice)** — sent and awaiting payment / marked paid by the platform admin / cancelled.
- **Opened** — whether a company admin has opened the TenMS invoice in their Inbox.
- **Units let** — occupied units out of all active units ("{occupied} / {units}").

### UNSURE items

1. **Platform admin with no company: Excel and PDF table downloads.** The shared Download menu's "Excel" and "PDF" options call `/api/exports/table`, which requires an active company membership. For a platform admin who belongs to no company this would be refused (`no_company`: "You don't have access to any company. Ask your company admin to invite you."); "CSV" is built in the browser and would work. Inferred from code, not run. For a platform admin who also has an active company, the PDF export would be headed with that company's name.
2. **"Your property manager has been told."** No email or other notification to the office was found on the portal report path; the request simply appears in the office's Maintenance list (and its open-requests nav badge). Whether another mechanism notifies staff was not found in the files of this slice.
3. **Tenant invoice PDF and receipt PDF contents** (`backend/app/billing/pdf.py`) and the exact served file names were not read in full (back-office invoice slice). Only confirmed: invoice file is `{invoice number}.pdf`, receipt file is `RCT-{invoice number}.pdf`; statement is `statement-{account number}` with the extension added by a helper not read.
4. **When a tenant invoice turns "Closed"** — defined in the billing service, outside this slice.
5. **"Quick search…" for a platform admin**: the platform pages are passed to quick search as destinations, but `QuickSearch.tsx` was not read, so what else it offers a company-less platform admin is unknown.
6. **`validation_error`** as the code returned for server-side schema rejections (e.g. a charge above 9,999,999.99, a title over 120 characters sent past the form) — the API error handler was not read.
7. **Void → replacement wording vs. behaviour**: the Void window says "A new one for {Month YYYY} is sent the next time invoices are generated", but the code only ever raises an invoice for the current calendar month. For a voided invoice of an earlier month no replacement would be raised. Also a replacement can carry the onboarding fee again if the company has no other non-void invoice. Inferred from `raise_invoice`; not run.
8. **Several active tenancies and "Report an issue"**: the first active tenancy in the portal's ordering (most recent start date) is used; this is by code order, with no test read to confirm intent.
9. **Suspended page for tenants**: taken from `RequireAuth` (checks the active company's status for the portal area too) and `PendingApprovalPage`; assumes `status` on the membership object is the company's status (`MeOut` construction in the auth router was not read).
10. **Platform owner detail lines and payment instructions on the PDF** come from deployment settings (`platform_owner_details`, `platform_payment_instructions`), both empty by default; what the live deployment prints is not knowable from code.
11. **How someone becomes a platform admin** (no screen for it in this slice; presumably set directly in the database or by a script) — not determined.


---

## 5. Cross-checks, glossary, error messages, open questions

### 5.1 Cross-checks made when assembling (resolve apparent contradictions between sections)
- File size messages: the generic text for `file_too_large` is "The file is too large. The limit is 5 MB." and that is right for M-Pesa statement files and import spreadsheets (5 MB). Tenancy agreements have their own limit and message: 10 MB, "The agreement is too large. The limit is 10 MB." (`frontend/src/pages/tenants/agreement.ts`, backend `tenants/documents.py`). Company logo: 1 MB, PNG or JPEG ("Logo must be a PNG or JPEG image under 1 MB."). README: when hosted on Vercel any request over 4.5 MB is refused by the host before it reaches the app, so on that deployment an agreement between 4.5 and 10 MB fails despite the on-screen "up to 10 MB".
- "Suspense" vs "Unmatched": the Payments tab is labelled "Suspense"; the status badge on such a payment reads "Unmatched"; the dashboard card is "Unmatched payments" with hint "in Suspense to assign"; the M-Pesa settings page refers to it as "Payments › Unmatched" (there is no tab of that name — it means the "Suspense" tab). Same thing throughout.
- "Closed" invoice: means replaced by a newer invoice for the tenancy, NOT "paid" (billing section). The portal shows only "Open" and "Closed" invoices. The green "Paid" / orange "Unpaid" badges belong only to TenMS subscription invoices (Inbox, Platform billing).
- "Statement" has three uses: (1) a tenant's statement of account (tenant page "Statement" tab; portal "Statement (PDF)"); (2) the M-Pesa PayBill statement file uploaded on Payments; (3) nothing else — reports are called reports.
- Background jobs (late penalties, platform billing, email sending) run hourly/minutely where the app runs as a long-lived process, but once a day on the Vercel deployment (README: "late penalties, platform billing and email retries run daily rather than hourly"). In the manual say "automatically" without a frequency, or "within a day".
- Dashboard per-row suspense button label is "Assign" (confirmed in `DashboardPage.tsx`).
- Quick search for a platform admin who has no company: the "Go to" group lists only the three Platform pages; record search needs a company staff role, so no records are returned.
- Membership status used for the pending/suspended redirects is the company's status (confirmed in `backend/app/auth/router.py::_memberships`).
- Download menu limits (backend `exports/router.py`): Excel and PDF exports accept at most 5,000 rows and 40 columns (1,000 characters per cell); a longer list would be refused with "Please check the details you entered." CSV is built in the browser and has no such limit. Excel/PDF also need an active company, so a platform admin without a company can probably only use CSV (inferred, not run).
- Nav labels vs brief: "Meter readings" (not "Readings"); "Users" (not "Staff"); the Import page title is "Import portfolio"; portal nav is "Overview", "Invoices", "Payments", "Water", "Requests" (no profile page exists).

### 5.2 Things that do NOT exist in the code (do not write them into the manual)
- No STK push / "Pay now" button anywhere (portal or back office). Tenants pay by PayBill themselves; payments arrive via Daraja C2B callbacks, statement upload, or manual entry.
- No bank-statement upload format; only the M-Pesa PayBill statement layout (CSV or .xlsx).
- No payment edit or delete — only "Reverse". No deleting/voiding of a draft invoice by a user; no single-invoice "Issue" button (issue all or selected from the run).
- No un-archive for properties or units. No delete of a saved meter reading.
- No resend/cancel invitation, no reactivate or remove user, no remove-logo, no M-Pesa disconnect.
- No maintenance delete, no editing of a request's title/description, no tenant comment/cancel on a request.
- No fixed-amount late penalty (percentage only).
- No tenant profile page, no "change password" or "my profile" screen for any user (password changes go through "Forgot password?").
- No screen for creating a platform admin.
- No chat, landlord payouts or native apps (PRODUCT.md lists these as out of scope; it also lists maintenance requests as out of scope for release 1, but maintenance IS built in the code read).

### 5.3 Consolidated glossary (terms as the UI uses them)
Detailed per-area glossaries are at the end of sections 2a, 2b, 2c and 3-4; this is the short common list.

- **Company** — one property-management business on TenMS; its data is separate from every other company's. Statuses: "Pending" (signed up, waiting for TenMS approval), "Active", "Suspended" (all its users, tenants included, are blocked).
- **Admin / Staff** — the two back-office roles ("Admin" = company admin, all permissions; "Staff" = permissions of their staff role).
- **Staff role / permission** — a named set of permissions; "Staff" is the built-in default role. 23 permissions in 9 groups (section 0).
- **Property / Unit / Label** — a building or site; a rentable space in it; the unit's name (e.g. "A1"), unique within the property.
- **Archived** — a property or unit taken out of use (hidden unless "Show archived"); not possible while occupied; cannot be undone from the UI.
- **Vacant / Occupied (Let)** — an active unit without / with an active tenancy.
- **Tenant / Tenancy** — the person's record / one stay of that tenant in one unit (own rent, deposit, account number, balance, status "Active" or "Ended").
- **Enrol** — register a tenant into a vacant unit; starts the tenancy and issues the move-in invoice.
- **Account number** — the tenancy's payment reference: what the tenant enters as the M-Pesa PayBill account; the only thing incoming payments are matched on. Auto-numbered from the company's format unless typed.
- **Pro-rated** — first month's rent and recurring charges charged only for the days from move-in to month end (unless the company setting is "Full month" or move-in is on the 1st).
- **Recurring charges** — monthly charges billed with rent ("Internet", "Service charge", "Power", "Garbage", "Other").
- **Deposit charged / Deposit held / Apply deposit / Refund** — billed on the move-in invoice / the part actually held (paid, less applied and refunded) / credit it to the tenant's balance / record money paid back out of a credit balance.
- **Move-out charges** — "Damages" or "Other" charges recorded for an active tenancy, billed on the final invoice.
- **End tenancy** — record the move-out; the unit becomes vacant and a final invoice is issued if there is anything to bill.
- **Meter reading / Previous / Used** — a water meter value (m³) for a unit on a date / the latest earlier reading / the difference.
- **Flags** — "No new reading", "No previous reading", "Lower than previous", "Unusual jump": things to check before issuing.
- **Billing run** — the monthly batch that creates one draft invoice per active tenancy for a month; statuses "Draft" (still has drafts to issue) and "Issued".
- **Draft** — an invoice not yet issued: no number, not on the tenant's statement, lines still editable.
- **Issue / Issued** — number the invoice, post its charges to the tenant's statement, make it "Open", email the tenant.
- **Refresh (a run)** — add drafts for tenancies that joined after the run was generated (latest run only); does not recalculate existing drafts.
- **Open / Closed / Void (invoice)** — the tenancy's current issued invoice (payments attach to it) / an issued invoice replaced by a newer one / a cancelled invoice whose charges were reversed (its number stays used).
- **Kind (invoice)** — "Move-in", "Monthly", "Final".
- **Balance B/F** — balance brought forward: the tenancy's balance just before the invoice was issued (arrears or credit). "(provisional)" on a draft.
- **New charges / Total / Paid / Balance due** — the invoice's own lines / B/F plus new charges / matched payments linked to it / Total minus Paid.
- **CR** — credit: the tenant has paid more than is owed; carried into the next Balance B/F.
- **Payment method / source** — "M-Pesa", "Bank", "Cash", "Other" / "Entered", "Statement", "M-Pesa API", "Import".
- **Reference** — a payment's receipt/slip number (the M-Pesa receipt number for M-Pesa); unique per company.
- **Matched / Unmatched** — a payment tied to a tenancy / one that could not be tied to any account.
- **Suspense** — the queue (Payments tab "Suspense") of unmatched payments waiting to be assigned to a tenant.
- **Assign / Suggested** — give a suspense payment to a tenancy / the system's hint from a look-alike account number.
- **Reverse / Reversed** — cancel a recorded payment with a reason; it stays on record.
- **Statement (of account)** — a tenancy's running ledger of charges, payments and credits.
- **M-Pesa statement** — the PayBill statement file (CSV/.xlsx) uploaded on Payments; rows are "Matched", "Unmatched", "Duplicate" or "Invalid".
- **Receipt** — the "RCT-{invoice number}" PDF, available once an invoice is paid in full.
- **Late payment penalty** — automatic percentage charge on rent still unpaid after the due day plus the grace days; can be waived with "Waive late penalties".
- **Billing day / Due day** — company settings (1–28; defaults 27th and 6th per PRODUCT.md) for when the run is generated and when payment is due.
- **PayBill / Token PayBill** — the M-Pesa business numbers printed on invoices and shown in the portal (rent; prepaid electricity tokens).
- **Daraja / Shortcode / Callback** — Safaricom's API service / the PayBill number entered there / one payment notification from Safaricom ("Recorded", "Duplicate", "Failed", "Pending").
- **Request** — a maintenance request or complaint; statuses "Open", "In progress", "Resolved", "Closed"; priorities "Urgent", "High", "Normal", "Low".
- **Arrears / aging** — unpaid non-deposit charges, in bands "0–30 days", "31–60 days", "61–90 days", "Over 90 days".
- **Import (portfolio import)** — bring existing tenancies in from a spreadsheet: upload, "Preview", commit ("Imported"), optional roll back ("Rolled back").
- **Opening balance** — what a tenant owed or had in credit at import; brought forward on the first invoice.
- **Inbox** — company admins' list of TenMS subscription invoices.
- **Portal** — the tenant's own area.
- **Platform** — the TenMS owner's area; **Charges** = what TenMS charges a company (onboarding fee, per-unit rate by band, invoice day); TenMS invoice statuses "Unpaid", "Paid", "Void".
- **Invitation** — emailed link valid 7 days (staff or tenant portal).

### 5.4 Status badge vocabulary (`frontend/src/ui/StatusBadge.tsx`) — raw value -> label
draft "Draft"; open "Open"; closed "Closed"; void "Void" (struck through); sent "Unpaid"; paid "Paid"; matched "Matched"; unmatched "Unmatched"; reversed "Reversed"; duplicate "Duplicate"; invalid "Invalid"; active "Active"; ended "Ended"; inactive "Inactive"; pending "Pending"; suspended "Suspended"; archived "Archived"; issued "Issued"; preview "Preview"; committed "Imported"; rolled_back "Rolled back"; ready "Ready"; no_reading "No new reading"; no_previous_reading "No previous reading"; lower_than_previous "Lower than previous"; unusual_jump "Unusual jump"; recorded "Recorded"; failed "Failed"; in_progress "In progress"; resolved "Resolved"; urgent "Urgent"; high "High"; normal "Normal"; low "Low"; none "No tenancy"; vacant "Vacant". Unknown values show the raw text.

Unit types (`frontend/src/lib.ts`): "Bedsitter", "Studio", "1 bedroom", "2 bedroom", "3 bedroom", "4+ bedroom", "Shop", "Office", "Other".

### 5.5 Every error-code -> user-facing message (`frontend/src/pages/auth/errors.ts`, complete)
Fallback for any other code: "Something went wrong. Please try again." On the reset-password page only, `invalid_token` reads "This reset link is invalid or has expired." Pages that override or add their own inline messages (e.g. the agreement 10 MB message, per-row reading errors, M-Pesa callback errors, import row errors) are listed in the "Error messages seen in this slice" lists of sections 2a, 2b, 2c and 3-4.

| Code | Message shown |
| --- | --- |
| invalid_credentials | "Email or password is incorrect." |
| too_many_attempts | "Too many attempts. Try again in 15 minutes." |
| email_taken | "An account with this email already exists. Sign in instead." |
| invitation_not_found | "This invitation link is not valid." |
| invitation_expired | "This invitation has expired. Ask your administrator to send a new one." |
| invitation_used | "This invitation has already been used." |
| password_too_short | "Password must be at least 8 characters." |
| validation_error | "Please check the details you entered." |
| invalid_token | "Your session has expired. Please sign in again." |
| not_authenticated | "Please sign in to continue." |
| csrf_failed | "Your session could not be verified. Refresh the page and try again." |
| company_suspended | "This company's access is suspended. Contact TenMS support." |
| company_pending | "This company is still waiting for approval." |
| not_a_member | "You are not a member of that company." |
| membership_not_found | "That staff member could not be found." |
| no_company | "You don't have access to any company. Ask your company admin to invite you." |
| last_admin | "A company needs at least one active admin." |
| invalid_logo | "Logo must be a PNG or JPEG image under 1 MB." |
| duplicate_name | "A property with this name already exists." |
| duplicate_label | "A unit with this label already exists in this property." |
| forbidden | "You do not have permission to do that." |
| account_exists | "That email already has a TenMS account. Leave the starting password blank to send them an invitation instead." |
| cannot_grant | "You can only give or change permissions that you hold yourself." |
| role_name_taken | "Another role already has this name." |
| role_in_use | "This role is still given to someone or to a pending invitation. Move them to another role first." |
| role_is_default | "The default role cannot be deleted." |
| role_limit | "This company has reached the limit of 30 roles." |
| role_not_found | "That role could not be found. Refresh and try again." |
| role_not_allowed | "An admin does not take a staff role." |
| not_staff | "Only staff members have a staff role." |
| invalid_status | "That company is no longer in the expected state. Refresh and try again." (also shown for a stale "Mark paid"/"Void" on a TenMS invoice) |
| not_found | "That record could not be found." |
| already_member | "That person is already a member of this company." |
| unit_not_found | "That unit could not be found." |
| unit_occupied | "That unit already has an active tenant." |
| duplicate_account_number | "That account number is already in use." |
| duplicate_email | "Another tenant already uses this email." |
| tenant_email_required | "Add an email address for this tenant to invite them." |
| tenancy_ended | "This tenancy has already ended." |
| charge_billed | "This charge is already on the final invoice and can no longer be changed." |
| end_before_start | "The move-out date cannot be before the move-in date." |
| end_before_last_reading | "The move-out date must be after the last billed meter reading." |
| reading_below_previous | "The meter reading is lower than the previous reading." |
| invoice_not_draft | "Only draft invoices can be changed." |
| reading_already_billed | "A different reading on that date has already been billed." |
| no_previous_reading | "There is no earlier meter reading to bill water from." |
| tenancy_overlap | "The move-in date is before the previous tenancy's move-out date." |
| reading_above_next | "The meter reading is higher than a later reading for this unit." |
| duplicate_unit | "Each unit can only have one reading per date." |
| run_exists | "A billing run for that month already exists." |
| run_issued | "This billing run has already been issued." |
| invalid_period | "The billing period must be the first day of a month." |
| amount_required | "Enter an amount, or both a quantity and a rate." |
| invoice_not_open | "Only an open invoice can be voided." |
| invoice_has_payments | "This invoice has payments against it and cannot be voided." |
| duplicate_reference | "A payment with this reference has already been recorded." |
| invalid_amount | "Amount must not be zero." |
| negative_amount_not_allowed | "Only "other" and "damages" lines can be negative." |
| tenancy_has_draft | "This tenancy has a draft invoice. Issue or remove it before voiding." |
| penalty_void_admin_only | "Only an admin can void an invoice that has a late payment penalty." |
| period_not_after_last_run | "The billing period must be after the latest billing run." |
| run_not_latest | "Only the most recent billing run can be refreshed." |
| nothing_selected | "Select at least one invoice to issue." |
| invoice_not_in_run | "One of the selected invoices is no longer a draft in this run. Refresh the page and try again." |
| run_needs_refresh | "Some tenancies were added after this run was generated and have no invoice in it yet. Refresh the run, check the new drafts, then issue." |
| no_deposit_held | "No deposit is held for this tenancy." |
| deposit_exceeds_held | "That is more than the deposit held for this tenancy." |
| refund_exceeds_credit | "A refund can only pay back the tenant's credit. Apply the deposit to the balance first if you are returning it." |
| reading_conflict | "Someone saved a reading for this unit and date at the same time. Try again." |
| no_active_tenancy | "You have no active tenancy to report an issue against. Contact your property manager." |
| assignee_email_required | "Add the responsible person's email address before sending them the request." |
| invoice_not_paid | "A receipt is available once the invoice is paid in full." |
| unit_not_in_property | "That unit is not in the chosen property." |
| payment_not_unmatched | "This payment has already been assigned or reversed." |
| payment_already_reversed | "This payment has already been reversed." |
| payment_changed | "This payment was changed by someone else. Refresh and try again." |
| file_too_large | "The file is too large. The limit is 5 MB." (agreements show their own 10 MB message) |
| unsupported_file_type | "Upload the agreement as a PDF, PNG or JPEG file." |
| no_agreement | "This tenancy has no agreement attached." |
| file_missing | "The agreement file could not be found. Upload it again." |
| unsupported_file | "Upload the statement as a CSV or Excel (.xlsx) file." |
| statement_header_not_found | "No "Receipt No." header row was found in the file." |
| statement_columns_missing | "The statement needs the Receipt No., Completion Time and Paid In columns." |
| statement_committed | "This statement has already been imported." |
| invalid_date_range | "The start date must be before the end date." |
| paid_at_in_future | "The payment date cannot be in the future." |
| tenant_already_linked | "Your account is already linked to another tenant record here. Contact your property manager." |
| tenant_not_found | "That tenant no longer exists (an import was rolled back). Refresh and try again." |
| import_empty | "The file has no rows to import. Fill in one row per tenancy under the template header." |
| import_columns_missing | "The file is missing required columns. Start from the TenMS template." |
| import_invalid | "Some rows are no longer valid (the data changed since the preview). Check the errors and upload the file again." |
| import_not_preview | "This import has already been committed." |
| import_not_committed | "Only a committed import can be rolled back." |
| import_has_activity | "Invoices, payments, move-out charges or agreements already exist for these tenancies, so the import can no longer be rolled back." |
| import_in_use | "Some imported records are now in use (a tenant was invited, or units or readings were added), so the import cannot be rolled back." |
| tenant_not_linked | "Your tenant account is not linked yet. Ask your property manager to invite you again." |
| mpesa_credentials_required | "Enter the consumer key and consumer secret from your Daraja app." |
| mpesa_not_configured | "Save your M-Pesa settings before registering the URLs." |
| mpesa_unreachable | "Safaricom could not be reached. Try again in a few minutes." |
| mpesa_auth_failed | "Safaricom refused the consumer key and secret. Check them and the environment." |
| mpesa_register_failed | "Safaricom refused to register the URLs." |
| mpesa_public_url_invalid | "TenMS is not reachable at a public https address, so Safaricom cannot call it. Contact TenMS support." |
| mpesa_credentials_unreadable | "The saved consumer key and secret can no longer be read. Enter them again and save." |
| mpesa_config_changed | "The M-Pesa settings changed while registering. Register the URLs again." |

Note: a wrong file type on the Import page also shows "Upload the statement as a CSV or Excel (.xlsx) file." — the message is shared with statement uploads and is not overridden there (section 2c).

### 5.6 Main open questions (full per-area lists are in each section's "UNSURE items")
- UNSURE: nothing was seen on screen; all wording is from code. Phone (stacked) layouts and CSS-only states (e.g. unread Inbox rows) are not verified.
- UNSURE: several forms appear editable to view-only roles (tenant "Details" and "Rent and recurring charges" forms with only "View tenants"; reading boxes with only "View meter readings"; Company and Users pages for staff without the settings permissions) — the server refuses the save ("You do not have permission to do that."), but what exactly is hidden/disabled should be confirmed on screen with a restricted role.
- UNSURE: `/settings/mpesa` and `/settings/import` have no route-level permission wrapper; only the nav items are hidden.
- UNSURE: contents/layout of generated PDFs (tenant invoice, receipt, statement of account, report PDFs, platform invoice) beyond file names and titles; owner details and payment instructions on the TenMS invoice come from deployment settings.
- UNSURE: email delivery depends on mail configuration (README: "`EMAIL_BACKEND`, `SMTP_*` … once there is one"); every "an email is sent" statement assumes mail is configured. The per-payment email is a plain "Payment received" message, not a PDF receipt.
- UNSURE: whether move-in and final invoices are always issued immediately (section 2a says they are issued at enrolment / move-out; section 2b did not trace it).
- UNSURE: `penalty_already_waived` has no friendly message (would show the generic error).
- UNSURE: contact details for "TenMS support" are not shown anywhere in the app.
- UNSURE: the report "Download CSV" files use internal field names as column headings (e.g. `tenant_name`), unlike the table Download menu.
- UNSURE: the Void window for a TenMS invoice promises a replacement "the next time invoices are generated", but the code only raises invoices for the current month (section 4).
