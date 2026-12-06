import {
  ActionIcon,
  Alert,
  Anchor,
  Badge,
  Box,
  Button,
  Group,
  SegmentedControl,
  SimpleGrid,
  Skeleton,
  Stack,
  Table,
  Text,
  TextInput,
  Tooltip,
  VisuallyHidden,
} from '@mantine/core'
import { BarChart } from '@mantine/charts'
import {
  IconAlertCircle,
  IconArrowRight,
  IconCalendar,
  IconCash,
  IconChartBar,
  IconCircleCheck,
  IconInfoCircle,
  IconPlus,
  IconReceipt2,
  IconSearch,
  IconTrendingDown,
  IconTrendingUp,
  IconX,
} from '@tabler/icons-react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import dayjs from 'dayjs'
import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import type { BillingRunSummary, CollectedTrend, Dashboard, PaymentRow } from '../../api/types'
import { formatDate, formatMonth, todayISO } from '../../dates'
import { formatKsh, fromCents, toCents } from '../../format'
import { CardLink, DataTable, EmptyState, Money, PageHeader, RowKey, SectionCard, StatCard, StatusBadge, SuggestedMatch, type DataColumn } from '../../ui'
import { InvoiceLink } from '../payments/PaymentsPage'
import { methodLabel, plural } from '../payments/payments'
import { DASHBOARD_MONTHS, dashboardQuery, type DashboardMonths } from './dashboard'

const METHODOLOGY = 'Collected counts every payment received in the month, including deposits and arrears; billed counts new charges.'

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
        <Stack gap={4} align="flex-start">
          <Text span c="dimmed" inherit>
            Suspense{p.account_ref && ` · typed ${p.account_ref}`}
          </Text>
          {p.suggested_match && <SuggestedMatch match={p.suggested_match} />}
        </Stack>
      ),
  },
  { key: 'invoice', label: 'Invoice', hideOnMobile: true, render: (p) => <InvoiceLink p={p} /> },
  {
    key: 'status',
    label: 'Status',
    render: (p) =>
      p.status === 'unmatched' ? (
        <Group gap={8} wrap="nowrap">
          <StatusBadge status={p.status} />
          <Button
            component={Link}
            to="/payments?tab=suspense"
            size="compact-xs"
            color="orange"
            rightSection={<IconArrowRight size={12} stroke={2} aria-hidden />}
            aria-label={`Assign ${p.reference ?? 'payment'}`}
          >
            Assign
          </Button>
        </Group>
      ) : (
        <StatusBadge status={p.status} />
      ),
  },
  { key: 'amount', label: 'Amount', numeric: true, render: (p) => <Money value={p.amount} fw={600} /> },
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

/** "+12% vs last month" in teal, a fall in amber; nothing when there is no comparison. */
function TrendChip({ trend }: { trend: CollectedTrend | undefined }) {
  const pct = trend?.change_pct
  if (pct === null || pct === undefined) return null
  const down = pct < 0
  const I = down ? IconTrendingDown : IconTrendingUp
  return (
    <Badge color={down ? 'amber' : 'teal'} leftSection={<I size={12} stroke={2} aria-hidden />} style={{ flex: 'none' }}>
      {down ? '−' : '+'}
      {Math.abs(pct)}% vs last month
    </Badge>
  )
}

interface ChartRow {
  month: string
  label: string
  billed: number
  collected: number
}

interface TooltipEntry {
  payload?: ChartRow
}

function ChartTooltip({ active, payload }: { active?: boolean; payload?: readonly TooltipEntry[] }) {
  const row = payload?.[0]?.payload
  if (!active || !row) return null
  const net = row.collected - row.billed
  return (
    <div className="tenms-chart-tip">
      <Group className="tenms-chart-tip-head" justify="space-between" gap="sm" wrap="nowrap">
        <Text size="xs" fw={700}>
          {row.label}
        </Text>
        <Badge size="sm" color={net >= 0 ? 'teal' : 'amber'}>
          {net >= 0 ? '+' : ''}
          {formatKsh(fromCents(net))} net
        </Badge>
      </Group>
      <Group justify="space-between" gap="md" wrap="nowrap">
        <Text size="xs" c="dimmed">
          Billed
        </Text>
        <Text size="xs" fw={600}>
          {formatKsh(fromCents(row.billed))}
        </Text>
      </Group>
      <Group justify="space-between" gap="md" wrap="nowrap" mt={2}>
        <Text size="xs" c="dimmed">
          Collected
        </Text>
        <Text size="xs" fw={600} c="var(--tenms-collected)">
          {formatKsh(fromCents(row.collected))}
        </Text>
      </Group>
    </div>
  )
}

function CollectionsChart({ months }: { months: Dashboard['collections_by_month'] }) {
  // Bars are plotted in cents (integers); labels are formatted from cents, never from floats.
  const data: ChartRow[] = months.map((m) => ({ month: shortMonth(m.month), label: formatMonth(m.month), billed: toCents(m.billed), collected: toCents(m.collected) }))
  return (
    <>
      <Group justify="flex-end" gap="lg" mb="xs" aria-hidden>
        <Group gap={8}>
          <span className="tenms-swatch" style={{ background: 'var(--tenms-chart-billed)' }} />
          <Text size="xs" fw={550}>
            Billed
          </Text>
        </Group>
        <Group gap={8}>
          <span className="tenms-swatch" style={{ background: 'var(--tenms-chart-collected)' }} />
          <Text size="xs" fw={550}>
            Collected
          </Text>
        </Group>
      </Group>
      <Box aria-hidden data-testid="collections-chart">
        <BarChart
          h={220}
          data={data}
          dataKey="month"
          series={[
            { name: 'billed', label: 'Billed', color: 'var(--tenms-chart-billed)' },
            { name: 'collected', label: 'Collected', color: 'var(--tenms-chart-collected)' },
          ]}
          barProps={{ radius: [3, 3, 0, 0], maxBarSize: 36 }}
          // No keyboard layer: the chart is aria-hidden; the hidden table carries the figures.
          barChartProps={{ barGap: 4, accessibilityLayer: false }}
          tooltipProps={{ content: (props) => <ChartTooltip active={props.active} payload={props.payload as readonly TooltipEntry[] | undefined} />, cursor: { fill: 'var(--tenms-subtle)' } }}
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

function Summary({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <Text size="xs" c="dimmed">
        {label}
      </Text>
      <Text size="sm" fw={700} mt={2} style={{ fontVariantNumeric: 'tabular-nums' }}>
        {children}
      </Text>
    </div>
  )
}

function CollectionsCard({ d, months, setMonths, fetching }: { d: Dashboard; months: DashboardMonths; setMonths: (m: DashboardMonths) => void; fetching: boolean }) {
  const billed = d.collections_by_month.reduce((sum, m) => sum + toCents(m.billed), 0)
  const collected = d.collections_by_month.reduce((sum, m) => sum + toCents(m.collected), 0)
  const ratio = percent(collected, billed)
  return (
    <SectionCard
      title={
        <Group gap={6} component="span" wrap="nowrap">
          <span>Collections</span>
          <Tooltip label={METHODOLOGY} multiline w={300} events={{ hover: true, focus: true, touch: true }}>
            <ActionIcon size="sm" radius="xl" aria-label="How collections are counted" aria-describedby="collections-method">
              <IconInfoCircle size={16} stroke={1.75} />
            </ActionIcon>
          </Tooltip>
          <VisuallyHidden id="collections-method">{METHODOLOGY}</VisuallyHidden>
        </Group>
      }
      description={`Billed against collected, last ${months} months.`}
      actions={
        <Group gap="lg" wrap="wrap">
          <Group gap="lg" wrap="nowrap">
            <Summary label="Billed">
              <Money value={fromCents(billed)} />
            </Summary>
            <Summary label="Collected">
              <Money value={fromCents(collected)} c="var(--tenms-collected)" />
            </Summary>
            {ratio !== null && <Summary label="Collection ratio">{ratio}%</Summary>}
          </Group>
          <SegmentedControl
            size="xs"
            aria-label="Chart range"
            value={String(months)}
            onChange={(v) => setMonths(Number(v) as DashboardMonths)}
            data={[
              { value: '6', label: <><span aria-hidden>6M</span><VisuallyHidden>6 months</VisuallyHidden></> },
              { value: '12', label: <><span aria-hidden>12M</span><VisuallyHidden>12 months</VisuallyHidden></> },
            ]}
          />
        </Group>
      }
    >
      <Box style={{ opacity: fetching ? 0.6 : 1, transition: 'opacity 150ms ease-out' }}>
        <CollectionsChart months={d.collections_by_month} />
      </Box>
    </SectionCard>
  )
}

type PaymentFilter = 'all' | 'unmatched' | 'matched'

function RecentPayments({ payments }: { payments: PaymentRow[] }) {
  const [filter, setFilter] = useState<PaymentFilter>('all')
  const [q, setQ] = useState('')
  const counts = {
    all: payments.length,
    unmatched: payments.filter((p) => p.status === 'unmatched').length,
    matched: payments.filter((p) => p.status === 'matched').length,
  }
  const needle = q.trim().toLowerCase()
  const rows = payments.filter((p) => {
    if (filter !== 'all' && p.status !== filter) return false
    if (!needle) return true
    return [p.reference, p.tenant_name, p.invoice_number, p.account_ref].some((v) => v?.toLowerCase().includes(needle))
  })
  const segment = (value: PaymentFilter, label: string) => ({
    value,
    label: (
      <span>
        {label}
        <span className="tenms-seg-count" data-tone={value === 'unmatched' && counts.unmatched > 0 ? 'orange' : undefined}>
          {counts[value]}
        </span>
      </span>
    ),
  })
  return (
    <SectionCard
      flush
      title="Recent payments"
      actions={
        <Group gap="sm" wrap="wrap">
          <SegmentedControl
            size="xs"
            aria-label="Show payments"
            value={filter}
            onChange={(v) => setFilter(v as PaymentFilter)}
            data={[segment('all', 'All'), segment('unmatched', 'Unmatched'), segment('matched', 'Matched')]}
          />
          <TextInput
            size="xs"
            w={240}
            aria-label="Filter recent payments"
            placeholder="Filter reference, tenant or invoice"
            leftSection={<IconSearch size={14} stroke={1.75} aria-hidden />}
            value={q}
            onChange={(e) => setQ(e.currentTarget.value)}
            rightSection={
              q ? (
                <ActionIcon size="sm" aria-label="Clear filter" onClick={() => setQ('')}>
                  <IconX size={14} stroke={1.75} />
                </ActionIcon>
              ) : null
            }
          />
          <Anchor component={Link} to="/payments" size="sm" fw={600}>
            All payments
          </Anchor>
        </Group>
      }
    >
      {payments.length === 0 ? (
        <EmptyState
          icon={<IconCash size={20} stroke={1.75} />}
          title="No payments yet"
          description="Payments appear here as they are recorded or imported from an M-Pesa statement."
        />
      ) : rows.length === 0 ? (
        <EmptyState title="No payments match" description="Try a different filter or search." />
      ) : (
        <DataTable
          caption="Recent payments"
          minWidth={760}
          rows={rows}
          rowKey={(p) => p.id}
          columns={recentColumns}
          rowTint={(p) => (p.status === 'unmatched' ? 'orange' : undefined)}
        />
      )}
    </SectionCard>
  )
}

function daysUntil(iso: string): number {
  return dayjs(iso).diff(dayjs(todayISO()), 'day')
}

function inDays(n: number): string {
  if (n <= 0) return 'Today'
  if (n === 1) return 'Tomorrow'
  return `In ${n} days`
}

export function DashboardPage() {
  const [months, setMonths] = useState<DashboardMonths>(DASHBOARD_MONTHS)
  const { data: d, isLoading, isError, isPlaceholderData } = useQuery({ ...dashboardQuery(months), placeholderData: keepPreviousData })
  // The draft run waiting to be issued, if any: the dashboard points at the next step of the cycle.
  const { data: runs } = useQuery({ queryKey: ['billing-runs'], queryFn: () => api<BillingRunSummary[]>('/billing-runs') })
  const draftRun = runs?.find((r) => r.status === 'draft')
  const header = (
    <PageHeader
      title="Dashboard"
      description="This month's collections, what is owed and what needs attention, in Nairobi dates."
      actions={
        <>
          <Button component={Link} to="/reports?tab=executive" variant="default" leftSection={<IconChartBar size={16} stroke={1.75} aria-hidden />}>
            Executive report
          </Button>
          {draftRun && (
            <Button component={Link} to={`/billing/${draftRun.id}`} variant="default" leftSection={<IconReceipt2 size={16} stroke={1.75} color="var(--mantine-color-amber-5)" aria-hidden />}>
              Review {shortMonth(draftRun.period)} draft
            </Button>
          )}
          <Button component={Link} to="/payments?record=1" leftSection={<IconPlus size={16} stroke={2} aria-hidden />}>
            Record payment
          </Button>
        </>
      }
    />
  )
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
          <Skeleton height={200} radius="lg" />
          <Skeleton height={300} radius="lg" />
        </Stack>
      </>
    )

  const occupancyPct = percent(d.occupancy.occupied, d.occupancy.total)
  const vacant = Math.max(0, d.occupancy.total - d.occupancy.occupied)
  const arrears = toCents(d.arrears_total)
  const unmatched = d.unmatched_payments.count
  const currentPeriod = d.collections_by_month.at(-1)?.month
  const issuedThisMonth = Boolean(currentPeriod && runs?.some((r) => r.status === 'issued' && r.period === currentPeriod))
  const days = daysUntil(d.next_billing_date)
  return (
    <>
      {header}
      <Stack gap="lg">
        <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }} spacing={{ base: 'md', sm: 'lg' }}>
          <StatCard
            label="Collected this month"
            value={<Money value={d.collected_this_month} />}
            badge={<TrendChip trend={d.collected_trend} />}
            // Not a collection rate: payments include deposits and earlier balances, billed is new charges only
            hint="Payments received this month, including deposits and earlier balances"
          />
          <StatCard
            label="Billed this month"
            value={<Money value={d.billed_this_month} />}
            badge={
              draftRun ? (
                <Badge color="amber">Draft run</Badge>
              ) : issuedThisMonth ? (
                <Badge color="green">Issued</Badge>
              ) : null
            }
            hint={draftRun ? `${formatMonth(draftRun.period)} run is a draft: review and issue` : 'New charges on issued invoices, deposits excluded'}
            action={draftRun ? <CardLink to={`/billing/${draftRun.id}`}>Review & issue</CardLink> : <CardLink to="/billing">View billing</CardLink>}
          />
          <StatCard
            label="Arrears"
            value={<Money value={d.arrears_total} />}
            tone={arrears > 0 ? 'debit' : 'default'}
            badge={<Badge color="red">Active tenants</Badge>}
            hint="Owed by active tenants, by age"
            action={
              <CardLink to="/reports?tab=arrears" tone="debit">
                View aging breakdown
              </CardLink>
            }
          />
          <StatCard
            label="Occupancy"
            value={`${d.occupancy.occupied} of ${d.occupancy.total}`}
            badge={occupancyPct === null ? null : <Badge color="blue">{occupancyPct}% let</Badge>}
            progress={occupancyPct === null ? undefined : { value: occupancyPct, color: 'blue', label: `${occupancyPct}% of units let` }}
            hint={occupancyPct === null ? 'No active units yet' : `${plural(vacant, 'unit')} vacant`}
            action={<CardLink to="/properties">Manage units</CardLink>}
          />
          <StatCard
            label="Unmatched payments"
            value={unmatched}
            accent={unmatched > 0 ? 'orange' : undefined}
            badge={
              unmatched > 0 ? (
                <Badge color="orange" leftSection={<IconAlertCircle size={12} stroke={2} aria-hidden />}>
                  Action needed
                </Badge>
              ) : (
                <Badge color="teal" leftSection={<IconCircleCheck size={12} stroke={2} aria-hidden />}>
                  All matched
                </Badge>
              )
            }
            hint={
              unmatched > 0 ? (
                <>
                  <Money value={d.unmatched_payments.amount} /> in Suspense to assign
                </>
              ) : (
                'Suspense is clear'
              )
            }
            action={
              unmatched > 0 ? (
                <Button component={Link} to="/payments?tab=suspense" size="compact-sm" color="orange" rightSection={<IconArrowRight size={14} stroke={2} aria-hidden />} style={{ flex: 'none' }}>
                  Assign now
                </Button>
              ) : null
            }
          />
          <StatCard
            label="Next billing date"
            value={formatDate(d.next_billing_date)}
            badge={
              <Badge color="gray" className="tenms-badge-neutral" leftSection={<IconCalendar size={12} stroke={2} aria-hidden />}>
                {inDays(days)}
              </Badge>
            }
            hint="Generate the run from Billing"
            action={<CardLink to="/billing">Open Billing</CardLink>}
          />
        </SimpleGrid>
        <CollectionsCard d={d} months={months} setMonths={setMonths} fetching={isPlaceholderData} />
        <RecentPayments payments={d.recent_payments} />
      </Stack>
    </>
  )
}

