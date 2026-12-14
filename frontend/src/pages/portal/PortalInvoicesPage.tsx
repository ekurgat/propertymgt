import { Alert, Box, Button, Group, Modal, SimpleGrid, Skeleton, Stack, Text, TextInput, Title } from '@mantine/core'
import { IconFileInvoice, IconSearch } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../../api/client'
import type { PortalInvoiceDetail, PortalInvoiceRow, PortalInvoices } from '../../api/types'
import { formatDate, formatMonth } from '../../dates'
import { formatKsh } from '../../format'
import { Dash, DataTable, EmptyState, Money, PageHeader, PdfPreviewButton, RowKey, SectionCard, StatCard, StatusBadge, TableSkeleton, useIsPhone, type DataColumn } from '../../ui'
import { InvoiceSummary } from '../invoices/InvoiceLines'
import { kindLabel, lineCategoryLabel } from '../invoices/lines'
import { methodLabel, plural } from '../payments/payments'
import { balanceTone, invoiceHref, matches, portalKeys } from './portal'
import { CopyValue, Pair } from './shared'

/** Lines and payments carry no id: number them for React keys. */
type Line = PortalInvoiceDetail['lines'][number] & { n: number }
type InvoicePayment = PortalInvoiceDetail['payments'][number] & { n: number }
const numbered = <T,>(xs: T[]) => xs.map((x, n) => ({ ...x, n }))

const periodLabel = (i: { period: string; kind: PortalInvoiceRow['kind'] }) =>
  `${formatMonth(i.period)}${i.kind === 'monthly' ? '' : ` · ${kindLabel(i.kind)}`}`

/** Paid in full (payments received, nothing left to pay): the invoice has a receipt. */
const isPaid = (i: { paid: string; balance_due: string }) => Number(i.paid) > 0 && Number(i.balance_due) <= 0

/** Preview the invoice, and its receipt once it is paid in full. */
function Documents({ inv, size = 'xs' }: { inv: { id: number; number: string; paid: string; balance_due: string }; size?: 'xs' | 'sm' }) {
  return (
    <Group gap={6} wrap="nowrap" justify="flex-end">
      <PdfPreviewButton path={`/portal/invoices/${inv.id}/pdf`} isPdfPath title={`Invoice ${inv.number}`} label="Preview" ariaLabel={`Preview invoice ${inv.number}`} size={size} />
      {isPaid(inv) && <PdfPreviewButton path={`/portal/invoices/${inv.id}/receipt`} isPdfPath title={`Receipt for ${inv.number}`} label="Receipt" ariaLabel={`Receipt for invoice ${inv.number}`} size={size} />}
    </Group>
  )
}

const columns: DataColumn<PortalInvoiceRow>[] = [
  { key: 'number', label: 'Invoice', render: (i) => <RowKey to={invoiceHref(i.id)}>{i.number}</RowKey> },
  { key: 'period', label: 'Month', render: periodLabel },
  { key: 'status', label: 'Status', render: (i) => <StatusBadge status={i.status} /> },
  { key: 'rent', label: 'Rent', numeric: true, hideOnMobile: true, render: (i) => <Money value={i.rent} /> },
  { key: 'water', label: 'Water', numeric: true, hideOnMobile: true, render: (i) => <Money value={i.water} /> },
  { key: 'internet', label: 'Internet', numeric: true, hideOnMobile: true, render: (i) => <Money value={i.internet} /> },
  { key: 'service', label: 'Service', numeric: true, hideOnMobile: true, render: (i) => <Money value={i.service_charge} /> },
  { key: 'total', label: 'Total', numeric: true, render: (i) => <Money value={i.total} kind="balance" /> },
  { key: 'paid', label: 'Paid', numeric: true, render: (i) => <Money value={i.paid} /> },
  { key: 'due', label: 'Balance due', numeric: true, render: (i) => <Money value={i.balance_due} kind="balance" /> },
  { key: 'documents', label: 'Documents', hideLabel: true, render: (i) => <Documents inv={i} /> },
]

const lineColumns: DataColumn<Line>[] = [
  {
    key: 'line',
    label: 'Charge',
    render: (l) => l.description,
  },
  { key: 'category', label: 'Category', render: (l) => lineCategoryLabel(l.category) },
  { key: 'detail', label: 'Quantity', render: (l) => (l.quantity && l.rate ? `${l.quantity}${l.category === 'water' ? ' m³' : ''} × ${formatKsh(l.rate)}` : <Dash />) },
  { key: 'amount', label: 'Amount', numeric: true, render: (l) => <Money value={l.amount} /> },
]

const invoicePaymentColumns: DataColumn<InvoicePayment>[] = [
  { key: 'date', label: 'Paid', render: (p) => <RowKey>{formatDate(p.paid_at)}</RowKey> },
  { key: 'reference', label: 'Reference', render: (p) => p.reference ?? methodLabel(p.method) },
  { key: 'amount', label: 'Amount', numeric: true, render: (p) => <Money value={p.amount} /> },
]

function InvoiceBody({ inv }: { inv: PortalInvoiceDetail }) {
  return (
    <Stack gap="lg">
      <dl className="tenms-stack-pairs">
        <Pair label="Status">
          <StatusBadge status={inv.status} />
        </Pair>
        <Pair label="Month">{periodLabel(inv)}</Pair>
        <Pair label="Unit">{`${inv.unit_label}, ${inv.property_name}`}</Pair>
        <Pair label="Billed on">{inv.billed_on ? formatDate(inv.billed_on) : <Dash />}</Pair>
        <Pair label="Due on">{inv.due_on ? formatDate(inv.due_on) : <Dash />}</Pair>
      </dl>
      <Box>
        <Title order={3} fz="h5" mb={4}>
          Charges
        </Title>
        {inv.lines.length ? (
          <DataTable pageSize={0} caption="Charges" layout="table" minWidth={280} rows={numbered(inv.lines)} rowKey={(l) => l.n} columns={lineColumns} />
        ) : (
          <Text size="sm" c="dimmed">
            No new charges on this invoice.
          </Text>
        )}
        <InvoiceSummary charges={inv.charges} balance_bf={inv.balance_bf} bf_provisional={false} total={inv.total} paid={inv.paid} balance_due={inv.balance_due} />
      </Box>
      {inv.payments.length > 0 && (
        <Box>
          <Title order={3} fz="h5" mb={4}>
            Payments
          </Title>
          <DataTable pageSize={0} caption="Payments against this invoice" layout="table" minWidth={280} rows={numbered(inv.payments)} rowKey={(p) => p.n} columns={invoicePaymentColumns} />
        </Box>
      )}
      <Box>
        <Title order={3} fz="h5" mb={4}>
          How to pay
        </Title>
        <dl className="tenms-stack-pairs">
          <Pair label="M-Pesa PayBill">{inv.paybill ? <CopyValue value={inv.paybill} label="PayBill number" /> : <Dash />}</Pair>
          <Pair label="Account number">
            <CopyValue value={inv.account_number} label="account number" />
          </Pair>
          {inv.token_paybill && (
            <Pair label="Electricity tokens">
              <CopyValue value={inv.token_paybill} label="token PayBill number" />
            </Pair>
          )}
        </dl>
      </Box>
    </Stack>
  )
}

function InvoiceModal({ id, onClose }: { id: number; onClose: () => void }) {
  const phone = useIsPhone()
  const { data: inv, isLoading, isError } = useQuery({ queryKey: portalKeys.invoice(id), queryFn: () => api<PortalInvoiceDetail>(`/portal/invoices/${id}`) })
  return (
    <Modal opened onClose={onClose} title={inv ? `Invoice ${inv.number}` : 'Invoice'} size="lg" fullScreen={phone} closeButtonProps={{ className: 'tenms-tap', 'aria-label': 'Close invoice' }}>
      {isError && (
        <Alert color="red" variant="light">
          This invoice could not be found.
        </Alert>
      )}
      {isLoading && <Skeleton height={320} />}
      {inv && (
        <>
          <InvoiceBody inv={inv} />
          <Group justify="flex-end" gap="sm" mt="lg">
            <Button variant="default" onClick={onClose}>
              Close
            </Button>
            {isPaid(inv) && <PdfPreviewButton path={`/portal/invoices/${inv.id}/receipt`} isPdfPath title={`Receipt for ${inv.number}`} label="Receipt" size="sm" />}
            <PdfPreviewButton path={`/portal/invoices/${inv.id}/pdf`} isPdfPath title={`Invoice ${inv.number}`} label="View PDF" variant="filled" size="sm" />
          </Group>
        </>
      )}
    </Modal>
  )
}

export function PortalInvoicesPage() {
  const [q, setQ] = useState('')
  const [params, setParams] = useSearchParams()
  const openId = Number(params.get('invoice')) || null
  const { data, isLoading, isError } = useQuery({ queryKey: portalKeys.invoices, queryFn: () => api<PortalInvoices>('/portal/invoices') })
  const rows = (data?.invoices ?? []).filter((i) => matches(q, i.number, i.property_name, i.unit_label, i.account_number, periodLabel(i), i.status))
  const closeModal = () =>
    setParams(
      (p) => {
        p.delete('invoice')
        return p
      },
      { replace: true },
    )

  return (
    <>
      <PageHeader title="Invoices" />
      <Stack gap="lg">
        {isError && (
          <Alert color="red" variant="light">
            Could not load your invoices.
          </Alert>
        )}
        {data && (
          <SimpleGrid cols={{ base: 1, xs: 3 }} spacing={{ base: 'md', sm: 'lg' }}>
            <StatCard label="Total invoiced" value={<Money value={data.total_invoiced} />} hint={`New charges on ${plural(data.invoices.length, 'invoice')}`} />
            <StatCard label="Total paid" value={<Money value={data.total_paid} />} hint="Payments matched to your invoices" />
            <StatCard label="Outstanding" value={<Money value={data.outstanding} kind="balance" />} tone={balanceTone(data.outstanding)} hint="Your balance today" />
          </SimpleGrid>
        )}
        <SectionCard
          flush
          title="Your invoices"
          actions={
            data && data.invoices.length > 0 ? (
              <TextInput
                aria-label="Search invoices"
                placeholder="Invoice no., month, unit"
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
          ) : !data || data.invoices.length === 0 ? (
            <EmptyState icon={<IconFileInvoice size={20} stroke={1.75} />} title="No invoices yet" description="Your invoices appear here as soon as your property manager issues them." />
          ) : rows.length === 0 ? (
            <EmptyState icon={<IconSearch size={20} stroke={1.75} />} title="No invoices match" description={`Nothing matches “${q.trim()}”. Try an invoice number or a month.`} />
          ) : (
            <DataTable caption="Your invoices" minWidth={960} rows={rows} rowKey={(i) => i.id} columns={columns} />
          )}
        </SectionCard>
      </Stack>
      {openId && <InvoiceModal id={openId} onClose={closeModal} />}
    </>
  )
}
