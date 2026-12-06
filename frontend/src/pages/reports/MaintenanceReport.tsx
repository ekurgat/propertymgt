import { Group, Select, Stack, Text } from '@mantine/core'
import { DateInput } from '@mantine/dates'
import { IconTool } from '@tabler/icons-react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import dayjs from 'dayjs'
import { useState } from 'react'
import { api } from '../../api/client'
import type { MaintenanceReportRow } from '../../api/types'
import { formatDate, todayISO } from '../../dates'
import { DataTable, EmptyState, RowKey, SectionCard, StatusBadge, type DataColumn } from '../../ui'
import { categoryLabel, daysLabel, kindLabel, STATUS_OPTIONS } from '../maintenance/maintenance'
import { plural } from '../payments/payments'
import { ReportActions, ReportBody } from './shared'
import { reportPath } from './paths'

const columns: DataColumn<MaintenanceReportRow>[] = [
  {
    key: 'title',
    label: 'Request',
    render: (r) => (
      <Stack gap={0} align="flex-start">
        <RowKey>{r.title}</RowKey>
        <Text size="xs" c="dimmed">
          {r.unit_label ? `${r.unit_label}, ${r.property_name}` : `${r.property_name} (common area)`}
          {r.tenant_name ? ` · ${r.tenant_name}` : ''}
        </Text>
      </Stack>
    ),
  },
  { key: 'kind', label: 'Kind', render: (r) => `${kindLabel(r.kind)} · ${categoryLabel(r.category)}` },
  { key: 'priority', label: 'Priority', render: (r) => <StatusBadge status={r.priority} /> },
  { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> },
  { key: 'created', label: 'Reported', hideOnMobile: true, render: (r) => formatDate(r.created_at) },
  { key: 'days', label: 'Days open', numeric: true, render: (r) => daysLabel(r.days_open) },
]

/** "3 open, 1 in progress, 4 resolved; average 2.5 days to resolve." */
function summary(rows: MaintenanceReportRow[]): string {
  const counts = STATUS_OPTIONS.map((s) => [s.label.toLowerCase(), rows.filter((r) => r.status === s.value).length] as const).filter(([, n]) => n > 0)
  const done = rows.filter((r) => r.status === 'resolved' || r.status === 'closed')
  const avg = done.length ? (done.reduce((s, r) => s + r.days_open, 0) / done.length).toFixed(1) : null
  const complaints = rows.filter((r) => r.kind === 'complaint').length
  return `${plural(rows.length, 'request')} (${complaints} complaints): ${counts.map(([l, n]) => `${n} ${l}`).join(', ')}.${avg ? ` Average ${avg} days to resolve.` : ''}`
}

export function MaintenanceReport() {
  const today = todayISO()
  const [from, setFrom] = useState<string | null>(dayjs(today).subtract(90, 'day').format('YYYY-MM-DD'))
  const [to, setTo] = useState<string | null>(today)
  const [status, setStatus] = useState<string | null>(null)
  const path = reportPath('/reports/maintenance', { from, to, status })
  const query = useQuery({ queryKey: ['reports', 'maintenance', { from, to, status }], queryFn: () => api<MaintenanceReportRow[]>(path), placeholderData: keepPreviousData })
  const rows = query.data ?? []
  return (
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
      </Group>
      <ReportBody query={query} cols={6} empty={<EmptyState icon={<IconTool size={20} stroke={1.75} />} title="No requests" description="Nothing was reported in this period." />}>
        {(r) => <DataTable caption="Complaints and maintenance" minWidth={860} rows={r} rowKey={(x) => x.id} columns={columns} />}
      </ReportBody>
    </SectionCard>
  )
}
