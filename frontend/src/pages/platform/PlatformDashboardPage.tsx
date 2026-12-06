import { Box, Button, SimpleGrid, Text } from '@mantine/core'
import { BarChart } from '@mantine/charts'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import type { PlatformDashboard } from '../../api/types'
import { formatDate, formatDateTime, formatMonth } from '../../dates'
import { CardLink, Dash, DataTable, EmptyState, Money, PageHeader, RowKey, SectionCard, StatCard, StatusBadge, TableSkeleton, type DataColumn } from '../../ui'

type CompanyRow = PlatformDashboard['by_company'][number]

const pct = (part: number, whole: number) => (whole > 0 ? Math.round((part / whole) * 100) : 0)

/** The super admin's landing page: how many companies are enrolled and how much they use TenMS. */
export function PlatformDashboardPage() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ['platform-dashboard'],
    queryFn: () => api<PlatformDashboard>('/platform/dashboard'),
  })

  const columns: DataColumn<CompanyRow>[] = [
    { key: 'name', label: 'Company', render: (c) => <RowKey>{c.name}</RowKey> },
    { key: 'status', label: 'Status', render: (c) => <StatusBadge status={c.status} /> },
    { key: 'admin', label: 'Admin', hideOnMobile: true, render: (c) => c.admin_email ?? <Dash /> },
    { key: 'properties', label: 'Properties', numeric: true, render: (c) => c.properties },
    { key: 'units', label: 'Units let', numeric: true, render: (c) => `${c.occupied} / ${c.units}` },
    { key: 'staff', label: 'Staff', numeric: true, render: (c) => c.staff_users },
    { key: 'collected', label: 'Collected this month', numeric: true, render: (c) => <Money value={c.collected_this_month} /> },
    { key: 'joined', label: 'Signed up', numeric: true, render: (c) => formatDate(c.created_at) },
    { key: 'active', label: 'Last activity', numeric: true, hideOnMobile: true, render: (c) => (c.last_activity ? formatDateTime(c.last_activity) : <Dash />) },
  ]

  if (isError) return <EmptyState title="Could not load the platform dashboard" description="Refresh the page to try again." />

  const c = data?.companies
  const t = data?.totals
  return (
    <>
      <PageHeader
        title="Platform overview"
        description={data ? `Every company on TenMS, as at ${formatDate(data.as_at)}.` : 'Every company on TenMS.'}
        actions={
          <Button component={Link} to="/platform/companies" variant="default">
            Manage companies
          </Button>
        }
      />
      {isLoading || !data || !c || !t ? (
        <SectionCard flush>
          <TableSkeleton rows={6} cols={6} />
        </SectionCard>
      ) : (
        <>
          <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }} spacing="sm" mb="sm">
            <StatCard
              label="Companies enrolled"
              value={c.total}
              hint={`${c.active} active · ${c.suspended} suspended · ${c.new_this_month} new this month`}
            />
            <StatCard
              label="Awaiting approval"
              value={c.pending}
              accent={c.pending > 0 ? 'orange' : undefined}
              hint={c.pending > 0 ? 'Sign-ups waiting for you' : 'Nothing waiting'}
              action={c.pending > 0 ? <CardLink to="/platform/companies">Review</CardLink> : undefined}
            />
            <StatCard
              label="Units managed"
              value={t.units}
              progress={{ value: pct(t.occupied, t.units), label: 'Units let' }}
              hint={`${t.occupied} let (${pct(t.occupied, t.units)}%) in ${t.properties} properties`}
            />
            <StatCard
              label="Collected this month"
              value={<Money value={t.collected_this_month} />}
              tone="credit"
              hint={`${t.payments_this_month} payments across all companies`}
            />
            <StatCard label="Active tenancies" value={t.active_tenancies} hint={`${t.portal_tenants} tenants with portal access`} />
            <StatCard label="Staff users" value={t.staff_users} hint="Company admins and staff" />
            <StatCard label="Open maintenance" value={t.open_maintenance} hint="Open or in progress, all companies" />
            <StatCard label="Properties" value={t.properties} hint="Active properties, all companies" />
          </SimpleGrid>

          <SimpleGrid cols={{ base: 1, md: 3 }} spacing="sm" mb="sm">
            <Box className="tenms-span-2">
            <SectionCard title="Sign-ups" description="New companies per month, last 12 months.">
              <div aria-hidden>
                <BarChart
                  h={180}
                  data={data.signups_by_month.map((m) => ({ month: formatMonth(m.month).slice(0, 3), signups: m.signups }))}
                  dataKey="month"
                  series={[{ name: 'signups', label: 'Sign-ups', color: 'var(--tenms-chart-collected)' }]}
                  barProps={{ radius: [3, 3, 0, 0], maxBarSize: 28 }}
                  barChartProps={{ accessibilityLayer: false }}
                  yAxisProps={{ allowDecimals: false, width: 28 }}
                  gridAxis="y"
                  strokeDasharray="0"
                  tickLine="none"
                />
              </div>
              <Text size="xs" c="dimmed" mt={4}>
                {data.signups_by_month.reduce((s, m) => s + m.signups, 0)} sign-ups in the last 12 months.
              </Text>
            </SectionCard>
            </Box>
            <SectionCard title="Waiting for approval" description="Oldest first." flush>
              {data.pending.length === 0 ? (
                <EmptyState title="No sign-ups waiting" />
              ) : (
                <DataTable
                  caption="Companies waiting for approval"
                  layout="stacked"
                  pageSize={0}
                  rows={data.pending}
                  rowKey={(p) => p.id}
                  columns={[
                    { key: 'name', label: 'Company', render: (p) => <RowKey>{p.name}</RowKey> },
                    { key: 'admin', label: 'Admin', render: (p) => p.admin_email ?? <Dash /> },
                    { key: 'date', label: 'Signed up', render: (p) => formatDate(p.created_at) },
                  ]}
                />
              )}
            </SectionCard>
          </SimpleGrid>

          <SectionCard title="Companies" description="Usage per company, most units first." flush>
            {data.by_company.length === 0 ? (
              <EmptyState title="No companies yet" />
            ) : (
              <DataTable caption="Companies and their usage" minWidth={900} rows={data.by_company} rowKey={(r) => r.id} columns={columns} />
            )}
          </SectionCard>
        </>
      )}
    </>
  )
}
