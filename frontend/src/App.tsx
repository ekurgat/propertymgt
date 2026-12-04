import { ActionIcon, useComputedColorScheme, useMantineColorScheme } from '@mantine/core'
import { IconMoon, IconSun } from '@tabler/icons-react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth/AuthProvider'
import { RequireAuth } from './auth/RequireAuth'
import { AcceptInvitePage } from './pages/auth/AcceptInvitePage'
import { ForgotPasswordPage } from './pages/auth/ForgotPasswordPage'
import { LoginPage } from './pages/auth/LoginPage'
import { ResetPasswordPage } from './pages/auth/ResetPasswordPage'
import { SignupPage } from './pages/auth/SignupPage'
import { PendingApprovalPage } from './pages/PendingApprovalPage'
import { PlatformPlaceholder } from './pages/PlatformPlaceholder'
import { PropertiesPlaceholder } from './pages/PropertiesPlaceholder'

function ColorSchemeToggle() {
  const { setColorScheme } = useMantineColorScheme()
  const computed = useComputedColorScheme('light', { getInitialValueInEffect: true })
  return (
    <ActionIcon
      variant="default"
      size="lg"
      aria-label="Toggle color scheme"
      onClick={() => setColorScheme(computed === 'light' ? 'dark' : 'light')}
      style={{ position: 'fixed', top: 12, right: 12, zIndex: 100 }}
    >
      {computed === 'light' ? <IconMoon size={18} /> : <IconSun size={18} />}
    </ActionIcon>
  )
}

function Home() {
  const { me, loading } = useAuth()
  if (loading) return null
  return <Navigate to={me ? '/properties' : '/login'} replace />
}

export default function App() {
  return (
    <>
      <ColorSchemeToggle />
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/signup" element={<SignupPage />} />
        <Route path="/invite/:token" element={<AcceptInvitePage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password/:token" element={<ResetPasswordPage />} />
        <Route path="/pending" element={<PendingApprovalPage />} />
        <Route path="/suspended" element={<PendingApprovalPage status="suspended" />} />
        <Route path="/platform/companies" element={<PlatformPlaceholder />} />
        <Route element={<RequireAuth />}>
          <Route path="/properties" element={<PropertiesPlaceholder />} />
        </Route>
        <Route path="*" element={<Home />} />
      </Routes>
    </>
  )
}
