import {
  ActionIcon,
  Alert,
  Anchor,
  Badge,
  Box,
  Button,
  Group,
  SegmentedControl,
  Select,
  SimpleGrid,
  Skeleton,
  Stack,
  Text,
  TextInput,
  Tooltip,
  VisuallyHidden,
} from '@mantine/core'
import {
  IconAlertCircle,
  IconArrowRight,
  IconBuilding,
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
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../../api/client'
import type { BillingRunSummary, CollectedTrend, Dashboard, PaymentRow, Property } from '../../api/types'
import { formatDate, formatMonth, todayISO } from '../../dates'
import { fromCents, toCents } from '../../format'
import { CardLink, DataTable, EmptyState, Money, PageHeader, RowKey, SectionCard, StatCard, StatusBadge, SuggestedMatch, type DataColumn } from '../../ui'
import { InvoiceLink } from '../payments/PaymentsPage'
import { methodLabel, plural } from '../payments/payments'
import { CollectionsChart, shortMonth } from './CollectionsChart'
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

function RecentPayments({ payments, propertyName }: { payments: PaymentRow[]; propertyName?: string }) {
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
      description={propertyName ? `Payments from tenants of ${propertyName}.` : undefined}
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
  // The view: the whole company, or one property (?property=<id>, so the view can be linked and survives a reload).
  const [params, setParams] = useSearchParams()
  const { data: properties } = useQuery({ queryKey: ['properties', { archived: false }], queryFn: () => api<Property[]>('/properties') })
  const property = properties?.find((p) => String(p.id) === params.get('property'))
  const propertyId = property?.id ?? null
  const { data: d, isLoading, isError, isPlaceholderData } = useQuery({ ...dashboardQuery(months, propertyId), placeholderData: keepPreviousData })
  const choose = (value: string | null) =>
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        if (value && value !== 'all') next.set('property', value)
        else next.delete('property')
        return next
      },
      { replace: true },
    )
  // The draft run waiting to be issued, if any: the dashboard points at the next step of the cycle.
  const { data: runs } = useQuery({ queryKey: ['billing-runs'], queryFn: () => api<BillingRunSummary[]>('/billing-runs') })
  const draftRun = runs?.find((r) => r.status === 'draft')
  const header = (
    <PageHeader
      title="Dashboard"
      actions={
        <>
          {properties && properties.length > 1 && (
            <Select
              aria-label="Dashboard view"
              data={[{ value: 'all', label: 'All properties' }, ...properties.map((p) => ({ value: String(p.id), label: p.name }))]}
              value={property ? String(property.id) : 'all'}
              onChange={choose}
              allowDeselect={false}
              leftSection={<IconBuilding size={16} stroke={1.75} aria-hidden />}
              w={{ base: '100%', xs: 220 }}
              comboboxProps={{ withinPortal: true }}
            />
          )}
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
            hint={property ? `Owed by active tenants of ${property.name}` : 'Owed by active tenants, by age'}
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
            action={<CardLink to={property ? `/properties/${property.id}` : '/properties'}>Manage units</CardLink>}
          />
          <StatCard
            // Suspense payments matched no account, so they belong to no property.
            label={property ? 'Unmatched payments, all properties' : 'Unmatched payments'}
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
            hint={property ? 'One run bills every property: generate it from Billing' : 'Generate the run from Billing'}
            action={<CardLink to="/billing">Open Billing</CardLink>}
          />
        </SimpleGrid>
        <CollectionsCard d={d} months={months} setMonths={setMonths} fetching={isPlaceholderData} />
        <RecentPayments payments={d.recent_payments} propertyName={property?.name} />
      </Stack>
    </>
  )
}

