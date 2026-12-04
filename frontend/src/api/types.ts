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
