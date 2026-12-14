import { Group, SegmentedControl, Select, SimpleGrid, Stack, Text } from '@mantine/core'
import { DateInput } from '@mantine/dates'
import { IconTool } from '@tabler/icons-react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import dayjs from 'dayjs'
import { useState } from 'react'
import { api } from '../../api/client'
import type { MaintenanceReportRow } from '../../api/types'
import { formatDate, todayISO } from '../../dates'
import { Dash, DataTable, EmptyState, RowKey, SectionCard, StatCard, StatusBadge, type DataColumn } from '../../ui'
import { categoryLabel, daysLabel, kindLabel, STATUS_OPTIONS } from '../maintenance/maintenance'
import { resolution, resolutionBy, resolvedWithin, type Resolution } from './resolution'
import { plural } from '../payments/payments'
import { ReportActions, ReportBody, TableSearch } from './shared'
import { matches, pct, reportPath } from './paths'

const columns: DataColumn<MaintenanceReportRow>[] = [
  {
    key: 'title',
    label: 'Request',
    render: (r) => <RowKey>{r.title}</RowKey>,
  },
  { key: 'where', label: 'Location', render: (r) => (r.unit_label ? `${r.unit_label}, ${r.property_name}` : `${r.property_name} (common area)`) },
  { key: 'tenant', label: 'Tenant', render: (r) => r.tenant_name ?? <Dash /> },
  { key: 'kind', label: 'Kind', render: (r) => `${kindLabel(r.kind)} · ${categoryLabel(r.category)}` },
  { key: 'priority', label: 'Priority', render: (r) => <StatusBadge status={r.priority} /> },
  { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> },
  { key: 'created', label: 'Reported', hideOnMobile: true, render: (r) => formatDate(r.created_at) },
  { key: 'days', label: 'Days open', numeric: true, render: (r) => daysLabel(r.days_open) },
]

const days = (n: number | null) => (n === null ? <Dash /> : n.toFixed(1))
const resolutionColumns = (first: string): DataColumn<Resolution>[] => [
  { key: 'key', label: first, render: (g) => <RowKey>{g.key}</RowKey> },
  { key: 'reported', label: 'Reported', numeric: true, render: (g) => g.reported },
  { key: 'resolved', label: 'Resolved', numeric: true, render: (g) => g.resolved },
  { key: 'open', label: 'Open', numeric: true, render: (g) => g.open },
  { key: 'rate', label: 'Resolved %', numeric: true, render: (g) => (g.rate === null ? <Dash /> : g.rate) },
  { key: 'avg', label: 'Avg days', numeric: true, render: (g) => days(g.avgDays) },
  { key: 'longest', label: 'Longest open', numeric: true, render: (g) => (g.longestOpen === null ? <Dash /> : g.longestOpen) },
]
const KINDS = [
  { value: 'complaint', label: 'Complaints' },
  { value: 'maintenance', label: 'Maintenance' },
  { value: 'all', label: 'Both' },
]

/** How the period's complaints (or maintenance requests) were resolved: overall, by category and by responsible person. */
function ResolutionAnalytics({ rows }: { rows: MaintenanceReportRow[] }) {
  const [kind, setKind] = useState('complaint')
  const of = kind === 'all' ? rows : rows.filter((r) => r.kind === kind)
  const noun = kind === 'complaint' ? 'complaint' : kind === 'maintenance' ? 'maintenance request' : 'request'
  const all = resolution('all', of)
  const quick = resolvedWithin(of, 2)
  return (
    <SectionCard
      flush
      title="Resolution analytics"
      description={
        !of.length
          ? `No ${noun}s were reported in this period.`
          : all.resolved
            ? `${all.resolved} of ${plural(all.reported, noun)} resolved (${all.rate}%), in ${all.avgDays!.toFixed(1)} days on average; half within ${plural(all.medianDays!, 'day')}, ${quick} within 2 days.`
            : `None of the ${plural(all.reported, noun)} is resolved yet.`
      }
      actions={<SegmentedControl size="xs" aria-label="Analyse" data={KINDS} value={kind} onChange={setKind} />}
    >
      {of.length > 0 && (
        <SimpleGrid cols={{ base: 1, lg: 2 }} spacing={0} className="tenms-split">
          <div>
            <Text className="tenms-split-title">By category</Text>
            <DataTable caption="Resolution by category" minWidth={520} nowrap rows={resolutionBy(of, (r) => categoryLabel(r.category))} rowKey={(g) => g.key} columns={resolutionColumns('Category')} />
          </div>
          <div>
            <Text className="tenms-split-title">By responsible person</Text>
            <DataTable caption="Resolution by responsible person" minWidth={520} nowrap rows={resolutionBy(of, (r) => r.assigned_to ?? 'Unassigned')} rowKey={(g) => g.key} columns={resolutionColumns('Assigned to')} />
          </div>
        </SimpleGrid>
      )}
    </SectionCard>
  )
}

/** "3 open, 1 in progress, 4 resolved; average 2.5 days to resolve." */
function summary(rows: MaintenanceReportRow[]): string {
  const counts = STATUS_OPTIONS.map((s) => [s.label.toLowerCase(), rows.filter((r) => r.status === s.value).length] as const).filter(([, n]) => n > 0)
  const done = rows.filter((r) => r.status === 'resolved' || r.status === 'closed')
  const avg = done.length ? (done.reduce((s, r) => s + r.days_open, 0) / done.length).toFixed(1) : null
  const complaints = rows.filter((r) => r.kind === 'complaint').length
  return `${plural(rows.length, 'request')} (${complaints} complaints): ${counts.map(([l, n]) => `${n} ${l}`).join(', ')}.${avg ? ` Average ${avg} days to resolve.` : ''}`
}

export function MaintenanceReport({ propertyId }: { propertyId: string | null }) {
  const today = todayISO()
  const [from, setFrom] = useState<string | null>(dayjs(today).subtract(90, 'day').format('YYYY-MM-DD'))
  const [to, setTo] = useState<string | null>(today)
  const [status, setStatus] = useState<string | null>(null)
  const path = reportPath('/reports/maintenance', { from, to, status, property_id: propertyId })
  const query = useQuery({ queryKey: ['reports', 'maintenance', { from, to, status, propertyId }], queryFn: () => api<MaintenanceReportRow[]>(path), placeholderData: keepPreviousData })
  const rows = query.data ?? []
  const [q, setQ] = useState('')
  const shown = rows.filter((r) => matches(q, r.title, r.unit_label, r.property_name, r.tenant_name, categoryLabel(r.category)))
  const open = rows.filter((r) => r.status === 'open' || r.status === 'in_progress')
  const done = rows.filter((r) => r.status === 'resolved' || r.status === 'closed')
  const urgent = open.filter((r) => r.priority === 'urgent').length
  const resolvedShare = pct(done.length, rows.length)
  const oldest = open.reduce((m, r) => Math.max(m, r.days_open), 0)
  return (
    <Stack gap="md">
      {rows.length > 0 && (
        <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }} spacing="md">
          <StatCard label="Reported" value={rows.length} hint={`${plural(rows.filter((r) => r.kind === 'complaint').length, 'complaint')}, ${plural(rows.filter((r) => r.kind !== 'complaint').length, 'maintenance request')}`} />
          <StatCard
            label="Resolved"
            value={done.length}
            progress={resolvedShare !== null ? { value: resolvedShare, color: 'brand', label: `${resolvedShare}% of requests resolved` } : undefined}
            hint={done.length ? `${resolvedShare}% of requests, in ${(done.reduce((s, r) => s + r.days_open, 0) / done.length).toFixed(1)} days on average` : 'Nothing resolved in this period'}
          />
          <StatCard label="Still open" value={open.length} hint={open.length ? `Oldest has waited ${daysLabel(oldest)}` : 'Nothing is waiting'} />
          <StatCard label="Urgent and open" value={urgent} tone={urgent ? 'debit' : 'default'} hint={urgent ? 'Needs attention now' : 'No urgent request is open'} />
        </SimpleGrid>
      )}
      {rows.length > 0 && <ResolutionAnalytics rows={rows} />}
    <SectionCard
      flush
      title="Complaints and maintenance"
      description={rows.length ? summary(rows) : 'Requests reported in the period, with how long each stayed open.'}
      actions={<ReportActions path={path} title="Complaints and maintenance" />}
    >
      <Group className="tenms-section-head" gap="sm" wrap="wrap" px="md" py="xs">
        <DateInput size="xs" label="From" valueFormat="D MMM YYYY" value={from} onChange={setFrom} maxDate={to ?? undefined} clearable w={150} />
        <DateInput size="xs" label="To" valueFormat="D MMM YYYY" value={to} onChange={setTo} minDate={from ?? undefined} clearable w={150} />
        <Select size="xs" label="Status" placeholder="Any status" clearable value={status} onChange={setStatus} data={STATUS_OPTIONS} w={150} />
        <div style={{ alignSelf: 'flex-end' }}>
          <TableSearch value={q} onChange={setQ} label="Filter requests" placeholder="Title, unit, tenant or category" />
        </div>
      </Group>
      <ReportBody query={query} cols={6} empty={<EmptyState icon={<IconTool size={20} stroke={1.75} />} title="No requests" description="Nothing was reported in this period." />}>
        {() =>
          shown.length ? <DataTable caption="Complaints and maintenance" minWidth={860} nowrap rows={shown} rowKey={(x) => x.id} columns={columns} /> : <EmptyState title="No matching requests" description="Clear the search to see every request in the period." />
        }
      </ReportBody>
    </SectionCard>
    </Stack>
  )
}
