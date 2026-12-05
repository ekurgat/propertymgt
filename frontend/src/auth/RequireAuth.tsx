import { Center, Loader } from '@mantine/core'
import { Navigate, Outlet } from 'react-router-dom'
import { useAuth } from './AuthProvider'
import { activeMembership, hasTenantRole, isTenantOnly } from './home'

/**
 * Guards a signed-in area of the active company.
 * `staff` (default): the back office; a tenant-only role is sent to the portal.
 * `portal`: the tenant portal; it needs the tenant role among `roles`, else back to the dashboard.
 */
export function RequireAuth({ area = 'staff' }: { area?: 'staff' | 'portal' }) {
  const { me, loading } = useAuth()
  if (loading) {
    return (
      <Center h="100vh">
        <Loader />
      </Center>
    )
  }
  if (!me) return <Navigate to="/login" replace />
  const active = activeMembership(me)
  if (!active) {
    if (me.user.is_platform_admin) return <Navigate to="/platform/companies" replace />
    return <Navigate to="/no-access" replace />
  }
  if (active.status === 'pending') return <Navigate to="/pending" replace />
  if (active.status !== 'active') return <Navigate to="/suspended" replace />
  if (area === 'staff' && isTenantOnly(active)) return <Navigate to="/portal" replace />
  if (area === 'portal' && !hasTenantRole(active)) return <Navigate to="/dashboard" replace />
  return <Outlet />
}
