import { ActionIcon, useComputedColorScheme, useMantineColorScheme } from '@mantine/core'
import { IconMoon, IconSun } from '@tabler/icons-react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { useAuth } from './auth/AuthProvider'
import { RequireAuth } from './auth/RequireAuth'
import { RequirePerm } from './auth/RequirePerm'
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
import { InboxPage } from './pages/inbox/InboxPage'
import { EmployeeDetailPage } from './pages/hr/EmployeeDetailPage'
import { MyPayslipsPage } from './pages/hr/MyPayslipsPage'
import { EmployeesPage } from './pages/hr/EmployeesPage'
import { PayrollRunPage } from './pages/payroll/PayrollRunPage'
import { PayrollRunsPage } from './pages/payroll/PayrollRunsPage'
import { CompaniesPage } from './pages/platform/CompaniesPage'
import { PlatformBillingPage } from './pages/platform/PlatformBillingPage'
import { StatutoryRatesPage } from './pages/platform/StatutoryRatesPage'
import { PlatformDashboardPage } from './pages/platform/PlatformDashboardPage'
import { PropertiesPage } from './pages/properties/PropertiesPage'
import { PropertyDetailPage } from './pages/properties/PropertyDetailPage'
import { CompanySettingsPage } from './pages/settings/CompanySettingsPage'
import { ImportPage } from './pages/settings/ImportPage'
import { MpesaSettingsPage } from './pages/settings/MpesaSettingsPage'
import { RolesPage } from './pages/settings/RolesPage'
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

const SHELL_PREFIXES = ['/dashboard', '/properties', '/tenants', '/readings', '/billing', '/invoices', '/payments', '/maintenance', '/reports', '/settings', '/inbox', '/hr', '/payroll', '/platform', '/portal']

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
            <Route path="/platform/billing" element={<PlatformBillingPage />} />
            <Route path="/platform/statutory" element={<StatutoryRatesPage />} />
          </Route>
        </Route>
        <Route element={<RequireAuth />}>
          <Route element={<BackOfficeShell />}>
            <Route path="/dashboard" element={<RequirePerm perm="dashboard.view" redirect="/properties"><DashboardPage /></RequirePerm>} />
            <Route path="/properties" element={<PropertiesPage />} />
            <Route path="/properties/:id" element={<PropertyDetailPage />} />
            <Route path="/tenants" element={<RequirePerm perm="tenants.view"><TenantsPage /></RequirePerm>} />
            <Route path="/tenants/new" element={<RequirePerm perm="tenants.manage"><EnrolTenantPage /></RequirePerm>} />
            <Route path="/tenants/:id" element={<RequirePerm perm="tenants.view"><TenantDetailPage /></RequirePerm>} />
            <Route path="/readings" element={<RequirePerm perm="readings.view"><ReadingsPage /></RequirePerm>} />
            <Route path="/billing" element={<RequirePerm perm="billing.view"><BillingRunsPage /></RequirePerm>} />
            <Route path="/billing/:id" element={<RequirePerm perm="billing.view"><BillingRunPage /></RequirePerm>} />
            <Route path="/invoices" element={<RequirePerm perm="billing.view"><InvoicesPage /></RequirePerm>} />
            <Route path="/invoices/:id" element={<RequirePerm perm="billing.view"><InvoiceDetailPage /></RequirePerm>} />
            <Route path="/inbox" element={<InboxPage />} />
            <Route path="/hr/employees" element={<RequirePerm perm="hr.view"><EmployeesPage /></RequirePerm>} />
            <Route path="/hr/employees/:id" element={<RequirePerm perm="hr.view"><EmployeeDetailPage /></RequirePerm>} />
            <Route path="/hr/my-payslips" element={<MyPayslipsPage />} />
            <Route path="/payroll" element={<RequirePerm perm="payroll.view"><PayrollRunsPage /></RequirePerm>} />
            <Route path="/payroll/runs/:id" element={<RequirePerm perm="payroll.view"><PayrollRunPage /></RequirePerm>} />
            <Route path="/settings/company" element={<CompanySettingsPage />} />
            <Route path="/settings/staff" element={<StaffPage />} />
            <Route path="/settings/roles" element={<RequirePerm perm="settings.roles"><RolesPage /></RequirePerm>} />
            <Route path="/settings/import" element={<ImportPage />} />
            <Route path="/settings/mpesa" element={<MpesaSettingsPage />} />
            <Route path="/payments" element={<RequirePerm perm="payments.view"><PaymentsPage /></RequirePerm>} />
            <Route path="/payments/statements/:id" element={<RequirePerm perm="payments.record"><StatementPage /></RequirePerm>} />
            <Route path="/maintenance" element={<RequirePerm perm={['maintenance.view', 'expenses.view']}><MaintenancePage /></RequirePerm>} />
            <Route path="/reports" element={<RequirePerm perm="reports.view"><ReportsPage /></RequirePerm>} />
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
