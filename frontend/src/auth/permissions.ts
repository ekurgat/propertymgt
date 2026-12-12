import { useQuery } from '@tanstack/react-query'
import { useCallback, useMemo } from 'react'
import { api } from '../api/client'
import type { PermissionKey } from '../api/types'
import { useAuth } from './AuthProvider'
import { activeMembership } from './home'

/**
 * What the signed-in user may do in the active company. A company admin may do everything;
 * company staff hold their role's permissions (GET /roles/mine); a tenant holds none.
 * `ready` is false while a staff member's permissions are still loading.
 */
export function usePermissions() {
  const { me } = useAuth()
  const active = me ? activeMembership(me) : undefined
  const isAdmin = Boolean(active?.roles.includes('company_admin'))
  const isStaff = Boolean(active?.roles.includes('company_staff'))
  const needsFetch = Boolean(active) && active?.status === 'active' && !isAdmin && isStaff
  const query = useQuery({
    queryKey: ['my-permissions', active?.id ?? null],
    queryFn: () => api<{ permissions: PermissionKey[] }>('/roles/mine'),
    enabled: needsFetch,
    staleTime: 60_000,
  })
  const held = useMemo(() => new Set<string>(query.data?.permissions ?? []), [query.data])
  const can = useCallback((permission: PermissionKey) => isAdmin || held.has(permission), [isAdmin, held])
  return { can, isAdmin, ready: !needsFetch || query.isSuccess || query.isError }
}
