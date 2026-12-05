import { Alert, Group, Select, Stack, Text, TextInput } from '@mantine/core'
import { MonthPickerInput } from '@mantine/dates'
import { useDebouncedValue } from '@mantine/hooks'
import { IconFileInvoice, IconSearch } from '@tabler/icons-react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../../api/client'
import type { InvoiceRow, InvoiceStatus, Property } from '../../api/types'
import { formatMonth } from '../../dates'
import { Dash, DataTable, EmptyState, Money, PageHeader, RowKey, SectionCard, StatusBadge, TableSkeleton, type DataColumn } from '../../ui'
import { KIND_LABELS } from './lines'

const STATUS_OPTIONS: { value: InvoiceStatus; label: string }[] = [
  { value: 'draft', label: 'Draft' },
  { value: 'open', label: 'Open' },
  { value: 'closed', label: 'Closed' },
  { value: 'void', label: 'Void' },
]

const columns: DataColumn<InvoiceRow>[] = [
  { key: 'number', label: 'Invoice', render: (i) => <RowKey to={`/invoices/${i.id}`}>{i.number ?? 'Draft'}</RowKey> },
  {
    key: 'tenant',
    label: 'Tenant',
    render: (i) => (
      <Stack gap={0}>
        <span>{i.tenant_name}</span>
        <Text size="xs" c="dimmed">
          {i.account_number}
        </Text>
      </Stack>
    ),
  },
  {
    key: 'unit',
    label: 'Unit',
    render: (i) => (
      <>
        {i.unit_label}
        <Text span c="dimmed" inherit>
          {' · '}
          {i.property_name}
        </Text>
      </>
    ),
  },
  { key: 'period', label: 'Period', render: (i) => `${formatMonth(i.period)}${i.kind === 'monthly' ? '' : ` · ${KIND_LABELS[i.kind]}`}` },
  { key: 'status', label: 'Status', render: (i) => <StatusBadge status={i.status} /> },
  { key: 'total', label: 'Total', numeric: true, hideOnMobile: true, render: (i) => <Money value={i.total} kind="balance" /> },
  // A void invoice owes nothing: its charges were reversed on the statement.
  { key: 'due', label: 'Balance due', numeric: true, render: (i) => (i.status === 'void' ? <Dash /> : <Money value={i.balance_due} kind="balance" />) },
]

export function InvoicesPage() {
  const [q, setQ] = useState('')
  const [status, setStatus] = useState<string | null>(null)
  const [period, setPeriod] = useState<string | null>(null)
  const [propertyId, setPropertyId] = useState<string | null>(null)
  const [debounced] = useDebouncedValue(q.trim(), 250)
  const properties = useQuery({ queryKey: ['properties', { archived: false }], queryFn: () => api<Property[]>('/properties') })
  const filters = { q: debounced, status, period, propertyId }
  const { data, isLoading, isError, isPlaceholderData } = useQuery({
    queryKey: ['invoices', filters],
    queryFn: () => {
      const params = new URLSearchParams()
      if (status) params.set('status', status)
      if (period) params.set('period', period)
      if (propertyId) params.set('property_id', propertyId)
      if (debounced) params.set('q', debounced)
      const qs = params.toString()
      return api<InvoiceRow[]>(`/invoices${qs ? `?${qs}` : ''}`)
    },
    placeholderData: keepPreviousData,
  })
  const filtered = Boolean(debounced || status || period || propertyId)

  return (
    <>
      <PageHeader title="Invoices" description="Every invoice across the company, newest period first. Open one to see its lines and payments, or to void it." />
      <SectionCard flush>
        <Group className="tenms-section-head" gap="sm" wrap="wrap" px="md" py="sm" role="search">
          <TextInput
            aria-label="Search invoices"
            placeholder="Invoice no., tenant, account or unit"
            leftSection={<IconSearch size={16} stroke={1.75} />}
            value={q}
            onChange={(e) => setQ(e.currentTarget.value)}
            style={{ flex: '1 1 220px', maxWidth: 360 }}
          />
          <Select aria-label="Status" placeholder="Any status" data={STATUS_OPTIONS} value={status} onChange={setStatus} clearable w={150} />
          <MonthPickerInput aria-label="Period" placeholder="Any month" valueFormat="MMM YYYY" value={period} onChange={setPeriod} clearable w={160} />
          <Select
            aria-label="Property"
            placeholder="All properties"
            data={(properties.data ?? []).map((p) => ({ value: String(p.id), label: p.name }))}
            value={propertyId}
            onChange={setPropertyId}
            clearable
            searchable
            w={200}
          />
        </Group>
        {isLoading && <TableSkeleton cols={7} />}
        {isError && (
          <Alert color="red" variant="light" m="md">
            Could not load invoices.
          </Alert>
        )}
        {data && data.length === 0 && !filtered && (
          <EmptyState
            icon={<IconFileInvoice size={20} stroke={1.75} />}
            title="No invoices yet"
            description="Move-in invoices appear when you enrol a tenant; monthly invoices when you issue a billing run."
          />
        )}
        {data && data.length === 0 && filtered && <EmptyState title="No invoices match" description="Try a different search, or clear a filter." />}
        {data && data.length > 0 && (
          <div style={{ opacity: isPlaceholderData ? 0.6 : 1, transition: 'opacity 150ms ease-out' }}>
            <DataTable caption="Invoices" minWidth={860} rows={data} rowKey={(i) => i.id} columns={columns} />
          </div>
        )}
      </SectionCard>
    </>
  )
}
