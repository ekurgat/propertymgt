import { Center, Loader } from '@mantine/core'
import { Navigate, Outlet } from 'react-router-dom'
import { useAuth } from './AuthProvider'

export function RequireAuth() {
  const { me, loading } = useAuth()
  if (loading) {
    return (
      <Center h="100vh">
        <Loader />
      </Center>
    )
  }
  if (!me) return <Navigate to="/login" replace />
  const active = me.companies.find((c) => c.id === me.active_company_id)
  if (!active) {
    if (me.user.is_platform_admin) return <Navigate to="/platform/companies" replace />
    return <Navigate to="/no-access" replace />
  }
  if (active.status === 'pending') return <Navigate to="/pending" replace />
  if (active.status !== 'active') return <Navigate to="/suspended" replace />
  return <Outlet />
}
