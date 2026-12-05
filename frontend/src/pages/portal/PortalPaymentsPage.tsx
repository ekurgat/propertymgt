import { Alert, Anchor, SimpleGrid, Stack, TextInput } from '@mantine/core'
import { IconCash, IconSearch } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import type { PortalPayment, PortalPayments } from '../../api/types'
import { formatDate, formatMonth } from '../../dates'
import { Dash, DataTable, EmptyState, Money, PageHeader, RowKey, SectionCard, StatCard, TableSkeleton, type DataColumn } from '../../ui'
import { methodLabel, plural } from '../payments/payments'
import { invoiceHref, matches, portalKeys } from './portal'

const columns: DataColumn<PortalPayment>[] = [
  { key: 'date', label: 'Date', render: (p) => <RowKey>{formatDate(p.paid_at)}</RowKey> },
  { key: 'amount', label: 'Amount', numeric: true, render: (p) => <Money value={p.amount} /> },
  { key: 'property', label: 'Property', render: (p) => `${p.unit_label}, ${p.property_name}` },
  { key: 'for_month', label: 'For month', render: (p) => (p.for_month ? formatMonth(p.for_month) : <Dash />) },
  { key: 'reference', label: 'Reference', render: (p) => p.reference ?? methodLabel(p.method) },
  {
    key: 'invoice',
    label: 'Invoice',
    render: (p) =>
      p.invoice_id ? (
        <Anchor component={Link} to={invoiceHref(p.invoice_id)} inherit>
          {p.invoice_number ?? 'Invoice'}
        </Anchor>
      ) : (
        <Dash />
      ),
  },
]

export function PortalPaymentsPage() {
  const [q, setQ] = useState('')
  const { data, isLoading, isError } = useQuery({ queryKey: portalKeys.payments, queryFn: () => api<PortalPayments>('/portal/payments') })
  const rows = (data?.payments ?? []).filter((p) =>
    matches(q, p.reference, p.property_name, p.unit_label, p.invoice_number, p.for_month && formatMonth(p.for_month), formatDate(p.paid_at), p.amount),
  )

  return (
    <>
      <PageHeader title="Payments" description="Every payment that reached your account, newest first." />
      <Stack gap="lg">
        {isError && (
          <Alert color="red" variant="light">
            Could not load your payments.
          </Alert>
        )}
        {data && (
          <SimpleGrid cols={{ base: 1, xs: 2, md: 3 }} spacing={{ base: 'md', sm: 'lg' }}>
            <StatCard label="Total paid" value={<Money value={data.total} />} hint="Matched to your tenancy" />
            <StatCard label="Payments" value={data.count} hint={data.count ? plural(data.count, 'payment') + ' received' : 'None received yet'} />
          </SimpleGrid>
        )}
        <SectionCard
          flush
          title="Your payments"
          description="A payment shows here once it is matched to your account number. Paid but not listed? Check the account number you used."
          actions={
            data && data.payments.length > 0 ? (
              <TextInput
                aria-label="Search payments"
                placeholder="Reference, month, invoice"
                leftSection={<IconSearch size={16} stroke={1.75} />}
                value={q}
                onChange={(e) => setQ(e.currentTarget.value)}
                w={{ base: '100%', xs: 260 }}
              />
            ) : undefined
          }
        >
          {isLoading ? (
            <TableSkeleton cols={6} />
          ) : !data || data.payments.length === 0 ? (
            <EmptyState icon={<IconCash size={20} stroke={1.75} />} title="No payments yet" description="Pay by M-Pesa to your PayBill and account number (see Overview). The payment appears here once it is matched." />
          ) : rows.length === 0 ? (
            <EmptyState icon={<IconSearch size={20} stroke={1.75} />} title="No payments match" description={`Nothing matches “${q.trim()}”. Try an M-Pesa reference or a month.`} />
          ) : (
            <DataTable caption="Your payments" minWidth={760} rows={rows} rowKey={(p) => p.id} columns={columns} />
          )}
        </SectionCard>
      </Stack>
    </>
  )
}
