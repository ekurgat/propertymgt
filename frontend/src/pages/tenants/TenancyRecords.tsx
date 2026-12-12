import { confirmAction } from '../../ui/confirm'
import { Alert, Anchor, Badge, Button, Group, Modal, Stack, Textarea } from '@mantine/core'
import { useForm } from '@mantine/form'
import { IconDroplet, IconFileInvoice, IconReceipt, IconReportMoney } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import type { LedgerEntry, TenancyInvoice, TenancyPayment, TenancyReading } from '../../api/types'
import { usePermissions } from '../../auth/permissions'
import { formatDate, formatMonth } from '../../dates'
import { notifyError, notifyOk } from '../../lib'
import { Dash, DataTable, EmptyState, Money, PdfPreviewButton, RowKey, SectionCard, StatusBadge, TableSkeleton, type DataColumn } from '../../ui'
import { categoryLabel } from './chargeDrafts'
import { methodLabel } from '../payments/payments'
import { fromCents, toCents } from '../../format'

const KIND_LABELS: Record<string, string> = { move_in: 'Move-in', monthly: 'Monthly', final: 'Final' }

/** Loading, error and empty handling shared by the tenancy record tabs. */
function Records<T>(props: {
  title: string
  path: string
  queryKey: unknown[]
  cols: number
  empty: { title: string; description: string; icon: ReactNode }
  description?: (rows: T[]) => ReactNode
  /** Controls on the card head (Preview PDF). */
  actions?: ReactNode
  table: (rows: T[]) => ReactNode
}) {
  const { data, isLoading, isError } = useQuery({ queryKey: props.queryKey, queryFn: () => api<T[]>(props.path) })
  return (
    <SectionCard flush title={props.title} description={data && data.length > 0 ? props.description?.(data) : undefined} actions={props.actions}>
      {isLoading && <TableSkeleton cols={props.cols} />}
      {isError && (
        <Alert color="red" variant="light" m="md">
          Could not load {props.title.toLowerCase()}.
        </Alert>
      )}
      {data && data.length === 0 && <EmptyState icon={props.empty.icon} title={props.empty.title} description={props.empty.description} />}
      {data && data.length > 0 && props.table(data)}
    </SectionCard>
  )
}

const abs = (v: string) => v.replace(/^-/, '')

function ledgerColumns(onWaive?: (e: LedgerEntry) => void): DataColumn<LedgerEntry>[] {
  return [
  { key: 'date', label: 'Date', render: (e) => <RowKey>{formatDate(e.entry_date)}</RowKey> },
  { key: 'description', label: 'Description', render: (e) => (
      <Group gap="xs" wrap="nowrap">
        <span>{e.description ?? categoryLabel(e.category)}</span>
        {e.penalty_id !== null && e.penalty_waived && (
          <Badge variant="light" color="gray" size="sm">
            Waived
          </Badge>
        )}
        {e.penalty_id !== null && !e.penalty_waived && onWaive && (
          <Button size="compact-xs" variant="default" onClick={() => onWaive(e)}>
            Waive
          </Button>
        )}
      </Group>
    ),
  },
  { key: 'charges', label: 'Charges', numeric: true, hideOnMobile: true, render: (e) => (toCents(e.amount) > 0 ? <Money value={e.amount} /> : <Dash />) },
  { key: 'credits', label: 'Credits', numeric: true, hideOnMobile: true, render: (e) => (toCents(e.amount) < 0 ? <Money value={abs(e.amount)} /> : <Dash />) },
  // phones: one signed figure; a credit (payment, adjustment) prints with a minus sign
  { key: 'amount', label: 'Amount', numeric: true, mobileOnly: true, render: (e) => <Money value={e.amount} /> },
  { key: 'balance', label: 'Balance', numeric: true, render: (e) => <Money value={e.balance} kind="balance" /> },
]
}

function WaiveModal({ entry, tenancyId, onClose }: { entry: LedgerEntry | null; tenancyId: number; onClose: () => void }) {
  const qc = useQueryClient()
  const form = useForm({ initialValues: { reason: '' }, validate: { reason: (v) => (v.trim() ? null : 'A reason is required') } })
  // Reset on every close so a reason typed for one penalty is never submitted for another.
  const close = () => {
    form.reset()
    onClose()
  }
  const waive = useMutation({
    mutationFn: (reason: string) => api(`/penalties/${entry?.penalty_id}/waive`, { method: 'POST', json: { reason } }),
    onSuccess: async () => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: ['tenancy', tenancyId, 'ledger'] }),
        qc.invalidateQueries({ queryKey: ['tenant'] }),
      ])
      notifyOk('Penalty waived')
      close()
    },
    onError: notifyError,
  })
  return (
    <Modal opened={entry !== null} onClose={close} title="Waive late penalty">
      <form onSubmit={form.onSubmit((v) => confirmAction({ title: 'Waive this late penalty?', confirm: 'Waive penalty', onConfirm: () => waive.mutate(v.reason.trim()) }))}>
        <Stack gap="md">
          <Textarea label="Reason" description="Kept on the audit trail." required maxLength={200} data-autofocus {...form.getInputProps('reason')} />
          <Group justify="flex-end" gap="sm">
            <Button variant="default" onClick={close}>
              Cancel
            </Button>
            <Button type="submit" loading={waive.isPending}>
              Waive penalty
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

export function StatementTab({ tenancyId }: { tenancyId: number }) {
  const { can } = usePermissions()
  const isAdmin = can('penalties.waive')
  const [target, setTarget] = useState<LedgerEntry | null>(null)
  return (
    <>
      <WaiveModal entry={target} tenancyId={tenancyId} onClose={() => setTarget(null)} />
      <Records<LedgerEntry>
        title="Statement"
        path={`/tenancies/${tenancyId}/ledger`}
        queryKey={['tenancy', tenancyId, 'ledger']}
        cols={5}
        actions={<PdfPreviewButton path={`/tenancies/${tenancyId}/statement`} title="Statement of account" />}
        description={(rows) => `${rows.length} entries, oldest first. Charges raise the balance; payments and credits lower it.`}
        empty={{ icon: <IconReportMoney size={20} stroke={1.75} />, title: 'No entries yet', description: 'Invoices, payments and adjustments for this tenancy appear here.' }}
        table={(rows) => <DataTable caption="Statement" minWidth={720} rows={rows} rowKey={(e) => e.id} columns={ledgerColumns(isAdmin ? setTarget : undefined)} />}
      />
    </>
  )
}

const invoiceColumns: DataColumn<TenancyInvoice>[] = [
  { key: 'number', label: 'Invoice', render: (i) => <RowKey to={`/invoices/${i.id}`}>{i.number ?? 'Draft'}</RowKey> },
  { key: 'period', label: 'Period', render: (i) => formatMonth(i.period) },
  { key: 'kind', label: 'Kind', render: (i) => KIND_LABELS[i.kind] ?? i.kind, hideOnMobile: true },
  { key: 'status', label: 'Status', render: (i) => <StatusBadge status={i.status} /> },
  { key: 'charges', label: 'Charges', numeric: true, render: (i) => <Money value={i.charges} />, hideOnMobile: true },
  { key: 'total', label: 'Total', numeric: true, render: (i) => <Money value={i.total} kind="balance" /> },
  { key: 'due', label: 'Balance due', numeric: true, render: (i) => <Money value={i.balance_due} kind="balance" /> },
  {
    key: 'pdf',
    label: 'PDF',
    hideLabel: true,
    width: 64,
    render: (i) =>
      i.number && (
        <PdfPreviewButton path={`/invoices/${i.id}/pdf`} isPdfPath title={`Invoice ${i.number}`} label="PDF" ariaLabel={`Invoice ${i.number} PDF`} variant="subtle" />
      ),
  },
]

export function InvoicesTab({ tenancyId }: { tenancyId: number }) {
  return (
    <Records<TenancyInvoice>
      title="Invoices"
      path={`/tenancies/${tenancyId}/invoices`}
      queryKey={['tenancy', tenancyId, 'invoices']}
      cols={7}
      empty={{ icon: <IconFileInvoice size={20} stroke={1.75} />, title: 'No invoices yet', description: 'The move-in invoice and every monthly invoice for this tenancy appear here.' }}
      table={(rows) => <DataTable caption="Invoices" minWidth={760} rows={rows} rowKey={(i) => i.id} columns={invoiceColumns} />}
    />
  )
}

function paymentColumns(invoiceNumbers: Map<number, string | null>): DataColumn<TenancyPayment>[] {
  return [
    { key: 'date', label: 'Date', render: (p) => <RowKey>{formatDate(p.paid_at)}</RowKey> },
    { key: 'reference', label: 'Reference', render: (p) => p.reference ?? <Dash /> },
    { key: 'method', label: 'Method', render: (p) => methodLabel(p.method) },
    {
      key: 'invoice',
      label: 'Invoice',
      render: (p) =>
        p.invoice_id ? (
          <Anchor component={Link} to={`/invoices/${p.invoice_id}`} className="tenms-anchor" inherit>
            {invoiceNumbers.get(p.invoice_id) ?? 'View invoice'}
          </Anchor>
        ) : (
          <Dash />
        ),
    },
    { key: 'status', label: 'Status', render: (p) => <StatusBadge status={p.status} /> },
    { key: 'amount', label: 'Amount', numeric: true, render: (p) => <Money value={p.amount} /> },
  ]
}

export function PaymentsTab({ tenancyId }: { tenancyId: number }) {
  // Payments carry only invoice_id; the tenancy's invoice list (shared with the Invoices tab) names them.
  const invoices = useQuery({ queryKey: ['tenancy', tenancyId, 'invoices'], queryFn: () => api<TenancyInvoice[]>(`/tenancies/${tenancyId}/invoices`) })
  const numbers = new Map((invoices.data ?? []).map((i) => [i.id, i.number]))
  return (
    <Records<TenancyPayment>
      title="Payments"
      path={`/tenancies/${tenancyId}/payments`}
      queryKey={['tenancy', tenancyId, 'payments']}
      cols={6}
      empty={{ icon: <IconReceipt size={20} stroke={1.75} />, title: 'No payments yet', description: 'Payments matched to this account number appear here, newest first.' }}
      table={(rows) => <DataTable caption="Payments" minWidth={680} rows={rows} rowKey={(p) => p.id} columns={paymentColumns(numbers)} />}
    />
  )
}

type ReadingRow = TenancyReading & { consumption: string | null }

const readingColumns: DataColumn<ReadingRow>[] = [
  { key: 'date', label: 'Date', render: (r) => <RowKey>{formatDate(r.reading_date)}</RowKey> },
  { key: 'value', label: 'Reading', numeric: true, render: (r) => `${r.value} m³` },
  { key: 'used', label: 'Used', numeric: true, render: (r) => (r.consumption === null ? 'Opening' : `${r.consumption} m³`) },
]

export function WaterTab({ tenancyId }: { tenancyId: number }) {
  return (
    <Records<TenancyReading>
      title="Water readings"
      path={`/tenancies/${tenancyId}/readings`}
      queryKey={['tenancy', tenancyId, 'readings']}
      cols={3}
      description={() => 'Meter readings during this tenancy, from the opening reading.'}
      empty={{ icon: <IconDroplet size={20} stroke={1.75} />, title: 'No readings yet', description: 'Readings entered on the meter readings page for this unit appear here.' }}
      table={(rows) => {
        const withUse: ReadingRow[] = rows.map((r, i) => ({
          ...r,
          consumption: i === 0 ? null : fromCents(toCents(r.value) - toCents(rows[i - 1].value)),
        }))
        return <DataTable caption="Water readings" minWidth={420} rows={withUse} rowKey={(r) => r.id} columns={readingColumns} />
      }}
    />
  )
}
