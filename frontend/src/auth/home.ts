import type { CompanyMembership, MeOut } from '../api/types'

/** The active company's membership, if the user has one. */
export function activeMembership(me: MeOut): CompanyMembership | undefined {
  return me.companies.find((c) => c.id === me.active_company_id)
}

/** A membership whose highest role is tenant: portal only, no back office. */
export const isTenantOnly = (m: CompanyMembership | undefined) => m?.role === 'tenant'

/** Holds the tenant role (alone or beside a staff role): may open the portal. */
export const hasTenantRole = (m: CompanyMembership | undefined) => Boolean(m?.roles.includes('tenant'))

/** Where a signed-in user lands: the portal for a tenant-only role, else the back office. */
export function homePath(me: MeOut): string {
  const active = activeMembership(me)
  if (!active) return me.user.is_platform_admin ? '/platform/companies' : '/no-access'
  return isTenantOnly(active) ? '/portal' : '/dashboard'
}
