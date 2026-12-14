import { confirmAction } from '../../ui/confirm'
import { Alert, Anchor, Button, Group, Modal, SimpleGrid, Skeleton, Stack, Text, Textarea } from '@mantine/core'
import { useForm } from '@mantine/form'
import { IconBan, IconCalendar, IconCash, IconFileInvoice, IconHash, IconHome, IconReceipt, IconUser } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../../api/client'
import type { InvoiceDetail, InvoicePaymentRef } from '../../api/types'
import { formatDate, formatMonth } from '../../dates'
import { toCents } from '../../format'
import { notifyError, notifyOk } from '../../lib'
import { Dash, DataTable, EmptyState, Money, PageHeader, PdfPreviewButton, RowKey, SectionCard, StatCard, StatusBadge, type DataColumn } from '../../ui'
import { InvoiceLines } from './InvoiceLines'
import { KIND_LABELS } from './lines'
import { methodLabel } from '../payments/payments'
import { RecordPaymentModal } from '../payments/PaymentModals'
import { usePermissions } from '../../auth/permissions'


const paymentColumns: DataColumn<InvoicePaymentRef>[] = [
  { key: 'date', label: 'Date', render: (p) => <RowKey>{formatDate(p.paid_at)}</RowKey> },
  { key: 'reference', label: 'Reference', render: (p) => p.reference ?? <Dash /> },
  { key: 'method', label: 'Method', render: (p) => methodLabel(p.method) },
  { key: 'status', label: 'Status', render: (p) => <StatusBadge status={p.status} /> },
  { key: 'amount', label: 'Amount', numeric: true, render: (p) => <Money value={p.amount} /> },
]

function Pair({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="tenms-stack-pair">
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}

function VoidModal({ invoice, onClose }: { invoice: InvoiceDetail; onClose: () => void }) {
  const qc = useQueryClient()
  const form = useForm({ initialValues: { reason: '' }, validate: { reason: (v) => (v.trim() ? null : 'Say why the invoice is being voided') } })
  const voidIt = useMutation({
    mutationFn: (reason: string) => api<InvoiceDetail>(`/invoices/${invoice.id}/void`, { method: 'POST', json: { reason } }),
    onSuccess: (next) => {
      qc.setQueryData(['invoice', invoice.id], next)
      void qc.invalidateQueries({ queryKey: ['invoices'] })
      void qc.invalidateQueries({ queryKey: ['billing-run'] })
      void qc.invalidateQueries({ queryKey: ['billing-runs'] })
      void qc.invalidateQueries({ queryKey: ['tenancy', invoice.tenancy_id] })
      void qc.invalidateQueries({ queryKey: ['tenant', invoice.tenant_id] })
      void qc.invalidateQueries({ queryKey: ['tenants'] })
      notifyOk(`Invoice ${invoice.number} voided`)
      onClose()
    },
    onError: notifyError,
  })
  return (
    <Modal opened onClose={onClose} title={`Void invoice ${invoice.number}`}>
      <form onSubmit={form.onSubmit((v) => confirmAction({ title: `Void invoice ${invoice.number}?`, confirm: 'Void invoice', danger: true, onConfirm: () => voidIt.mutate(v.reason.trim()) }))} noValidate>
        <Stack gap="md">
          <Text size="sm">
            Reverses its <Money value={invoice.charges} /> of charges on the tenant&apos;s statement and re-opens the invoice it closed. The number stays used.
            An invoice with payments against it cannot be voided.
          </Text>
          {invoice.kind === 'final' && (
            <Alert color="orange" variant="light">
              This is the final invoice. Move-out charges, the final water bill and the deposit applied on it are reversed and cannot be billed again.
            </Alert>
          )}
          <Textarea label="Reason" required rows={3} placeholder="Billed the wrong unit" data-autofocus {...form.getInputProps('reason')} />
          <Group justify="flex-end" gap="sm" mt="xs">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" color="red" loading={voidIt.isPending}>
              Void invoice
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

const paidHint = (n: number) => (n === 0 ? 'No payments yet' : `${n} payment${n === 1 ? '' : 's'} against this invoice`)

function dueTone(balanceDue: string): 'default' | 'debit' | 'credit' {
  const c = toCents(balanceDue)
  return c > 0 ? 'debit' : c < 0 ? 'credit' : 'default'
}

export function InvoiceDetailPage() {
  const { can } = usePermissions()
  const id = Number(useParams().id)
  const [voiding, setVoiding] = useState(false)
  const [paying, setPaying] = useState(false)
  const { data: inv, isLoading, isError } = useQuery({ queryKey: ['invoice', id], queryFn: () => api<InvoiceDetail>(`/invoices/${id}`) })

  if (isError)
    return (
      <>
        <PageHeader title="Invoice" back={{ to: '/invoices', label: 'Invoices' }} />
        <Alert color="red" variant="light">
          Invoice not found.
        </Alert>
      </>
    )

  const title = inv ? (inv.number ? `Invoice ${inv.number}` : 'Draft invoice') : <Skeleton height={28} width={240} radius="sm" />
  return (
    <div className="tenms-dense">
      <PageHeader
        back={{ to: '/invoices', label: 'Invoices' }}
        title={title}
        lead={
          <span className="tenms-avatar tenms-avatar-lg" aria-hidden>
            <IconFileInvoice size={22} stroke={1.6} />
          </span>
        }
        description={
          inv && (
            <span className="tenms-meta">
            <span>
                <IconUser size={14} stroke={1.75} aria-hidden />
                {inv.tenant_name}
              </span>
            <span>
                <IconHome size={14} stroke={1.75} aria-hidden />
                {inv.unit_label}, {inv.property_name}
              </span>
            <span>
                <IconHash size={14} stroke={1.75} aria-hidden />
                Account {inv.account_number}
              </span>
            <span>
                <IconCalendar size={14} stroke={1.75} aria-hidden />
                {formatMonth(inv.period)}
              </span>
          </span>
          )
        }
        actions={
          inv && (
            <>
              <PdfPreviewButton path={`/invoices/${inv.id}/pdf`} isPdfPath title={`Invoice ${inv.number ?? 'draft'}`} label="View PDF" size="sm" />
              {(inv.status === 'open' || inv.status === 'closed') && Number(inv.paid) > 0 && Number(inv.balance_due) <= 0 && (
                <PdfPreviewButton path={`/invoices/${inv.id}/receipt`} isPdfPath title={`Receipt for ${inv.number}`} label="Receipt" size="sm" />
              )}
              {inv.status === 'open' && can('invoices.void') && (
                <Button variant="default" leftSection={<IconBan size={16} stroke={2} />} onClick={() => setVoiding(true)}>
                  Void
                </Button>
              )}
              {inv.status === 'open' && toCents(inv.balance_due) > 0 && can('payments.record') && (
                <Button leftSection={<IconCash size={16} stroke={2} />} onClick={() => setPaying(true)}>
                  Record payment
                </Button>
              )}
            </>
          )
        }
      />
      {isLoading && <Skeleton height={88} mb="md" />}
      {inv && (
        <Stack gap="md">
          <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }} spacing="md">
            <StatCard
              label={inv.bf_provisional ? 'Balance B/F (provisional)' : 'Balance B/F'}
              value={<Money value={inv.balance_bf} kind="balance" />}
              hint={inv.bf_provisional ? 'The current balance; fixed when the invoice is issued' : 'The balance before this invoice'}
            />
            <StatCard label="Total" value={<Money value={inv.total} kind="balance" />} hint={<>B/F plus <Money value={inv.charges} /> new charges</>} />
            <StatCard label="Paid" value={<Money value={inv.paid} />} hint={paidHint(inv.payments.filter((p) => p.status === 'matched').length)} />
            <StatCard
              label="Balance due"
              value={inv.status === 'void' ? <Dash /> : <Money value={inv.balance_due} kind="balance" />}
              tone={inv.status === 'void' ? 'default' : dueTone(inv.balance_due)}
              hint={inv.status === 'void' ? 'Void: nothing is owed on it' : inv.due_on ? `Due ${formatDate(inv.due_on)}` : undefined}
            />
          </SimpleGrid>
          {inv.status === 'void' && (
            <Alert color="gray" variant="light" title="This invoice is void">
              {inv.void_reason ?? 'No reason recorded.'} Its charges were reversed on the tenant&apos;s statement.
            </Alert>
          )}
          <SectionCard
            flush
            title="Lines"
            description={
              <>
                New charges <Money value={inv.charges} />
                {inv.status === 'draft' ? '. This is a draft: lines can still be changed.' : ''}
              </>
            }
          >
            <InvoiceLines invoiceId={inv.id} lines={inv.lines} editable={inv.status === 'draft'} />
          </SectionCard>
          <SimpleGrid cols={{ base: 1, md: 2 }} spacing="md">
            <SectionCard title="Details">
              <dl className="tenms-stack-pairs">
                <Pair label="Status">
                  <StatusBadge status={inv.status} />
                </Pair>
                <Pair label="Kind">{KIND_LABELS[inv.kind]}</Pair>
                <Pair label="Period">{formatMonth(inv.period)}</Pair>
                <Pair label="Billed on">{inv.billed_on ? formatDate(inv.billed_on) : <Dash />}</Pair>
                <Pair label="Due on">{inv.due_on ? formatDate(inv.due_on) : <Dash />}</Pair>
                <Pair label="Issued">{inv.issued_at ? formatDate(inv.issued_at) : <Dash />}</Pair>
                <Pair label="Tenant">
                  <Anchor component={Link} to={`/tenants/${inv.tenant_id}`} className="tenms-anchor" inherit>
                    {inv.tenant_name}
                  </Anchor>
                </Pair>
                {inv.billing_run_id && (
                  <Pair label="Billing run">
                    <Anchor component={Link} to={`/billing/${inv.billing_run_id}`} className="tenms-anchor" inherit>
                      {formatMonth(inv.period)} run
                    </Anchor>
                  </Pair>
                )}
              </dl>
            </SectionCard>
            <SectionCard flush title="Payments">
              {inv.payments.length ? (
                <DataTable caption="Payments" minWidth={480} rows={inv.payments} rowKey={(p) => p.id} columns={paymentColumns} />
              ) : (
                <EmptyState icon={<IconReceipt size={20} stroke={1.75} />} title="No payments yet" description="Payments matched to this invoice appear here." />
              )}
            </SectionCard>
          </SimpleGrid>
        </Stack>
      )}
      {voiding && inv && <VoidModal invoice={inv} onClose={() => setVoiding(false)} />}
      {paying && inv && (
        <RecordPaymentModal
          tenancy={{ tenancyId: inv.tenancy_id, label: `${inv.tenant_name} · ${inv.account_number}`, amount: inv.balance_due }}
          onClose={() => setPaying(false)}
        />
      )}
    </div>
  )
}
