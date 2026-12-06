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
import { PortalShell } from './layout/PortalShell'
import { homePath } from './auth/home'
import { PortalInvoicesPage } from './pages/portal/PortalInvoicesPage'
import { PortalOverviewPage } from './pages/portal/PortalOverviewPage'
import { PortalPaymentsPage } from './pages/portal/PortalPaymentsPage'
import { PortalWaterPage } from './pages/portal/PortalWaterPage'
import { PortalRequestsPage } from './pages/portal/PortalRequestsPage'
import { MaintenancePage } from './pages/maintenance/MaintenancePage'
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
import { PlatformDashboardPage } from './pages/platform/PlatformDashboardPage'
import { PropertiesPage } from './pages/properties/PropertiesPage'
import { PropertyDetailPage } from './pages/properties/PropertyDetailPage'
import { CompanySettingsPage } from './pages/settings/CompanySettingsPage'
import { ImportPage } from './pages/settings/ImportPage'
import { MpesaSettingsPage } from './pages/settings/MpesaSettingsPage'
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
  return <Navigate to={homePath(me)} replace />
}

const SHELL_PREFIXES = ['/dashboard', '/properties', '/tenants', '/readings', '/billing', '/invoices', '/payments', '/maintenance', '/reports', '/settings', '/platform', '/portal']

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
            <Route path="/platform" element={<PlatformDashboardPage />} />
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
            <Route path="/settings/import" element={<ImportPage />} />
            <Route path="/settings/mpesa" element={<MpesaSettingsPage />} />
            <Route path="/payments" element={<PaymentsPage />} />
            <Route path="/payments/statements/:id" element={<StatementPage />} />
            <Route path="/maintenance" element={<MaintenancePage />} />
            <Route path="/reports" element={<ReportsPage />} />
          </Route>
        </Route>
        <Route element={<RequireAuth area="portal" />}>
          <Route element={<PortalShell />}>
            <Route path="/portal" element={<PortalOverviewPage />} />
            <Route path="/portal/invoices" element={<PortalInvoicesPage />} />
            <Route path="/portal/payments" element={<PortalPaymentsPage />} />
            <Route path="/portal/water" element={<PortalWaterPage />} />
            <Route path="/portal/requests" element={<PortalRequestsPage />} />
          </Route>
        </Route>
        <Route path="*" element={<Home />} />
      </Routes>
    </>
  )
}
