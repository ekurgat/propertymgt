import type { ImportErrorCode, ImportRowError } from '../../api/types'

/** Served with the session cookie, so a plain download link works. */
export const TEMPLATE_URL = '/api/imports/template.csv'

/** Template columns (the backend's order) and how the page names them. */
export const COLUMN_LABELS: Record<string, string> = {
  property: 'Property',
  location: 'Location',
  unit: 'Unit',
  unit_type: 'Unit type',
  default_rent: 'Default rent',
  meter_number: 'Meter number',
  tenant_title: 'Title',
  tenant_name: 'Tenant name',
  email: 'Email',
  phone: 'Phone',
  id_number: 'ID number',
  start_date: 'Start date',
  monthly_rent: 'Monthly rent',
  deposit_held: 'Deposit held',
  opening_balance: 'Opening balance',
  last_reading: 'Last reading',
  last_reading_date: 'Last reading date',
  account_number: 'Account number',
  internet: 'Internet',
  service_charge: 'Service charge',
  garbage: 'Garbage',
}

export const ERROR_LABELS: Record<ImportErrorCode, string> = {
  required: 'required',
  invalid_date: 'not a date (use YYYY-MM-DD or DD/MM/YYYY)',
  date_in_future: 'in the future',
  invalid_amount: 'not a valid amount',
  negative_amount: 'cannot be negative',
  invalid_unit_type: 'not a unit type (e.g. studio, two_bedroom, shop)',
  invalid_email: 'not a valid email',
  property_archived: 'property is archived',
  unit_archived: 'unit is archived',
  unit_occupied: 'unit already has an active tenant',
  tenancy_overlap: "before the previous tenant's move-out",
  unit_repeated_in_file: 'unit appears on an earlier row',
  duplicate_account_number: 'already used by another tenancy',
  account_repeated_in_file: 'used on an earlier row',
  invalid_account_number: 'use 1–20 letters, digits or hyphens',
  email_name_mismatch: 'this email belongs to a tenant with another name',
  reading_exists: 'a different reading is recorded on that date',
  reading_below_previous: 'lower than the previous reading',
  reading_above_next: 'higher than a later reading',
}

/** "Start date: in the future" */
export function rowErrorText(e: ImportRowError): string {
  return `${COLUMN_LABELS[e.field] ?? e.field}: ${ERROR_LABELS[e.code] ?? e.code}`
}

/** Every query a commit or rollback changes. */
export const IMPORT_AFFECTED_KEYS = ['imports', 'properties', 'property', 'units', 'tenants', 'tenant', 'tenancy', 'readings-grid', 'dashboard', 'reports']
