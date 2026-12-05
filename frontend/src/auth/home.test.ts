import { describe, expect, it } from 'vitest'
import type { MeOut, MembershipRole } from '../api/types'
import { homePath } from './home'

function me(roles: MembershipRole[] | null, admin = false): MeOut {
  return {
    user: { id: 1, email: 'a@b.co', full_name: 'A', is_platform_admin: admin },
    companies: roles ? [{ id: 5, name: 'Co', role: roles[0], roles, status: 'active' }] : [],
    active_company_id: roles ? 5 : null,
  }
}

describe('homePath (login, accept-invite and company switch land here)', () => {
  it('tenant-only -> /portal', () => expect(homePath(me(['tenant']))).toBe('/portal'))
  it('staff + tenant -> /dashboard', () => expect(homePath(me(['company_staff', 'tenant']))).toBe('/dashboard'))
  it('admin -> /dashboard', () => expect(homePath(me(['company_admin']))).toBe('/dashboard'))
  it('platform admin without a company -> /platform/companies', () => expect(homePath(me(null, true))).toBe('/platform/companies'))
  it('no company -> /no-access', () => expect(homePath(me(null))).toBe('/no-access'))
})
