import { Button, Group, VisuallyHidden } from '@mantine/core'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../../api/client'
import type { Inbox, InboxInvoice } from '../../api/types'
import { formatDate, formatMonth } from '../../dates'
import { InvoiceEmailModal } from '../platform/InvoiceEmailModal'
import { DataTable, EmptyState, Money, PageHeader, PdfPreviewModal, RowKey, SectionCard, StatusBadge, TableSkeleton, type DataColumn } from '../../ui'

const INBOX_KEY = ['inbox']

export function InboxPage() {
  const qc = useQueryClient()
  const { data, isLoading, isError } = useQuery({ queryKey: INBOX_KEY, queryFn: () => api<Inbox>('/inbox') })
  const [open, setOpen] = useState<InboxInvoice | null>(null)
  const [email, setEmail] = useState<InboxInvoice | null>(null)
  const [receipt, setReceipt] = useState<InboxInvoice | null>(null)
  const read = useMutation({
    mutationFn: (id: number) => api('/inbox/read', { method: 'POST', json: { invoice_id: id } }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: INBOX_KEY }),
  })
  const markRead = (i: InboxInvoice) => {
    if (!i.read) read.mutate(i.id)
  }
  const view = (i: InboxInvoice) => {
    setOpen(i)
    markRead(i)
  }
  const columns: DataColumn<InboxInvoice>[] = [
    {
      key: 'number',
      label: 'Invoice',
      render: (i) => (
        <span className="tenms-inbox-key" data-unread={!i.read || undefined}>
          <RowKey>{i.number}</RowKey>
          {!i.read && <VisuallyHidden>, unread</VisuallyHidden>}
        </span>
      ),
    },
    { key: 'period', label: 'Month', render: (i) => formatMonth(i.period) },
    { key: 'units', label: 'Units', numeric: true, render: (i) => i.unit_count },
    { key: 'total', label: 'Total', numeric: true, render: (i) => <Money value={i.total} /> },
    { key: 'status', label: 'Status', render: (i) => <StatusBadge status={i.status} /> },
    { key: 'sent', label: 'Sent', numeric: true, render: (i) => formatDate(i.issued_on) },
    { key: 'due', label: 'Due', numeric: true, render: (i) => formatDate(i.due_on) },
    {
      key: 'actions',
      label: 'Actions',
      hideLabel: true,
      render: (i) => (
        <Group gap="xs" wrap="nowrap" justify="flex-end">
          <Button size="xs" variant="default" onClick={() => view(i)} aria-label={`View invoice ${i.number}`}>
            View invoice
          </Button>
          {i.status === 'paid' && (
            <Button size="xs" variant="default" onClick={() => setReceipt(i)} aria-label={`Receipt for ${i.number}`}>
              Receipt
            </Button>
          )}
          <Button
            size="xs"
            variant="default"
            onClick={() => {
              setEmail(i)
              markRead(i)
            }}
            aria-label={`View email for ${i.number}`}
          >
            View email
          </Button>
        </Group>
      ),
    },
  ]
  return (
    <>
      <PageHeader title="Inbox" description="Invoices for your TenMS subscription. Each is also emailed to your company's admins with the same PDF attached." />
      <SectionCard flush>
        {isLoading && <TableSkeleton cols={6} />}
        {isError && <EmptyState title="Could not load your inbox" description="Refresh the page to try again." />}
        {data && data.invoices.length === 0 && <EmptyState title="Nothing here yet" description="Your TenMS invoices appear here when they are sent." />}
        {data && data.invoices.length > 0 && <DataTable caption="TenMS invoices" minWidth={820} rows={data.invoices} rowKey={(i) => i.id} columns={columns} />}
      </SectionCard>
      {email && (
        <InvoiceEmailModal
          invoice={email}
          onClose={() => setEmail(null)}
          onViewInvoice={() => {
            setOpen(email)
            setEmail(null)
          }}
        />
      )}
      {receipt && <PdfPreviewModal opened onClose={() => setReceipt(null)} title={`Receipt for ${receipt.number}`} path={`/inbox/receipt?invoice_id=${receipt.id}`} filename={`Receipt-${receipt.number}.pdf`} />}
      {open && <PdfPreviewModal opened onClose={() => setOpen(null)} title={`Invoice ${open.number}`} path={`/inbox/invoice?invoice_id=${open.id}`} filename={`Invoice-${open.number}.pdf`} />}
    </>
  )
}
