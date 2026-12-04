import { Center, Loader } from '@mantine/core'
import { Navigate, Outlet } from 'react-router-dom'
import { useAuth } from './AuthProvider'

export function RequirePlatformAdmin() {
  const { me, loading } = useAuth()
  if (loading) {
    return (
      <Center h="100vh">
        <Loader />
      </Center>
    )
  }
  if (!me) return <Navigate to="/login" replace />
  if (!me.user.is_platform_admin) return <Navigate to="/properties" replace />
  return <Outlet />
}
