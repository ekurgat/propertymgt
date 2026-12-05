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
