import { Alert, Anchor, Box, SimpleGrid, Skeleton, Stack, Table, Text, VisuallyHidden } from '@mantine/core'
import { BarChart } from '@mantine/charts'
import { IconCash } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import type { BillingRunSummary, Dashboard, PaymentRow } from '../../api/types'
import { formatDate, formatMonth } from '../../dates'
import { formatKsh, fromCents, toCents } from '../../format'
import { DataTable, EmptyState, Money, PageHeader, RowKey, SectionCard, StatCard, StatusBadge, type DataColumn } from '../../ui'
import { InvoiceLink } from '../payments/PaymentsPage'
import { methodLabel } from '../payments/payments'

const recentColumns: DataColumn<PaymentRow>[] = [
  { key: 'reference', label: 'Reference', render: (p) => <RowKey>{p.reference ?? methodLabel(p.method)}</RowKey> },
  { key: 'date', label: 'Paid', render: (p) => formatDate(p.paid_at) },
  {
    key: 'tenant',
    label: 'Tenant',
    render: (p) =>
      p.tenant_id ? (
        <Anchor component={Link} to={`/tenants/${p.tenant_id}`} inherit>
          {p.tenant_name}
        </Anchor>
      ) : (
        <Text span c="dimmed" inherit>
          Suspense{p.account_ref && ` · typed ${p.account_ref}`}
        </Text>
      ),
  },
  { key: 'invoice', label: 'Invoice', hideOnMobile: true, render: (p) => <InvoiceLink p={p} /> },
  { key: 'status', label: 'Status', render: (p) => <StatusBadge status={p.status} /> },
  { key: 'amount', label: 'Amount', numeric: true, render: (p) => <Money value={p.amount} /> },
]

/** Whole percent of part / whole using integers (no float money maths). */
function percent(part: number, whole: number): number | null {
  return whole > 0 ? Math.round((part * 100) / whole) : null
}

/** Compact axis tick from cents: "KSh 120k", "KSh 1.2M". Display only. */
function tick(cents: number): string {
  const ksh = Math.round(cents / 100)
  if (ksh >= 1_000_000) {
    const tenths = Math.round(ksh / 100_000)
    return `${Math.floor(tenths / 10)}${tenths % 10 ? `.${tenths % 10}` : ''}M`
  }
  if (ksh >= 1_000) return `${Math.round(ksh / 1_000)}k`
  return String(ksh)
}

const shortMonth = (iso: string) => formatMonth(iso).replace(/^(\w{3})\w*/, '$1')

function CollectionsChart({ months }: { months: Dashboard['collections_by_month'] }) {
  // Bars are plotted in cents (integers); labels are formatted from cents, never from floats.
  const data = months.map((m) => ({ month: shortMonth(m.month), billed: toCents(m.billed), collected: toCents(m.collected) }))
  return (
    <>
      <Box aria-hidden data-testid="collections-chart">
        <BarChart
          h={260}
          data={data}
          dataKey="month"
          series={[
            { name: 'billed', label: 'Billed', color: 'var(--tenms-chart-billed)' },
            { name: 'collected', label: 'Collected', color: 'var(--tenms-chart-collected)' },
          ]}
          withLegend
          legendProps={{ verticalAlign: 'top', height: 36 }}
          barProps={{ radius: [2, 2, 0, 0] }}
          // No keyboard layer: the chart is aria-hidden; the hidden table carries the figures.
          barChartProps={{ barGap: 2, accessibilityLayer: false }}
          valueFormatter={(v) => formatKsh(fromCents(v))}
          yAxisProps={{ tickFormatter: tick, width: 48 }}
          gridAxis="y"
          strokeDasharray="0"
          tickLine="none"
        />
      </Box>
      <VisuallyHidden>
        <Table>
          <caption>Billed and collected by month</caption>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Month</Table.Th>
              <Table.Th>Billed</Table.Th>
              <Table.Th>Collected</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {months.map((m) => (
              <Table.Tr key={m.month}>
                <Table.Td>{formatMonth(m.month)}</Table.Td>
                <Table.Td>{formatKsh(m.billed)}</Table.Td>
                <Table.Td>{formatKsh(m.collected)}</Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </VisuallyHidden>
    </>
  )
}

export function DashboardPage() {
  const { data: d, isLoading, isError } = useQuery({ queryKey: ['dashboard'], queryFn: () => api<Dashboard>('/dashboard') })
  // The draft run waiting to be issued, if any: the dashboard points at the next step of the cycle.
  const { data: runs } = useQuery({ queryKey: ['billing-runs'], queryFn: () => api<BillingRunSummary[]>('/billing-runs') })
  const draftRun = runs?.find((r) => r.status === 'draft')
  const header = <PageHeader title="Dashboard" description="This month's collections, what is owed and what needs attention, in Nairobi dates." />
  if (isError)
    return (
      <>
        {header}
        <Alert color="red" variant="light">
          Could not load the dashboard.
        </Alert>
      </>
    )
  if (isLoading || !d)
    return (
      <>
        {header}
        <Stack gap="lg">
          <Skeleton height={200} />
          <Skeleton height={300} />
        </Stack>
      </>
    )

  const occupancyPct = percent(d.occupancy.occupied, d.occupancy.total)
  const arrears = toCents(d.arrears_total)
  return (
    <>
      {header}
      <Stack gap="lg">
        <SimpleGrid cols={{ base: 1, xs: 2, md: 3 }} spacing={{ base: 'md', sm: 'lg' }}>
          <StatCard
            label="Collected this month"
            value={<Money value={d.collected_this_month} />}
            // Not a collection rate: payments include deposits and earlier balances, billed is new charges only
            hint="Payments received this month, including deposits and earlier balances"
          />
          <StatCard
            label="Billed this month"
            value={<Money value={d.billed_this_month} />}
            hint={
              draftRun ? (
                <Anchor component={Link} to={`/billing/${draftRun.id}`} inherit>
                  {formatMonth(draftRun.period)} run is a draft: review and issue
                </Anchor>
              ) : (
                'New charges on issued invoices, deposits excluded'
              )
            }
          />
          <StatCard
            label="Arrears"
            value={<Money value={d.arrears_total} />}
            tone={arrears > 0 ? 'debit' : 'default'}
            hint={
              <Anchor component={Link} to="/reports?tab=arrears" inherit>
                Owed by active tenants, by age
              </Anchor>
            }
          />
          <StatCard
            label="Occupancy"
            value={`${d.occupancy.occupied} of ${d.occupancy.total}`}
            hint={occupancyPct === null ? 'No active units yet' : `${occupancyPct}% of units let`}
          />
          <StatCard
            label="Unmatched payments"
            value={d.unmatched_payments.count}
            hint={
              d.unmatched_payments.count > 0 ? (
                <Anchor component={Link} to="/payments?tab=suspense" inherit>
                  <Money value={d.unmatched_payments.amount} /> in Suspense to assign
                </Anchor>
              ) : (
                'Suspense is clear'
              )
            }
          />
          <StatCard label="Next billing date" value={formatDate(d.next_billing_date)} hint={
              <Anchor component={Link} to="/billing" inherit>
                Generate the run from Billing
              </Anchor>
            }
          />
        </SimpleGrid>
        <SectionCard title="Collections" description="Billed against collected, last 6 months.">
          <CollectionsChart months={d.collections_by_month} />
          <Text size="xs" c="dimmed" mt="xs">
            Collected counts every payment received in the month, including deposits and arrears; billed counts new charges.
          </Text>
        </SectionCard>
        <SectionCard
          flush
          title="Recent payments"
          actions={
            <Anchor component={Link} to="/payments" size="sm">
              All payments
            </Anchor>
          }
        >
          {d.recent_payments.length ? (
            <DataTable caption="Recent payments" minWidth={640} rows={d.recent_payments} rowKey={(p) => p.id} columns={recentColumns} />
          ) : (
            <EmptyState
              icon={<IconCash size={20} stroke={1.75} />}
              title="No payments yet"
              description="Payments appear here as they are recorded or imported from an M-Pesa statement."
            />
          )}
        </SectionCard>
      </Stack>
    </>
  )
}
