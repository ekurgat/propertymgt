export interface UserOut {
  id: number
  email: string
  full_name: string
  is_platform_admin: boolean
}

export type MembershipRole = 'company_admin' | 'company_staff' | 'tenant'

/** One entry per company. */
export interface CompanyMembership {
  id: number
  name: string
  /** Highest of `roles` (company_admin > company_staff > tenant). */
  role: MembershipRole
  /** Every active role the user holds in this company, highest first. */
  roles: MembershipRole[]
  status: string
  /** The HR & Payroll module is switched on for this company (platform admin setting). */
  hr_enabled: boolean
}

export interface MeOut {
  user: UserOut
  companies: CompanyMembership[]
  active_company_id: number | null
}

export interface InvitationOut {
  company_name: string
  email: string
  full_name: string | null
  role: string
  account_exists: boolean
}

export interface Property {
  id: number
  name: string
  location: string | null
  /** Place details: all optional. latitude/longitude are the pin picked on the map. */
  county?: string | null
  sub_county?: string | null
  estate?: string | null
  notes?: string | null
  latitude?: number | null
  longitude?: number | null
  water_rate_override: string | null
  is_active: boolean
  unit_count: number
  occupied_count: number
}

export type UnitType =
  | 'bedsitter' | 'studio' | 'one_bedroom' | 'two_bedroom' | 'three_bedroom'
  | 'four_bedroom_plus' | 'shop' | 'office' | 'other'

export interface Unit {
  id: number
  property_id: number
  label: string
  unit_type: UnitType
  default_rent: string
  water_meter_number: string | null
  is_active: boolean
  occupied: boolean
  tenant_name: string | null
  tenancy_id: number | null
  tenant_id: number | null
}

export interface Company {
  id: number
  status: string
  name: string
  email: string | null
  phone: string | null
  po_box: string | null
  address: string | null
  paybill: string | null
  token_paybill: string | null
  water_rate: string
  billing_day: number
  due_day: number
  move_in_charge_mode: 'prorated' | 'full'
  /** Percent charged on unpaid rent the day after the due day, e.g. "10.00"; null = off. */
  late_penalty_rate: string | null
  /** Day the penalty was switched on (read-only); only months due after it are charged. */
  late_penalty_since: string | null
  /** Days after the due day to wait before charging, so late-recorded payments still count (0-15). */
  late_penalty_grace_days: number
  /** `{n}` is replaced by the next number, e.g. INV{n}KE → INV1001KE. */
  invoice_number_format: string
  account_number_format: string
  /** Cash on hand as at `opening_cash_date`, for the cashflow statement; both set or both null. */
  opening_cash_balance: string | null
  opening_cash_date: string | null
  /** Statutory numbers for the HR returns (HR & Payroll only). */
  kra_pin: string | null
  nssf_employer_number: string | null
  sha_employer_code: string | null
}

export interface StaffMember {
  membership_id: number
  user_id: number
  full_name: string
  email: string
  role: string
  is_active: boolean
  /** company_staff only: the assigned staff role; null = the company's default role. */
  role_id: number | null
  role_name: string | null
}

export interface StaffInvitation {
  invitation_id: number
  email: string
  full_name: string | null
  role: string
  role_id: number | null
  expires_at: string
}

/** Permission keys (backend app/auth/permissions.py). Company admins hold all of them. */
export type PermissionKey =
  | 'dashboard.view'
  | 'properties.manage'
  | 'tenants.view'
  | 'tenants.manage'
  | 'tenancies.end'
  | 'readings.view'
  | 'readings.manage'
  | 'billing.view'
  | 'billing.manage'
  | 'invoices.edit'
  | 'invoices.void'
  | 'penalties.waive'
  | 'payments.view'
  | 'payments.record'
  | 'payments.reverse'
  | 'maintenance.view'
  | 'maintenance.manage'
  | 'expenses.view'
  | 'expenses.manage'
  | 'reports.view'
  | 'settings.company'
  | 'settings.staff'
  | 'settings.roles'
  | 'settings.mpesa'
  | 'settings.import'
  | 'hr.view'
  | 'hr.manage'
  | 'payroll.view'
  | 'payroll.run'
  | 'payroll.approve'

export interface PermissionInfo {
  key: PermissionKey
  group: string
  label: string
  description: string
}

/** A company's staff role. The default role applies to staff with no role assigned. */
export interface StaffRole {
  id: number
  name: string
  is_default: boolean
  permissions: PermissionKey[]
  /** Active staff holding the role. */
  members: number
}

export interface RolesOut {
  permissions: PermissionInfo[]
  roles: StaffRole[]
}

export interface PlatformCompany {
  id: number
  name: string
  status: string
  email: string | null
  phone: string | null
  created_at: string
  admin_email: string | null
  hr_enabled: boolean
}

// ---------------------------------------------------------------- meter readings

export interface ReadingPoint {
  id: number
  reading_date: string
  value: string
}

export type ReadingFlag = 'lower_than_previous' | 'unusual_jump'

/** GET /api/properties/{id}/readings-grid?date= */
export interface ReadingsGridRow {
  unit_id: number
  unit_label: string
  tenancy_id: number | null
  tenant_name: string | null
  meter_number: string | null
  previous: ReadingPoint | null
  current: ReadingPoint | null
  consumption: string | null
  average_consumption: string | null
  flags: ReadingFlag[]
}

/** POST /api/readings/bulk */
export interface BulkReadingsIn {
  reading_date: string
  readings: { unit_id: number; value: string }[]
  allow_lower?: boolean
}

export interface SavedReading {
  id: number
  unit_id: number
  reading_date: string
  value: string
}

/** GET /api/units/{id}/readings */
export interface UnitReading {
  id: number
  reading_date: string
  value: string
  consumption: string | null
  billed: boolean
}

// ---------------------------------------------------------------- billing & invoices

export type InvoiceStatus = 'draft' | 'open' | 'closed' | 'void'
export type InvoiceKind = 'move_in' | 'monthly' | 'final'
export type LineCategory =
  | 'rent' | 'water' | 'power' | 'internet' | 'service_charge' | 'garbage'
  | 'deposit' | 'damages' | 'other'
export type BillingFlag = 'no_reading' | 'no_previous_reading' | 'lower_than_previous'

export interface InvoiceLine {
  id: number
  category: LineCategory
  description: string
  quantity: string | null
  rate: string | null
  amount: string
  meta: Record<string, unknown> | null
  flags: BillingFlag[]
}

export interface InvoiceLineIn {
  category: LineCategory
  description: string
  quantity?: string | null
  rate?: string | null
  amount?: string | null
}

export type InvoiceLinePatch = Partial<Omit<InvoiceLineIn, 'category'>>

/** GET /api/invoices row */
export interface InvoiceRow {
  id: number
  number: string | null
  kind: InvoiceKind
  status: InvoiceStatus
  period: string
  billed_on: string | null
  due_on: string | null
  billing_run_id: number | null
  tenancy_id: number
  account_number: string
  tenant_id: number
  tenant_name: string
  unit_id: number
  unit_label: string
  property_id: number
  property_name: string
  charges: string
  /** Drafts: provisional (the tenancy's current balance); fixed when issued. */
  balance_bf: string
  bf_provisional: boolean
  total: string
  paid: string
  balance_due: string
}

export interface InvoicePaymentRef {
  id: number
  amount: string
  paid_at: string
  method: string
  reference: string | null
  status: string
}

/** GET /api/invoices/{id} */
export interface InvoiceDetail extends InvoiceRow {
  void_reason: string | null
  issued_at: string | null
  tenant: { id: number; title: string | null; full_name: string; email: string | null; phone: string | null }
  lines: InvoiceLine[]
  payments: InvoicePaymentRef[]
  flags: BillingFlag[]
}

export interface BillingRunSummary {
  id: number
  period: string
  status: 'draft' | 'issued'
  created_at: string
  issued_at: string | null
  invoice_count: number
  charges: string
}

export interface BillingRunInvoice {
  id: number
  number: string | null
  status: InvoiceStatus
  tenancy_id: number
  tenant_name: string
  unit_label: string
  property_id: number
  property_name: string
  charges: string
  balance_bf: string
  bf_provisional: boolean
  total: string
  lines: InvoiceLine[]
  flags: BillingFlag[]
}

/** GET /api/billing-runs/{id} */
export interface BillingRunDetail extends BillingRunSummary {
  properties: { property_id: number; property_name: string; invoice_count: number; charges: string }[]
  invoices: BillingRunInvoice[]
  flag_count: number
  /** Tenancies the run must bill that have no invoice in it yet; issue is refused until a refresh. */
  missing_count: number
  /** False when a newer run exists: the run can no longer be refreshed. */
  is_latest: boolean
}

// ---------------------------------------------------------------- payments (Task 4)

export type PaymentMethod = 'mpesa' | 'bank' | 'cash' | 'other'
export type PaymentStatus = 'matched' | 'unmatched' | 'reversed'
export type PaymentSource = 'manual' | 'statement' | 'daraja' | 'import'

export interface PaymentRow {
  id: number
  amount: string
  paid_at: string
  method: PaymentMethod
  reference: string | null
  /** Account number the payer typed (statement imports). */
  account_ref: string | null
  payer_name: string | null
  payer_phone: string | null
  source: PaymentSource
  status: PaymentStatus
  reversal_reason: string | null
  statement_import_id: number | null
  created_at: string
  /** Null while unmatched (suspense). */
  tenancy_id: number | null
  account_number: string | null
  tenant_id: number | null
  tenant_name: string | null
  unit_label: string | null
  property_name: string | null
  invoice_id: number | null
  invoice_number: string | null
  /** Unmatched payments only: the tenancy the account typed most likely meant. Null when there is no good guess. */
  suggested_match?: SuggestedMatch | null
}

/** A likely owner for an unmatched payment (e.g. a typo in the account number). */
export interface SuggestedMatch {
  tenant_id: number
  tenant_name: string
  account_number: string
  unit_label: string
  invoice_id: number | null
  invoice_number: string | null
  /** Why it was suggested, in words: "typo O→0". */
  reason: string
}

export interface PaymentIn {
  tenancy_id: number
  amount: string
  /** Without a timezone: Nairobi local time. */
  paid_at: string
  method: PaymentMethod
  reference?: string | null
  payer_name?: string | null
  payer_phone?: string | null
}

export type StatementRowStatus = 'matched' | 'unmatched' | 'duplicate' | 'invalid'
export type StatementRowReason =
  | 'reference_exists'
  | 'repeated_in_file'
  | 'missing_reference'
  | 'invalid_date'
  | 'invalid_amount'

export interface StatementRow {
  /** 1-based row number in the uploaded file. */
  line: number
  reference: string | null
  paid_at: string | null
  amount: string | null
  account_ref: string | null
  payer_name: string | null
  payer_phone: string | null
  details: string | null
  status: StatementRowStatus
  reason: StatementRowReason | null
  tenancy_id: number | null
  tenant_name: string | null
  account_number: string | null
  unit_label: string | null
  /** Set after commit on rows that became payments. */
  payment_id: number | null
}

export interface StatementImport {
  id: number
  filename: string
  status: 'preview' | 'committed'
  created_at: string
  committed_at: string | null
  counts: { total: number; matched: number; unmatched: number; duplicate: number; invalid: number }
  rows: StatementRow[]
}

// ---------------------------------------------------------------- portfolio import

export type ImportStatus = 'preview' | 'committed' | 'rolled_back'

/** Row error codes (backend app/imports/service.validate). */
export type ImportErrorCode =
  | 'required'
  | 'invalid_date'
  | 'date_in_future'
  | 'invalid_amount'
  | 'negative_amount'
  | 'invalid_unit_type'
  | 'invalid_email'
  | 'property_archived'
  | 'unit_archived'
  | 'unit_occupied'
  | 'tenancy_overlap'
  | 'unit_repeated_in_file'
  | 'duplicate_account_number'
  | 'account_repeated_in_file'
  | 'invalid_account_number'
  | 'email_name_mismatch'
  | 'reading_exists'
  | 'reading_below_previous'
  | 'reading_above_next'

export interface ImportRowError {
  /** Template column, e.g. "start_date". */
  field: string
  code: ImportErrorCode
}

export interface ImportRow {
  /** 1-based row number in the uploaded file. */
  line: number
  /** Cell text per template column, as uploaded. */
  data: Record<string, string | null>
  errors: ImportRowError[]
  new_property: boolean
  new_unit: boolean
  new_tenant: boolean
  /** Set by commit. */
  tenancy_id: number | null
  account_number: string | null
}

export interface ImportSummary {
  rows: number
  valid: number
  invalid: number
  new_properties: number
  new_units: number
  new_tenants: number
  /** Totals over the valid rows. */
  opening_balance: string
  deposit_held: string
}

/** GET /api/imports */
export interface PortfolioImportItem {
  id: number
  filename: string
  status: ImportStatus
  created_at: string
  committed_at: string | null
  rolled_back_at: string | null
  uploaded_by_name: string | null
  summary: ImportSummary
  /** Why a committed import cannot be rolled back now. */
  rollback_blocked: 'import_has_activity' | null
}

/** GET /api/imports/{id}: a preview is re-validated on every read. */
export interface PortfolioImport extends PortfolioImportItem {
  rows: ImportRow[]
}

// ---------------------------------------------------------------- dashboard and reports

export interface MonthFigures {
  /** 1st of the month. */
  month: string
  billed: string
  collected: string
}

export interface Dashboard {
  collected_this_month: string
  /** New charges of issued invoices for this month's period, deposits excluded. */
  billed_this_month: string
  arrears_total: string
  occupancy: { occupied: number; total: number }
  unmatched_payments: { count: number; amount: string }
  next_billing_date: string
  recent_payments: PaymentRow[]
  /** Last 6 (or ?months=12) months, oldest first. */
  collections_by_month: MonthFigures[]
  /** Collected so far this month against the same days of last month. */
  collected_trend?: CollectedTrend
  /** Maintenance requests open or in progress (sidebar badge). Optional until every backend has it. */
  open_maintenance?: number
}

export interface CollectedTrend {
  this_month_to_date: string
  last_month_same_period: string
  /** Whole-percent change; null when last month had nothing to compare. */
  change_pct: number | null
}

/** GET /api/search?q= (q shorter than 2 characters returns no results). */
export interface SearchResult {
  kind: 'tenant' | 'invoice' | 'payment' | 'property'
  id: number
  title: string
  subtitle: string
  /** Front-end path, e.g. /tenants/7. */
  url: string
}

export interface SearchResponse {
  results: SearchResult[]
}

export interface ArrearsRow {
  tenancy_id: number
  tenant_id: number
  tenant_name: string
  account_number: string
  tenancy_status: 'active' | 'ended'
  unit_id: number
  unit_label: string
  property_id: number
  property_name: string
  balance: string
  days_0_30: string
  days_31_60: string
  days_61_90: string
  days_90_plus: string
  deposit_outstanding: string
}

export interface CollectionsRow {
  month: string
  property_id: number
  property_name: string
  billed: string
  collected: string
}

export interface OccupancyRow {
  property_id: number
  property_name: string
  total_units: number
  occupied: number
  vacant: number
  /** Percent, 2 decimals. */
  occupancy_rate: string
}

/** GET /api/reports/tenant-register?status=active|ended|all. One row per tenancy (a tenant with none: once, nulls). */
export interface TenantRegisterRow {
  tenant_id: number
  tenant_name: string
  phone: string | null
  email: string | null
  id_number: string | null
  tenancy_id: number | null
  account_number: string | null
  property_id: number | null
  property_name: string | null
  unit_id: number | null
  unit_label: string | null
  start_date: string | null
  end_date: string | null
  monthly_rent: string | null
  deposit_amount: string | null
  status: 'active' | 'ended' | 'none'
  /** Ledger balance of the tenancy ("0.00" when none); positive = owes. */
  balance: string
}

export type RegisterStatus = 'active' | 'ended' | 'all'

/** GET /api/reports/rent-roll?property_id=. One row per active unit, vacant included. */
export interface RentRollRow {
  property_id: number
  property_name: string
  unit_id: number
  unit_label: string
  unit_type: UnitType
  occupied: boolean
  tenant_id: number | null
  tenant_name: string | null
  account_number: string | null
  start_date: string | null
  /** Tenancy rent when occupied, else "0.00". */
  monthly_rent: string
  recurring_charges: string
  /** monthly_rent + recurring_charges. */
  expected_monthly: string
  /** The unit's asking rent. */
  default_rent: string
  balance: string
}

/** GET /api/reports/deposits?status=active|ended|all. */
export interface DepositRow {
  tenancy_id: number
  tenant_id: number
  tenant_name: string
  account_number: string
  property_name: string
  unit_label: string
  status: 'active' | 'ended'
  deposit_required: string
  deposit_paid: string
  deposit_outstanding: string
  deposit_applied: string
  deposit_refunded: string
  /** paid - applied - refunded: what the company still holds. */
  deposit_held: string
}

/** GET /api/reports/executive */
export interface ExecutivePortfolio {
  properties: number
  units: number
  occupied: number
  vacant: number
  /** Percent, 2 decimals. */
  occupancy_rate: string
  expected_monthly: string
  billed_this_month: string
  collected_this_month: string
  /** Percent, 2 decimals; null when nothing was billed. */
  collection_rate: string | null
  arrears_total: string
  arrears_90_plus: string
  deposits_held: string
  open_maintenance: number
  urgent_maintenance: number
}

export interface ExecutiveProperty {
  property_id: number
  property_name: string
  units: number
  occupied: number
  occupancy_rate: string
  expected_monthly: string
  billed_this_month: string
  collected_this_month: string
  arrears: string
}

export interface ExecutiveReport {
  as_at: string
  portfolio: ExecutivePortfolio
  properties: ExecutiveProperty[]
  /** Last 6 months, oldest first (as on the dashboard). */
  collections_by_month: MonthFigures[]
}

// ---------------------------------------------------------------- complaints and maintenance

export type MaintenanceKind = 'complaint' | 'maintenance'
export type MaintenanceCategory = 'plumbing' | 'electrical' | 'water' | 'internet' | 'security' | 'cleaning' | 'structural' | 'noise' | 'other'
export type MaintenancePriority = 'low' | 'normal' | 'high' | 'urgent'
export type MaintenanceStatus = 'open' | 'in_progress' | 'resolved' | 'closed'

/** A row of GET /api/maintenance (and the body of POST/PATCH). */
export interface MaintenanceRequest {
  id: number
  property_id: number
  property_name: string
  /** Null for common areas. */
  unit_id: number | null
  unit_label: string | null
  tenancy_id: number | null
  tenant_name: string | null
  kind: MaintenanceKind
  category: MaintenanceCategory
  priority: MaintenancePriority
  title: string
  description: string
  status: MaintenanceStatus
  assigned_to: string | null
  /** The responsible person's email address (never sent to the tenant portal). */
  assigned_email: string | null
  /** When the request was last emailed to the responsible person. */
  assignee_notified_at: string | null
  /** Portal: the office logged or changed it since the tenant last opened their requests. */
  unseen_update: boolean
  resolution_note: string | null
  reported_by_user_id: number | null
  reported_via: 'staff' | 'portal'
  created_at: string
  updated_at: string
  resolved_at: string | null
  age_days: number
}

/** POST /api/maintenance */
export interface MaintenanceIn {
  property_id: number
  unit_id: number | null
  kind: MaintenanceKind
  category: MaintenanceCategory
  priority: MaintenancePriority
  title: string
  description: string
}

/** PATCH /api/maintenance/{id} */
export interface MaintenancePatch {
  status?: MaintenanceStatus
  priority?: MaintenancePriority
  assigned_to?: string | null
  assigned_email?: string | null
  resolution_note?: string | null
  /** Email the request to the responsible person once saved. */
  notify_assignee?: boolean
}

/** GET /api/reports/maintenance?from&to&status: requests created in the range. */
export interface MaintenanceReportRow extends Omit<MaintenanceRequest, 'age_days'> {
  /** Days to resolved_at, or to today while still open. */
  days_open: number
  age_days?: number
}

/** GET /api/portal/maintenance: the tenant's own requests. Assumed to be the staff row shape; only these fields are read. */
export type PortalMaintenanceRequest = Pick<MaintenanceRequest, 'id' | 'kind' | 'category' | 'priority' | 'title' | 'description' | 'status' | 'created_at'> &
  Partial<Pick<MaintenanceRequest, 'resolved_at' | 'resolution_note' | 'unit_label' | 'property_name' | 'age_days' | 'unseen_update'>>

/** POST /api/portal/maintenance */
export interface PortalMaintenanceIn {
  kind: MaintenanceKind
  category: MaintenanceCategory
  title: string
  description: string
}

// ---------------------------------------------------------------- tenant portal (/api/portal)
// Membership role 'tenant' (see MeOut.companies[].role). Money values are 2dp strings.

export interface PortalTenant {
  id: number
  title: string | null
  full_name: string
  email: string | null
  phone: string | null
  id_number: string | null
  emergency_name: string | null
  emergency_phone: string | null
}

export interface PortalCompany {
  name: string
  email: string | null
  phone: string | null
  paybill: string | null
  token_paybill: string | null
  /** GET /api/portal/company/logo serves it. */
  has_logo: boolean
}

export interface PortalTenancy {
  id: number
  property_id: number
  property_name: string
  unit_id: number
  unit_label: string
  monthly_rent: string
  /** "Since" */
  start_date: string
  end_date: string | null
  status: 'active' | 'ended'
  /** Pay to `paybill` with this account number. */
  account_number: string
  paybill: string | null
  /** Ledger balance; negative = credit. */
  balance: string
}

/** Only open and closed invoices are shown to tenants. */
export interface PortalInvoiceRow {
  id: number
  number: string
  kind: InvoiceKind
  status: 'open' | 'closed'
  period: string
  billed_on: string | null
  due_on: string | null
  tenancy_id: number
  account_number: string
  property_name: string
  unit_label: string
  rent: string
  water: string
  internet: string
  service_charge: string
  /** power, garbage, deposit, damages, other */
  other: string
  /** New charges (sum of lines). */
  charges: string
  balance_bf: string
  /** balance_bf + charges */
  total: string
  paid: string
  balance_due: string
}

export interface PortalPayment {
  id: number
  paid_at: string
  amount: string
  method: PaymentMethod
  reference: string | null
  tenancy_id: number
  property_name: string
  unit_label: string
  invoice_id: number | null
  invoice_number: string | null
  /** Period of the invoice the payment went to. */
  for_month: string | null
}

/** GET /api/portal/overview */
export interface PortalOverview {
  tenant: PortalTenant
  company: PortalCompany
  tenancies: PortalTenancy[]
  balance: string
  open_invoices: PortalInvoiceRow[]
  /** Latest 5 */
  recent_payments: PortalPayment[]
}

/** GET /api/portal/invoices */
export interface PortalInvoices {
  /** New charges only, never B/F. */
  total_invoiced: string
  total_paid: string
  /** Ledger balance over all tenancies. */
  outstanding: string
  invoices: PortalInvoiceRow[]
}

/** GET /api/portal/invoices/{id} (PDF at /api/portal/invoices/{id}/pdf) */
export interface PortalInvoiceDetail {
  id: number
  number: string
  kind: InvoiceKind
  status: 'open' | 'closed'
  period: string
  billed_on: string | null
  due_on: string | null
  issued_at: string | null
  account_number: string
  tenant_name: string
  property_name: string
  unit_label: string
  paybill: string | null
  token_paybill: string | null
  lines: { category: LineCategory; description: string; quantity: string | null; rate: string | null; amount: string }[]
  /** Matched payments only. */
  payments: { amount: string; paid_at: string; method: PaymentMethod; reference: string | null }[]
  charges: string
  balance_bf: string
  total: string
  paid: string
  balance_due: string
}

/** GET /api/portal/payments (matched payments, newest first) */
export interface PortalPayments {
  total: string
  count: number
  payments: PortalPayment[]
}

export interface PortalReading {
  reading_date: string
  value: string
  /** This reading − the previous one; null for the first (opening) reading. */
  consumption: string | null
}

export interface PortalWaterTenancy {
  tenancy_id: number
  property_name: string
  unit_label: string
  start_date: string
  end_date: string | null
  /** Oldest first, from the opening reading to end_date. */
  readings: PortalReading[]
  total_consumption: string
}

/** GET /api/portal/water */
export interface PortalWater {
  tenancies: PortalWaterTenancy[]
  /** Sum of positive consumption (a lower reading is a replaced meter, not negative use). */
  total_consumption: string
}

// ---------------------------------------------------------------- tenants (back office)

export type ChargeCategory = 'internet' | 'service_charge' | 'power' | 'garbage' | 'other'

export interface ChargeIn {
  category: ChargeCategory
  name: string
  amount: string
}

/** POST /api/tenants/enrol. Optional text fields are omitted when blank. */
export interface Vehicle {
  reg_number: string
  color: string
}

export interface EnrolIn {
  title?: string
  full_name: string
  email?: string
  phone?: string
  id_number?: string
  emergency_name?: string
  emergency_phone?: string
  vehicles?: Vehicle[]
  unit_id: number
  start_date: string
  monthly_rent: string
  deposit_amount: string
  /** Omitted: allocated from the company format. */
  account_number?: string
  charges: ChargeIn[]
  opening_reading?: string
  invite: boolean
}

export interface EnrolOut {
  tenant_id: number
  tenancy_id: number
  account_number: string
  invoice_id: number
  invoice_number: string
  invitation_id: number | null
}

/** GET /api/tenants?q=&status=active|ended|all, one row per tenant (current tenancy). */
export interface TenantListItem {
  id: number
  full_name: string
  email: string | null
  phone: string | null
  tenancy_id: number | null
  tenancy_status: 'active' | 'ended' | null
  account_number: string | null
  unit_id: number | null
  unit_label: string | null
  property_id: number | null
  property_name: string | null
  /** Ledger balance; negative = credit. Null without a tenancy. */
  balance: string | null
}

export interface TenancyCharge {
  id: number
  category: ChargeCategory
  name: string
  amount: string
}

export interface TenancyOut {
  id: number
  tenant_id: number
  unit_id: number
  unit_label: string
  property_id: number
  property_name: string
  start_date: string
  end_date: string | null
  monthly_rent: string
  deposit_amount: string
  account_number: string
  status: 'active' | 'ended'
  charges: TenancyCharge[]
  balance: string
  deposit_held: string
  /** The attached tenancy agreement, or null (the file: GET /api/tenancies/{id}/agreement). */
  agreement: TenancyAgreement | null
}

/** PUT /api/tenancies/{id}/agreement; also `TenancyOut.agreement`. */
export interface TenancyAgreement {
  filename: string
  content_type: 'application/pdf' | 'image/png' | 'image/jpeg'
  size: number
  uploaded_at: string
}

/** GET /api/tenants/{id} */
export interface TenantDetail {
  id: number
  title: string | null
  full_name: string
  email: string | null
  phone: string | null
  id_number: string | null
  emergency_name: string | null
  emergency_phone: string | null
  vehicles: Vehicle[]
  has_portal_account: boolean
  /** Newest first. */
  tenancies: TenancyOut[]
}

export type MoveOutCategory = 'damages' | 'other'

/** GET /api/tenancies/{id}/move-out-charges. Pending while invoice_id is null; End tenancy
 *  bills each pending charge on the final invoice (then it is frozen). */
export interface MoveOutCharge {
  id: number
  tenancy_id: number
  category: MoveOutCategory
  description: string
  amount: string
  invoice_id: number | null
  created_at: string
}

export interface MoveOutChargeIn {
  category: MoveOutCategory
  description: string
  amount: string
}

export interface EndOut {
  tenancy: TenancyOut
  final_invoice_id: number | null
  final_invoice_number: string | null
  deposit_applied: string
}

/** GET /api/tenancies/{id}/ledger, oldest first. Amount + increases what the tenant owes. */
export interface LedgerEntry {
  id: number
  entry_date: string
  entry_type: 'charge' | 'payment' | 'adjustment' | 'refund' | 'opening_balance' | 'deposit_held'
  category: string
  amount: string
  description: string | null
  invoice_id: number | null
  payment_id: number | null
  /** Running balance after this entry. */
  balance: string
  /** Set on a late penalty's charge entry. */
  penalty_id: number | null
  penalty_waived: boolean
}

/** GET /api/tenancies/{id}/invoices */
export interface TenancyInvoice {
  id: number
  number: string | null
  kind: InvoiceKind
  period: string
  billed_on: string | null
  due_on: string | null
  status: InvoiceStatus
  charges: string
  balance_bf: string
  total: string
  paid: string
  balance_due: string
}

/** GET /api/tenancies/{id}/payments */
export interface TenancyPayment {
  id: number
  amount: string
  paid_at: string
  method: PaymentMethod
  reference: string | null
  payer_name: string | null
  status: PaymentStatus
  invoice_id: number | null
}

/** GET /api/tenancies/{id}/readings, oldest first. */
export interface TenancyReading {
  id: number
  reading_date: string
  value: string
}

export type MpesaEnvironment = 'sandbox' | 'production'

/** GET/PUT /api/company/mpesa (admin). The consumer key and secret are write-only: only whether they are set. */
export interface MpesaConfig {
  configured: boolean
  shortcode: string | null
  environment: MpesaEnvironment
  consumer_key_set: boolean
  consumer_secret_set: boolean
  confirmation_url: string | null
  validation_url: string | null
  registered_at: string | null
}

/** POST /api/company/mpesa/register */
export interface MpesaRegisterOut extends MpesaConfig {
  /** Daraja's response description. */
  message: string
}

/** GET /api/company/mpesa/callbacks: the 50 most recent, newest first. Fields come raw from Safaricom. */
export interface MpesaCallback {
  id: number
  received_at: string
  processed_at: string | null
  trans_id: string | null
  amount: string | null
  account: string | null
  payer_phone: string | null
  status: 'recorded' | 'duplicate' | 'failed' | 'pending'
  error: string | null
  payment_id: number | null
  payment_status: PaymentStatus | null
}

// ---------------------------------------------------------------- platform dashboard

export interface PlatformDashboard {
  as_at: string
  companies: { total: number; pending: number; active: number; suspended: number; new_this_month: number }
  totals: {
    properties: number
    units: number
    occupied: number
    active_tenancies: number
    staff_users: number
    portal_tenants: number
    collected_this_month: string
    payments_this_month: number
    open_maintenance: number
  }
  signups_by_month: { month: string; signups: number }[]
  pending: PlatformCompany[]
  by_company: {
    id: number
    name: string
    status: string
    created_at: string
    admin_email: string | null
    properties: number
    units: number
    occupied: number
    staff_users: number
    collected_this_month: string
    last_activity: string | null
  }[]
}

// ---------------------------------------------------------------- platform billing (what TenMS charges a company)

export interface CompanyPlan {
  company_id: number
  company_name: string
  company_status: string
  onboarding_fee: string
  rate_1_10: string
  rate_11_20: string
  rate_21_plus: string
  /** Day of the month (1 to 28) the invoice is sent. */
  invoice_day: number
  billing_enabled: boolean
  units: number
  /** The band rate at the current unit count. */
  unit_rate: string
  monthly: string
  /** Has its own figures (otherwise the defaults). */
  custom: boolean
  onboarding_billed: boolean
  outstanding: string
}

export interface PlatformInvoice {
  id: number
  company_id: number
  company_name: string
  number: string
  period: string
  unit_count: number
  unit_rate: string
  subscription: string
  onboarding_fee: string
  total: string
  status: 'sent' | 'paid' | 'void'
  issued_on: string
  due_on: string
  paid_on: string | null
  paid_method: string | null
  paid_reference: string | null
  void_reason: string | null
  read: boolean
  email_subject: string
  /** The text of the email that carried the invoice. */
  email_body: string
}

export interface PlatformBilling {
  as_at: string
  companies: CompanyPlan[]
  invoices: PlatformInvoice[]
}

export interface InboxInvoice {
  id: number
  number: string
  period: string
  unit_count: number
  unit_rate: string
  subscription: string
  onboarding_fee: string
  total: string
  status: 'sent' | 'paid'
  issued_on: string
  due_on: string
  paid_on: string | null
  read: boolean
  email_subject: string
  /** The text of the email that carried the invoice. */
  email_body: string
}

export interface Inbox {
  unread: number
  invoices: InboxInvoice[]
}

// ---------------------------------------------------------------- HR & payroll
// Money is always a 2-decimal string. Fields marked "payroll.view" are null for callers without it.

export type PayMethod = 'mpesa' | 'bank' | 'cash'
export type EmploymentType = 'permanent' | 'contract' | 'casual'
export type PayBasis = 'gross' | 'net'
export type PayItemKind = 'earning' | 'deduction' | 'relief'

export interface PayGrade {
  id: number
  name: string
  code: string
  /** null without payroll.view */
  min_basic: string | null
  max_basic: string | null
  steps: string[] | null
  sort_order: number
}

export interface PayGradeIn {
  name: string
  code: string
  min_basic: string
  max_basic: string
  steps?: string[] | null
  sort_order?: number
}

export interface Employee {
  id: number
  number: string
  full_name: string
  id_number: string | null
  kra_pin: string | null
  nssf_number: string | null
  sha_number: string | null
  phone: string | null
  email: string | null
  date_of_birth: string | null
  gender: string | null
  job_title: string | null
  department: string | null
  property_id: number | null
  employment_type: EmploymentType
  start_date: string
  end_date: string | null
  exit_reason: string | null
  status: 'active' | 'exited'
  disability_exempt: boolean
  disability_cert_number: string | null
  disability_cert_expiry: string | null
  secondary_employment: boolean
  pay_method: PayMethod
  mpesa_number: string | null
  bank_name: string | null
  bank_branch: string | null
  bank_account_number: string | null
  bank_account_name: string | null
  /** mpesa_number or phone; only when pay_method is mpesa */
  mpesa_destination: string | null
  /** The login linked to this employee, or null. */
  user_id: number | null
  /** payroll.view only */
  basic: string | null
  pay_basis: PayBasis | null
}

/** POST /hr/employees body (PATCH takes any subset). Blank optional text is sent as null. */
export interface EmployeeIn {
  full_name: string
  id_number?: string | null
  kra_pin?: string | null
  nssf_number?: string | null
  sha_number?: string | null
  phone?: string | null
  email?: string | null
  date_of_birth?: string | null
  gender?: string | null
  job_title?: string | null
  department?: string | null
  property_id?: number | null
  employment_type?: EmploymentType
  start_date: string
  disability_exempt?: boolean
  disability_cert_number?: string | null
  disability_cert_expiry?: string | null
  secondary_employment?: boolean
  pay_method?: PayMethod
  mpesa_number?: string | null
  bank_name?: string | null
  bank_branch?: string | null
  bank_account_number?: string | null
  bank_account_name?: string | null
  /** Only when adding: first pay, effective from the start month. */
  starting_pay?: { pay_basis: PayBasis; amount: string } | null
}

export interface EmployeeExitIn {
  end_date: string
  reason?: string | null
}

export interface EmployeePay {
  id: number
  employee_id: number
  effective_from: string
  pay_basis: PayBasis
  amount: string
  grade_id: number | null
  step: number | null
  reason: string | null
}

export interface EmployeePayIn {
  effective_from: string
  pay_basis: PayBasis
  amount: string
  grade_id?: number | null
  step?: number | null
  reason?: string | null
}

export interface RecurringItem {
  id: number
  employee_id: number
  kind: PayItemKind
  name: string
  amount: string
  taxable: boolean
  reduces_taxable: boolean
  relief_type: 'insurance' | null
  /** First of the month, YYYY-MM-DD */
  from_month: string
  to_month: string | null
}

export interface RecurringItemIn {
  kind: PayItemKind
  name: string
  amount: string
  taxable?: boolean
  reduces_taxable?: boolean
  relief_type?: 'insurance' | null
  from_month: string
  to_month?: string | null
}

export type LoanKind = 'loan' | 'advance'

export interface EmployeeLoan {
  id: number
  employee_id: number
  kind: LoanKind
  principal: string
  instalment: string
  opening_recovered: string
  start_month: string
  status: 'active' | 'cleared' | 'written_off' | string
  notes: string | null
  recovered: string
  balance: string
}

export interface EmployeeLoanIn {
  kind: LoanKind
  principal: string
  /** Required for a loan; an advance recovers in one go */
  instalment?: string | null
  start_month: string
  opening_recovered?: string
  notes?: string | null
}

export type PayrollRunKind = 'regular' | 'supplementary'
export type PayrollRunStatus = 'draft' | 'approved' | 'paid'

export interface PayrollRun {
  id: number
  year: number
  month: number
  kind: PayrollRunKind
  sequence: number
  status: PayrollRunStatus
  statutory_rate_id: number | null
  totals: Record<string, unknown> | null
  approved_at: string | null
  created_at: string
}

export interface PayrollRunIn {
  year: number
  month: number
  kind?: PayrollRunKind
}

export interface PayrollLineItem {
  id: number
  /** `statutory` rows (NSSF, SHIF, levy, PAYE) are calculated, never edited */
  kind: PayItemKind | 'statutory'
  code: string
  name: string
  amount: string
  taxable: boolean
  reduces_taxable: boolean
  source: string
  loan_id: number | null
  recurring_item_id: number | null
}

export interface PayrollLine {
  id: number
  employee_id: number
  /** Frozen copy of the employee at calculation time (full_name, number, pay_method, email, ...) */
  snapshot: Record<string, unknown>
  days_in_month: number | null
  days_worked: number | null
  basic: string
  gross: string
  taxable: string
  nssf: string
  shif: string
  levy: string
  paye: string
  total_deductions: string
  net: string
  skipped: boolean
  paid_at: string | null
  low_net_warning: boolean
  warnings: string[]
  items: PayrollLineItem[]
}

export interface PayrollRunDetail extends PayrollRun {
  lines: PayrollLine[]
}

export interface PayrollManualItemIn {
  kind: PayItemKind
  name: string
  amount: string
  taxable?: boolean
  reduces_taxable?: boolean
  relief_type?: 'insurance' | null
}

export interface MarkPaidIn {
  method?: PayMethod | null
  line_ids?: number[] | null
  reference?: string | null
}

export interface MarkPaidOut {
  marked: number
  already_paid: number
  run_status: PayrollRunStatus
}

/** POST /api/payroll/p9/email: what happened to each employee's P9 for the year. */
export interface P9EmailOut {
  queued: number
  /** Already has a pending or sent P9 email for the year. */
  skipped: number
  skipped_no_email: number
  sending_later: number
  /** Who was skipped for having no email address. */
  no_email: { employee_id: number; number: string | null; name: string }[]
}

export interface PayslipEmailOut {
  queued: number
  /** Lines that already had a payslip email (pending or sent); emailed again only with resend. */
  skipped: number
  skipped_no_email: number
  /** Of `queued`, how many the email job sends later (the first ones go out at once). */
  sending_later: number
}

export interface PayrollSummaryRow {
  month: number
  headcount: number
  gross: string
  nssf: string
  shif: string
  levy: string
  paye: string
  other_deductions: string
  net: string
  employer_nssf: string
  employer_levy: string
}

export interface PayrollPropertyRow extends Omit<PayrollSummaryRow, 'month'> {
  property_id: number | null
  property: string
}

export interface PayrollLoanRow {
  loan_id: number
  employee_id: number
  employee_number: string
  employee_name: string
  kind: LoanKind
  start_month: string
  principal: string
  instalment: string
  recovered: string
  balance: string
}

export interface PayeBand {
  /** null = the open top band */
  upto: string | null
  /** 0-1 fraction as a decimal string */
  rate: string
}

/** A statutory rate set (platform managed). Rates are 0-1 fractions with 5 decimals; amounts 2 decimals. */
export interface StatutoryRate {
  id: number
  effective_from: string
  paye_bands: PayeBand[]
  personal_relief: string
  disability_exemption: string
  nssf_rate: string
  nssf_lel: string
  nssf_uel: string
  shif_rate: string
  shif_min: string
  shif_cap: string | null
  levy_employee_rate: string
  levy_employer_rate: string
  pension_cap: string
  insurance_relief_rate: string
  insurance_relief_cap: string
  nssf_deductible: boolean
  shif_deductible: boolean
  levy_deductible: boolean
  notes: string | null
  rate_in_use: boolean
}

export type StatutoryRateIn = Omit<StatutoryRate, 'id' | 'rate_in_use' | 'notes'> & { notes?: string | null }

export interface EmployeeImportRowError {
  /** Template column, snake_case */
  field: string
  code: string
}

export interface EmployeeImportRow {
  line: number
  data: Record<string, string | null>
  errors: EmployeeImportRowError[]
  employee_id: number | null
  employee_number: string | null
}

export interface EmployeeImportSummary {
  rows: number
  valid: number
  invalid: number
  opening_ytd: number
  loans: number
  advances: number
  loan_balance: string
}

export interface EmployeeImport {
  id: number
  filename: string
  status: 'preview' | 'committed'
  created_at: string
  committed_at: string | null
  uploaded_by_name: string | null
  summary: EmployeeImportSummary
  rows: EmployeeImportRow[]
}

/** A company admin or staff login that HR can link to an employee (GET /hr/users). */
export interface LinkableUser {
  id: number
  full_name: string
  email: string
  employee_id: number | null
}

/** The employee linked to the signed-in user (GET /my/employee). */
export interface MyEmployee {
  id: number
  number: string
  full_name: string
}

/** One of the signed-in user's own payslips (GET /my/payslips). */
export interface MyPayslip {
  line_id: number
  run_id: number
  year: number
  month: number
  kind: 'regular' | 'supplementary'
  sequence: number
  gross: string
  net: string
}

// ---------------------------------------------------------------- expenses

export type ExpenseStatus = 'paid' | 'unpaid'
export type ExpensePayMethod = 'cash' | 'mpesa' | 'bank' | 'other'

/** A row of GET /api/expenses. */
export interface Expense {
  id: number
  expense_date: string
  category: string
  description: string
  amount: string
  property_id: number | null
  unit_id: number | null
  maintenance_request_id: number | null
  payee: string | null
  status: ExpenseStatus
  paid_on: string | null
  pay_method: ExpensePayMethod | null
  reference: string | null
  receipt_name: string | null
  voided_at: string | null
  void_reason: string | null
  created_by: number | null
  created_at: string
  property_name: string | null
  unit_label: string | null
  request_title: string | null
  has_receipt: boolean
  voided: boolean
}

/** The body of POST /api/expenses (PATCH takes any of these). Unpaid expenses carry no paid_on, pay_method or reference. */
export interface ExpenseIn {
  expense_date: string
  category: string
  description: string
  amount: string
  property_id: number | null
  unit_id: number | null
  maintenance_request_id: number | null
  payee: string | null
  status: ExpenseStatus
  paid_on?: string | null
  pay_method?: ExpensePayMethod | null
  reference?: string | null
}

/** GET /api/expenses: newest first, with totals that never count voided rows. */
export interface ExpenseList {
  rows: Expense[]
  total: string
  paid_total: string
  unpaid_total: string
}

/** GET /api/expenses/categories (staff_costs only while HR is off; cash_only ones stay out of the profit and loss). */
export interface ExpenseCategory {
  code: string
  label: string
  cash_only: boolean
}

/** A line of a financial statement: GET /api/reports/profit-loss and /cashflow. */
export interface FinanceLine {
  code: string
  label: string
  amount: string
}

export interface ProfitLoss {
  date_from: string
  date_to: string
  income: FinanceLine[]
  income_total: string
  expenses: FinanceLine[]
  staff: FinanceLine[]
  costs_total: string
  /** Signed: negative is a loss. */
  net: string
  /** Percent of income, e.g. "39.81"; null when income is zero or negative. */
  margin_pct: string | null
  warnings: string[]
}

export interface Cashflow {
  date_from: string
  date_to: string
  money_in: FinanceLine[]
  in_total: string
  money_out: FinanceLine[]
  out_total: string
  net_movement: string
  /** Null with no recorded balance, a property filter, or a balance dated after the period starts. */
  opening: string | null
  closing: string | null
  /** Memo: what tenants hold with us today. */
  deposits_held: string
  notes: string[]
}
