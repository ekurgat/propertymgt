import { ActionIcon, useComputedColorScheme, useMantineColorScheme } from '@mantine/core'
import { IconMoon, IconSun } from '@tabler/icons-react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { useAuth } from './auth/AuthProvider'
import { RequireAuth } from './auth/RequireAuth'
import { AcceptInvitePage } from './pages/auth/AcceptInvitePage'
import { ForgotPasswordPage } from './pages/auth/ForgotPasswordPage'
import { LoginPage } from './pages/auth/LoginPage'
import { ResetPasswordPage } from './pages/auth/ResetPasswordPage'
import { SignupPage } from './pages/auth/SignupPage'
import { PendingApprovalPage } from './pages/PendingApprovalPage'
import { RequirePlatformAdmin } from './auth/RequirePlatformAdmin'
import { BackOfficeShell } from './layout/BackOfficeShell'
import { DashboardPage } from './pages/dashboard/DashboardPage'
import { PaymentsPage } from './pages/payments/PaymentsPage'
import { StatementPage } from './pages/payments/StatementPage'
import { ReportsPage } from './pages/reports/ReportsPage'
import { BillingRunPage } from './pages/billing/BillingRunPage'
import { BillingRunsPage } from './pages/billing/BillingRunsPage'
import { InvoiceDetailPage } from './pages/invoices/InvoiceDetailPage'
import { InvoicesPage } from './pages/invoices/InvoicesPage'
import { ReadingsPage } from './pages/readings/ReadingsPage'
import { CompaniesPage } from './pages/platform/CompaniesPage'
import { PropertiesPage } from './pages/properties/PropertiesPage'
import { PropertyDetailPage } from './pages/properties/PropertyDetailPage'
import { CompanySettingsPage } from './pages/settings/CompanySettingsPage'
import { StaffPage } from './pages/settings/StaffPage'
import { EnrolTenantPage } from './pages/tenants/EnrolTenantPage'
import { TenantDetailPage } from './pages/tenants/TenantDetailPage'
import { TenantsPage } from './pages/tenants/TenantsPage'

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
  if (!me) return <Navigate to="/login" replace />
  const hasCompany = me.companies.some((c) => c.id === me.active_company_id)
  return <Navigate to={!hasCompany && me.user.is_platform_admin ? '/platform/companies' : '/dashboard'} replace />
}

const SHELL_PREFIXES = ['/dashboard', '/properties', '/tenants', '/readings', '/billing', '/invoices', '/payments', '/reports', '/settings', '/platform']

export default function App() {
  const { pathname } = useLocation()
  const inShell = SHELL_PREFIXES.some((p) => pathname.startsWith(p))
  return (
    <>
      {!inShell && <ColorSchemeToggle />}
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/signup" element={<SignupPage />} />
        <Route path="/invite/:token" element={<AcceptInvitePage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password/:token" element={<ResetPasswordPage />} />
        <Route path="/pending" element={<PendingApprovalPage />} />
        <Route path="/no-access" element={<PendingApprovalPage status="no_access" />} />
        <Route path="/suspended" element={<PendingApprovalPage status="suspended" />} />
        <Route element={<RequirePlatformAdmin />}>
          <Route element={<BackOfficeShell />}>
            <Route path="/platform/companies" element={<CompaniesPage />} />
          </Route>
        </Route>
        <Route element={<RequireAuth />}>
          <Route element={<BackOfficeShell />}>
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route path="/properties" element={<PropertiesPage />} />
            <Route path="/properties/:id" element={<PropertyDetailPage />} />
            <Route path="/tenants" element={<TenantsPage />} />
            <Route path="/tenants/new" element={<EnrolTenantPage />} />
            <Route path="/tenants/:id" element={<TenantDetailPage />} />
            <Route path="/readings" element={<ReadingsPage />} />
            <Route path="/billing" element={<BillingRunsPage />} />
            <Route path="/billing/:id" element={<BillingRunPage />} />
            <Route path="/invoices" element={<InvoicesPage />} />
            <Route path="/invoices/:id" element={<InvoiceDetailPage />} />
            <Route path="/settings/company" element={<CompanySettingsPage />} />
            <Route path="/settings/staff" element={<StaffPage />} />
            <Route path="/payments" element={<PaymentsPage />} />
            <Route path="/payments/statements/:id" element={<StatementPage />} />
            <Route path="/reports" element={<ReportsPage />} />
          </Route>
        </Route>
        <Route path="*" element={<Home />} />
      </Routes>
    </>
  )
}
