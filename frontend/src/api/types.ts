export interface UserOut {
  id: number
  email: string
  full_name: string
  is_platform_admin: boolean
}

export interface CompanyMembership {
  id: number
  name: string
  role: string
  status: string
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
}

export interface StaffMember {
  membership_id: number
  user_id: number
  full_name: string
  email: string
  role: string
  is_active: boolean
}

export interface StaffInvitation {
  invitation_id: number
  email: string
  full_name: string | null
  role: string
  expires_at: string
}

export interface PlatformCompany {
  id: number
  name: string
  status: string
  email: string | null
  phone: string | null
  created_at: string
  admin_email: string | null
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
}
