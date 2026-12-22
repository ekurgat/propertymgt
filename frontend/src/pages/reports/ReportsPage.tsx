import { Badge, Button, Group, Progress, Select, SimpleGrid, Stack, Tabs, Text } from '@mantine/core'
import { MonthPickerInput } from '@mantine/dates'
import { IconAlertCircle, IconBuilding, IconCash, IconCashBanknote, IconChartLine, IconCoins, IconReceipt2, IconReportMoney, IconShield, IconTable, IconTool, IconUsers, IconUsersGroup } from '@tabler/icons-react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import dayjs from 'dayjs'
import { Fragment, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../../api/client'
import type { ArrearsRow, CollectionsRow, ExecutiveReport as Executive, OccupancyRow, Property } from '../../api/types'
import { formatMonth, todayISO } from '../../dates'
import { formatKsh, fromCents, toCents } from '../../format'
import { plural } from '../payments/payments'
import { ArrearsReport } from './ArrearsReport'
import { DataTable, EmptyState, Money, PageHeader, RowKey, SectionCard, StatCard, type DataColumn } from '../../ui'
import { usePermissions } from '../../auth/permissions'
import { useAuth } from '../../auth/AuthProvider'
import { activeMembership } from '../../auth/home'
import { CashflowReport, ProfitLossReport } from './FinancialReports'
import { DepositsReport } from './DepositsReport'
import { ExecutiveReport } from './ExecutiveReport'
import { MaintenanceReport } from './MaintenanceReport'
import { PayrollByPropertyReport, PayrollLoansReport, PayrollSummaryReport } from './PayrollReports'
import { RegisterReport } from './RegisterReport'
import { RentRollReport } from './RentRollReport'
import { ReportActions, ReportBody } from './shared'
import { CollectionsChart } from '../dashboard/CollectionsChart'
import { pct, reportPath, sumCents } from './paths'


/** The tabs in reading order, in three groups: the overview, the money, then the units and the people. */
const TABS = [
  { value: 'executive', label: 'Executive summary', icon: IconChartLine, group: 0 },
  { value: 'rent-roll', label: 'Rent roll', icon: IconTable, group: 1 },
  { value: 'collections', label: 'Collections', icon: IconCoins, group: 1 },
  { value: 'arrears', label: 'Arrears', icon: IconAlertCircle, group: 1 },
  { value: 'deposits', label: 'Deposits', icon: IconShield, group: 1 },
  // Financial statements: their own group, between the money reports and the units and people.
  { value: 'profit-loss', label: 'Profit & loss', icon: IconReportMoney, group: 4 },
  { value: 'cashflow', label: 'Cashflow', icon: IconCashBanknote, group: 4 },
  { value: 'occupancy', label: 'Occupancy', icon: IconBuilding, group: 2 },
  { value: 'register', label: 'Tenant register', icon: IconUsers, group: 2 },
  { value: 'maintenance', label: 'Maintenance', icon: IconTool, group: 2 },
  // Payroll reports: only with the HR & Payroll module on and payroll.view (see `visibleTabs`).
  { value: 'payroll-summary', label: 'Payroll summary', icon: IconCash, group: 3 },
  { value: 'payroll-property', label: 'Payroll by property', icon: IconReceipt2, group: 3 },
  { value: 'payroll-loans', label: 'Staff loans', icon: IconUsersGroup, group: 3 },
] as const
type ReportTab = (typeof TABS)[number]['value']
/** Arrears stays the landing tab: the dashboard links to it and it is the report staff open most. */
const DEFAULT_TAB: ReportTab = 'arrears'
const isPayrollTab = (v: string) => v.startsWith('payroll-')

interface ReportProps {
  /** The property chosen at the top of the page; null for all properties. */
  propertyId: string | null
}

const collectionsColumns: DataColumn<CollectionsRow>[] = [
  { key: 'month', label: 'Month', render: (r) => <RowKey>{formatMonth(r.month)}</RowKey> },
  { key: 'property', label: 'Property', render: (r) => r.property_name },
  { key: 'billed', label: 'Billed', numeric: true, render: (r) => <Money value={r.billed} bare /> },
  { key: 'collected', label: 'Collected', numeric: true, render: (r) => <Money value={r.collected} bare /> },
  {
    key: 'ratio',
    label: 'Collected %',
    numeric: true,
    hideOnMobile: true,
    render: (r) => {
      const share = pct(toCents(r.collected), toCents(r.billed))
      return share === null ? '–' : `${share}%`
    },
  },
]

function CollectionsReport({ propertyId }: ReportProps) {
  const thisMonth = dayjs(todayISO()).startOf('month')
  const [from, setFrom] = useState<string | null>(thisMonth.subtract(5, 'month').format('YYYY-MM-DD'))
  const [to, setTo] = useState<string | null>(thisMonth.format('YYYY-MM-DD'))
  const params = new URLSearchParams()
  if (from) params.set('from', from)
  if (to) params.set('to', to)
  if (propertyId) params.set('property_id', propertyId)
  const path = `/reports/collections${params.toString() ? `?${params}` : ''}`
  const query = useQuery({ queryKey: ['reports', 'collections', { from, to, propertyId }], queryFn: () => api<CollectionsRow[]>(path), placeholderData: keepPreviousData })
  const rows = query.data ?? []
  const billed = toCents(sumCents(rows, (r) => r.billed))
  const collected = toCents(sumCents(rows, (r) => r.collected))
  const share = pct(collected, billed)
  // One pair of bars per month: the properties of a month added together, in cents.
  const byMonth = [...new Set(rows.map((r) => r.month))].sort().map((month) => {
    const of = rows.filter((r) => r.month === month)
    return { month, billed: sumCents(of, (r) => r.billed), collected: sumCents(of, (r) => r.collected) }
  })
  const best = byMonth.reduce<(typeof byMonth)[number] | null>((b, m) => (!b || toCents(m.collected) > toCents(b.collected) ? m : b), null)
  return (
    <Stack gap="md">
      {/* The period comes first: it drives the cards, the chart and the table. */}
      <Group gap="sm" wrap="wrap" align="flex-end">
        <MonthPickerInput size="xs" label="From" valueFormat="MMM YYYY" value={from} onChange={setFrom} maxDate={to ?? undefined} clearable w={160} />
        <MonthPickerInput size="xs" label="To" valueFormat="MMM YYYY" value={to} onChange={setTo} minDate={from ?? undefined} clearable w={160} />
      </Group>
      {rows.length > 0 && (
        <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }} spacing="md">
          <StatCard label="Billed" value={<Money value={fromCents(billed)} />} hint={`New charges over ${plural(byMonth.length, 'month')}, deposits excluded`} />
          <StatCard
            label="Collected"
            value={<Money value={fromCents(collected)} />}
            tone="credit"
            badge={
              share !== null && (
                <Badge variant="light" color={share >= 90 ? 'green' : share >= 60 ? 'yellow' : 'red'}>
                  {share}% of billed
                </Badge>
              )
            }
            progress={share !== null ? { value: Math.min(100, share), color: 'brand', label: `${share}% of billing collected` } : undefined}
            hint="Every payment received in the period"
          />
          <StatCard label="Billed, not collected" value={<Money value={fromCents(Math.max(0, billed - collected))} />} hint={billed > collected ? 'The gap between billing and receipts' : 'Receipts cover the billing'} />
          <StatCard label="Best month" value={best ? formatMonth(best.month) : '–'} hint={best ? `${formatKsh(best.collected)} collected` : undefined} />
        </SimpleGrid>
      )}
      {byMonth.length > 1 && (
        <SectionCard title="Billed against collected" description="Each month's new charges beside the payments received in it.">
          <CollectionsChart months={byMonth} />
        </SectionCard>
      )}
    <SectionCard
      flush
      title="Collections"
      description={
        rows.length
          ? `Billed ${formatKsh(sumCents(rows, (r) => r.billed))}, collected ${formatKsh(sumCents(rows, (r) => r.collected))}. Billed counts new charges by invoice month, deposits excluded.`
          : 'Billed and collected per property and month.'
      }
      actions={<ReportActions path={path} title="Rent collection" />}
    >
      <ReportBody query={query} cols={4} empty={<EmptyState title="Nothing billed or collected" description="Pick a different range of months." />}>
        {(r) => <DataTable caption="Collections" minWidth={720} nowrap rows={r} rowKey={(x) => `${x.month}-${x.property_id}`} columns={collectionsColumns} />}
      </ReportBody>
    </SectionCard>
    </Stack>
  )
}

const occupancyColumns: DataColumn<OccupancyRow>[] = [
  { key: 'property', label: 'Property', render: (r) => <RowKey to={`/properties/${r.property_id}`}>{r.property_name}</RowKey> },
  { key: 'units', label: 'Units', numeric: true, render: (r) => r.total_units },
  { key: 'occupied', label: 'Occupied', numeric: true, render: (r) => r.occupied },
  { key: 'vacant', label: 'Vacant', numeric: true, render: (r) => r.vacant },
  {
    key: 'rate',
    label: 'Occupancy',
    width: 220,
    render: (r) => (
      <Group gap={8} wrap="nowrap">
        <Progress value={Number(r.occupancy_rate)} size="sm" radius="xl" color="slate" style={{ flex: 1, minWidth: 60 }} aria-hidden />
        <Text size="sm" inherit style={{ fontVariantNumeric: 'tabular-nums' }}>
          {r.occupancy_rate}%
        </Text>
      </Group>
    ),
  },
]

function OccupancyReport({ propertyId }: ReportProps) {
  const path = reportPath('/reports/occupancy', { property_id: propertyId })
  const query = useQuery({ queryKey: ['reports', 'occupancy', { propertyId }], queryFn: () => api<OccupancyRow[]>(path), placeholderData: keepPreviousData })
  const rows = query.data ?? []
  const occupied = rows.reduce((s, r) => s + r.occupied, 0)
  const total = rows.reduce((s, r) => s + r.total_units, 0)
  const rate = pct(occupied, total)
  const full = rows.filter((r) => r.total_units > 0 && r.vacant === 0).length
  const emptiest = rows.reduce<OccupancyRow | null>((w, r) => (r.vacant > 0 && (!w || r.vacant > w.vacant) ? r : w), null)
  return (
    <Stack gap="md">
      {rows.length > 0 && (
        <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }} spacing="md">
          <StatCard
            label="Occupancy"
            value={rate === null ? '–' : `${rate}%`}
            progress={rate !== null ? { value: rate, label: `${rate}% of units let` } : undefined}
            hint={`${occupied} of ${plural(total, 'active unit')} let`}
          />
          <StatCard label="Units let" value={occupied} tone="credit" hint={`Across ${plural(rows.length, 'property', 'properties')}`} />
          <StatCard label="Vacant units" value={total - occupied} hint={emptiest ? `Most at ${emptiest.property_name} (${emptiest.vacant})` : 'Nothing to let'} />
          <StatCard label="Fully let" value={`${full} of ${rows.length}`} hint={full === rows.length ? 'Every property is full' : `${plural(rows.length - full, 'property has', 'properties have')} vacancies`} />
        </SimpleGrid>
      )}
    <SectionCard
      flush
      title="Occupancy"
      description={rows.length ? `${occupied} of ${total} active units let across ${plural(rows.length, 'property', 'properties')}.` : 'Let and vacant units per active property.'}
      actions={<ReportActions path={path} title="Occupancy and vacancy" />}
    >
      <ReportBody
        query={query}
        cols={5}
        empty={
          <EmptyState
            title="No properties yet"
            description="Add a property and its units to see occupancy."
            action={
              <Button component={Link} to="/properties" variant="default">
                Properties
              </Button>
            }
          />
        }
      >
        {(r) => <DataTable caption="Occupancy" minWidth={640} nowrap rows={r} rowKey={(x) => x.property_id} columns={occupancyColumns} />}
      </ReportBody>
    </SectionCard>
    </Stack>
  )
}

export function ReportsPage() {
  const [params, setParams] = useSearchParams()
  const { can } = usePermissions()
  const { me } = useAuth()
  const showPayroll = Boolean((me && activeMembership(me))?.hr_enabled) && can('payroll.view')
  const visibleTabs = TABS.filter((t) => showPayroll || !isPayrollTab(t.value))
  const requested = params.get('tab')
  const tab: ReportTab = visibleTabs.find((t) => t.value === requested)?.value ?? DEFAULT_TAB
  // One property filter for every report (?property=<id>): it stays put while switching tabs.
  const { data: properties } = useQuery({ queryKey: ['properties', { archived: false }], queryFn: () => api<Property[]>('/properties') })
  const property = properties?.find((p) => String(p.id) === params.get('property'))
  const propertyId = property ? String(property.id) : null
  // Counts on the tabs, for the chosen property. Both reuse the cache entries of their own tabs.
  const owing = useQuery({ queryKey: ['reports', 'arrears', { propertyId }], queryFn: () => api<ArrearsRow[]>(reportPath('/reports/arrears', { property_id: propertyId })), staleTime: 60_000 })
  const summary = useQuery({ queryKey: ['reports', 'executive', { propertyId }], queryFn: () => api<Executive>(reportPath('/reports/executive', { property_id: propertyId })), staleTime: 60_000 })
  const counts: Partial<Record<ReportTab, { n: number; tone: 'red' | 'amber'; what: string }>> = {
    arrears: { n: Array.isArray(owing.data) ? owing.data.length : 0, tone: 'red', what: 'tenancies owing' },
    maintenance: { n: summary.data?.portfolio?.open_maintenance ?? 0, tone: 'amber', what: 'open requests' },
  }
  const update = (key: 'tab' | 'property', value: string | null) =>
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        if (value) next.set(key, value)
        else next.delete(key)
        return next
      },
      { replace: true },
    )
  return (
    <>
      <PageHeader
        title="Reports"
        actions={
          properties &&
          properties.length > 0 && (
            <Select
              aria-label="Property"
              data={[{ value: 'all', label: 'All properties' }, ...properties.map((p) => ({ value: String(p.id), label: p.name }))]}
              value={propertyId ?? 'all'}
              onChange={(v) => update('property', v && v !== 'all' ? v : null)}
              allowDeselect={false}
              leftSection={<IconBuilding size={16} stroke={1.75} aria-hidden />}
              w={{ base: '100%', xs: 220 }}
            />
          )
        }
      />
      <Tabs value={tab} onChange={(v) => update('tab', v ?? DEFAULT_TAB)} keepMounted={false}>
        <Tabs.List mb="md" className="tenms-report-tabs">
          {visibleTabs.map((t, i) => {
            const count = counts[t.value]
            return (
              <Fragment key={t.value}>
                {i > 0 && visibleTabs[i - 1].group !== t.group && <span className="tenms-report-tabs-rule" role="presentation" />}
                <Tabs.Tab
                  value={t.value}
                  leftSection={<t.icon size={16} stroke={1.75} aria-hidden />}
                  rightSection={
                    count && count.n > 0 ? (
                      <span className="tenms-tab-count" data-tone={count.tone} title={`${count.n} ${count.what}`}>
                        {count.n}
                      </span>
                    ) : undefined
                  }
                >
                  {t.label}
                </Tabs.Tab>
              </Fragment>
            )
          })}
        </Tabs.List>
        <Tabs.Panel value="register">
          <RegisterReport propertyId={propertyId} />
        </Tabs.Panel>
        <Tabs.Panel value="rent-roll">
          <RentRollReport propertyId={propertyId} />
        </Tabs.Panel>
        <Tabs.Panel value="collections">
          <CollectionsReport propertyId={propertyId} />
        </Tabs.Panel>
        <Tabs.Panel value="arrears">
          <ArrearsReport propertyId={propertyId} />
        </Tabs.Panel>
        <Tabs.Panel value="profit-loss">
          <ProfitLossReport propertyId={propertyId} />
        </Tabs.Panel>
        <Tabs.Panel value="cashflow">
          <CashflowReport propertyId={propertyId} />
        </Tabs.Panel>
        <Tabs.Panel value="occupancy">
          <OccupancyReport propertyId={propertyId} />
        </Tabs.Panel>
        <Tabs.Panel value="deposits">
          <DepositsReport propertyId={propertyId} />
        </Tabs.Panel>
        <Tabs.Panel value="maintenance">
          <MaintenanceReport propertyId={propertyId} />
        </Tabs.Panel>
        {showPayroll && (
          <>
            <Tabs.Panel value="payroll-summary">
              <PayrollSummaryReport />
            </Tabs.Panel>
            <Tabs.Panel value="payroll-property">
              <PayrollByPropertyReport />
            </Tabs.Panel>
            <Tabs.Panel value="payroll-loans">
              <PayrollLoansReport />
            </Tabs.Panel>
          </>
        )}
        <Tabs.Panel value="executive">
          <ExecutiveReport propertyId={propertyId} propertyName={property?.name} />
        </Tabs.Panel>
      </Tabs>
    </>
  )
}
