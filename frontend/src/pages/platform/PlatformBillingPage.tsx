import { Button, Group, Modal, NumberInput, Select, SimpleGrid, Stack, Switch, Tabs, Text, TextInput, Textarea } from '@mantine/core'
import { DateInput } from '@mantine/dates'
import { useForm } from '@mantine/form'
import { IconFileInvoice, IconReceipt2 } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../../api/client'
import type { CompanyPlan, PlatformBilling, PlatformInvoice } from '../../api/types'
import { formatDate, formatMonth, todayISO } from '../../dates'
import { formatKsh, fromCents, ordinal, toCents } from '../../format'
import { notifyError, notifyOk } from '../../lib'
import { plural } from '../payments/payments'
import { confirmAction } from '../../ui/confirm'
import { InvoiceEmailModal } from './InvoiceEmailModal'
import { Dash, DataTable, EmptyState, Money, PageHeader, PdfPreviewModal, RowKey, SectionCard, StatCard, StatusBadge, TableSkeleton, type DataColumn } from '../../ui'

const KEY = ['platform-billing']
const METHODS = ['M-Pesa', 'Bank transfer', 'Cheque', 'Cash']
const sum = (values: string[]) => fromCents(values.reduce((t, v) => t + toCents(v), 0))

function useRefresh() {
  const qc = useQueryClient()
  return () => void qc.invalidateQueries({ queryKey: KEY })
}

function PlanModal({ plan, onClose }: { plan: CompanyPlan; onClose: () => void }) {
  const refresh = useRefresh()
  const form = useForm({
    initialValues: {
      onboarding_fee: Number(plan.onboarding_fee),
      rate_1_10: Number(plan.rate_1_10),
      rate_11_20: Number(plan.rate_11_20),
      rate_21_plus: Number(plan.rate_21_plus),
      invoice_day: plan.invoice_day,
      billing_enabled: plan.billing_enabled,
    },
    validate: {
      invoice_day: (v) => (Number.isInteger(v) && v >= 1 && v <= 28 ? null : 'Choose a day from 1 to 28'),
    },
  })
  const save = useMutation({
    mutationFn: (v: typeof form.values) =>
      api<CompanyPlan>(`/platform/billing/plans/${plan.company_id}`, {
        method: 'PUT',
        json: { ...v, onboarding_fee: String(v.onboarding_fee || 0), rate_1_10: String(v.rate_1_10 || 0), rate_11_20: String(v.rate_11_20 || 0), rate_21_plus: String(v.rate_21_plus || 0) },
      }),
    onSuccess: () => {
      refresh()
      notifyOk(`Charges for ${plan.company_name} saved`)
      onClose()
    },
    onError: notifyError,
  })
  const money = { min: 0, decimalScale: 2, allowNegative: false, thousandSeparator: ',', prefix: 'KSh ', hideControls: true } as const
  return (
    <Modal opened onClose={onClose} title={`Charges for ${plan.company_name}`} size="lg">
      <form onSubmit={form.onSubmit((v) => confirmAction({ title: `Save charges for ${plan.company_name}?`, message: 'They apply from the next invoice.', confirm: 'Save charges', onConfirm: () => save.mutate(v) }))} noValidate>
        <Stack gap="md">
          <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="md">
            <NumberInput label="Onboarding fee" description={plan.onboarding_billed ? 'Already billed on the first invoice' : 'Charged once, on the first invoice'} {...money} {...form.getInputProps('onboarding_fee')} />
            <NumberInput label="Invoice day" description="Day of the month the invoice is sent" min={1} max={28} allowDecimal={false} allowNegative={false} {...form.getInputProps('invoice_day')} />
          </SimpleGrid>
          <SimpleGrid cols={{ base: 1, sm: 3 }} spacing="md">
            <NumberInput label="1 to 10 units" description="Per unit per month" {...money} {...form.getInputProps('rate_1_10')} />
            <NumberInput label="11 to 20 units" description="Per unit per month" {...money} {...form.getInputProps('rate_11_20')} />
            <NumberInput label="21 units and above" description="Per unit per month" {...money} {...form.getInputProps('rate_21_plus')} />
          </SimpleGrid>
          <Text size="sm" c="dimmed">
            One rate applies to every unit: the rate of the band the company&apos;s unit count falls in. {plan.company_name} has {plural(plan.units, 'unit')} now.
          </Text>
          <Switch label="Send this company a monthly invoice" {...form.getInputProps('billing_enabled', { type: 'checkbox' })} />
          <Group justify="flex-end" gap="sm">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={save.isPending}>
              Save charges
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

function PayModal({ invoice, onClose }: { invoice: PlatformInvoice; onClose: () => void }) {
  const refresh = useRefresh()
  const form = useForm({
    initialValues: { paid_on: todayISO(), method: METHODS[0], reference: '' },
    validate: { paid_on: (v) => (v ? null : 'Choose the date it was paid') },
  })
  const pay = useMutation({
    mutationFn: (v: typeof form.values) => api<PlatformInvoice>(`/platform/billing/invoices/${invoice.id}/pay`, { method: 'POST', json: v }),
    onSuccess: () => {
      refresh()
      notifyOk(`${invoice.number} marked paid`)
      onClose()
    },
    onError: notifyError,
  })
  return (
    <Modal opened onClose={onClose} title={`Mark ${invoice.number} paid`}>
      <form onSubmit={form.onSubmit((v) => confirmAction({ title: `Mark ${invoice.number} paid?`, message: `${invoice.company_name}, ${formatKsh(invoice.total)}.`, confirm: 'Mark paid', onConfirm: () => pay.mutate(v) }))} noValidate>
        <Stack gap="md">
          <Text size="sm">
            {invoice.company_name} paid <Money value={invoice.total} /> for {formatMonth(invoice.period)}.
          </Text>
          <DateInput label="Date paid" required valueFormat="D MMM YYYY" maxDate={todayISO()} {...form.getInputProps('paid_on')} />
          <Select label="Paid by" data={METHODS} allowDeselect={false} {...form.getInputProps('method')} />
          <TextInput label="Reference" placeholder="M-Pesa code or bank reference" maxLength={80} {...form.getInputProps('reference')} />
          <Group justify="flex-end" gap="sm">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={pay.isPending}>
              Mark paid
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

function VoidModal({ invoice, onClose }: { invoice: PlatformInvoice; onClose: () => void }) {
  const refresh = useRefresh()
  const form = useForm({ initialValues: { reason: '' }, validate: { reason: (v) => (v.trim() ? null : 'Say why the invoice is being voided') } })
  const voidIt = useMutation({
    mutationFn: (reason: string) => api<PlatformInvoice>(`/platform/billing/invoices/${invoice.id}/void`, { method: 'POST', json: { reason } }),
    onSuccess: () => {
      refresh()
      notifyOk(`${invoice.number} voided`)
      onClose()
    },
    onError: notifyError,
  })
  return (
    <Modal opened onClose={onClose} title={`Void ${invoice.number}`}>
      <form onSubmit={form.onSubmit((v) => confirmAction({ title: `Void ${invoice.number}?`, confirm: 'Void invoice', danger: true, onConfirm: () => voidIt.mutate(v.reason.trim()) }))} noValidate>
        <Stack gap="md">
          <Text size="sm">
            The invoice leaves {invoice.company_name}&apos;s inbox. A new one for {formatMonth(invoice.period)} is sent the next time invoices are generated.
          </Text>
          <Textarea label="Reason" required rows={3} maxLength={300} data-autofocus {...form.getInputProps('reason')} />
          <Group justify="flex-end" gap="sm">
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

const useBilling = () => useQuery({ queryKey: KEY, queryFn: () => api<PlatformBilling>('/platform/billing') })

/** Billing -> Charges: what each company is charged. */
function ChargesTab() {
  const { data, isLoading, isError } = useBilling()
  const [editing, setEditing] = useState<CompanyPlan | null>(null)
  const columns: DataColumn<CompanyPlan>[] = [
    { key: 'company', label: 'Company', render: (p) => <RowKey>{p.company_name}</RowKey> },
    { key: 'status', label: 'Status', render: (p) => <StatusBadge status={p.company_status} /> },
    { key: 'units', label: 'Units', numeric: true, render: (p) => p.units },
    { key: 'rate', label: 'Rate per unit', numeric: true, render: (p) => (p.units ? <Money value={p.unit_rate} /> : <Dash />) },
    { key: 'monthly', label: 'Monthly', numeric: true, render: (p) => <Money value={p.monthly} /> },
    { key: 'onboarding', label: 'Onboarding', numeric: true, render: (p) => <Money value={p.onboarding_fee} /> },
    { key: 'day', label: 'Invoice day', numeric: true, render: (p) => (p.billing_enabled ? ordinal(p.invoice_day) : 'Off') },
    { key: 'outstanding', label: 'Unpaid', numeric: true, render: (p) => (toCents(p.outstanding) ? <Money value={p.outstanding} /> : <Dash />) },
    {
      key: 'actions',
      label: 'Actions',
      hideLabel: true,
      render: (p) => (
        <Button size="xs" variant="default" onClick={() => setEditing(p)} aria-label={`Edit charges for ${p.company_name}`}>
          Edit charges
        </Button>
      ),
    },
  ]
  const live = data?.companies.filter((c) => c.company_status === 'active' && c.billing_enabled) ?? []
  const custom = data?.companies.filter((c) => c.custom).length ?? 0
  return (
    <>
      {isError && <EmptyState title="Could not load billing" description="Refresh the page to try again." />}
      {isLoading && <TableSkeleton cols={6} />}
      {data && (
        <Stack gap="md">
          <SimpleGrid cols={{ base: 1, xs: 3 }} spacing="md">
            <StatCard label="Monthly subscriptions" value={<Money value={sum(live.map((c) => c.monthly))} />} hint="Across the companies billed" />
            <StatCard label="Companies billed" value={live.length} hint={`${custom} with their own charges`} />
            <StatCard label="Units billed" value={live.reduce((t, c) => t + c.units, 0)} hint="Active units, let or vacant" />
          </SimpleGrid>
          <SectionCard flush>
            {data.companies.length === 0 ? <EmptyState title="No companies yet" /> : <DataTable caption="Company charges" minWidth={900} rows={data.companies} rowKey={(p) => p.company_id} columns={columns} />}
          </SectionCard>
        </Stack>
      )}
      {editing && <PlanModal plan={editing} onClose={() => setEditing(null)} />}
    </>
  )
}

/** Billing -> Invoices: every invoice sent to a company. */
function InvoicesTab() {
  const { data, isLoading, isError } = useBilling()
  const [paying, setPaying] = useState<PlatformInvoice | null>(null)
  const [voiding, setVoiding] = useState<PlatformInvoice | null>(null)
  const [viewing, setViewing] = useState<PlatformInvoice | null>(null)
  const [receipt, setReceipt] = useState<PlatformInvoice | null>(null)
  const [email, setEmail] = useState<PlatformInvoice | null>(null)
  const columns: DataColumn<PlatformInvoice>[] = [
    { key: 'number', label: 'Invoice', render: (i) => <RowKey>{i.number}</RowKey> },
    { key: 'company', label: 'Company', render: (i) => i.company_name },
    { key: 'period', label: 'Month', render: (i) => formatMonth(i.period) },
    { key: 'units', label: 'Units', numeric: true, render: (i) => i.unit_count },
    { key: 'rate', label: 'Rate', numeric: true, render: (i) => <Money value={i.unit_rate} /> },
    { key: 'onboarding', label: 'Onboarding', numeric: true, render: (i) => (toCents(i.onboarding_fee) ? <Money value={i.onboarding_fee} /> : <Dash />) },
    { key: 'total', label: 'Total', numeric: true, render: (i) => <Money value={i.total} /> },
    { key: 'status', label: 'Status', render: (i) => <StatusBadge status={i.status} /> },
    { key: 'sent', label: 'Sent', numeric: true, render: (i) => formatDate(i.issued_on) },
    { key: 'due', label: 'Due', numeric: true, render: (i) => formatDate(i.due_on) },
    { key: 'paid', label: 'Paid', numeric: true, render: (i) => (i.paid_on ? formatDate(i.paid_on) : <Dash />) },
    { key: 'seen', label: 'Opened', render: (i) => (i.read ? 'Yes' : 'No') },
    {
      key: 'actions',
      label: 'Actions',
      hideLabel: true,
      render: (i) => (
        <Group gap="xs" wrap="nowrap" justify="flex-end">
          <Button size="xs" variant="default" onClick={() => setViewing(i)} aria-label={`View invoice ${i.number}`}>
            View invoice
          </Button>
          {i.status === 'paid' && (
            <Button size="xs" variant="default" onClick={() => setReceipt(i)} aria-label={`Receipt for ${i.number}`}>
              Receipt
            </Button>
          )}
          <Button size="xs" variant="default" onClick={() => setEmail(i)} aria-label={`View email for ${i.number}`}>
            View email
          </Button>
          {i.status === 'sent' && (
            <>
              <Button size="xs" variant="default" onClick={() => setPaying(i)} aria-label={`Mark ${i.number} paid`}>
                Mark paid
              </Button>
              <Button size="xs" variant="default" onClick={() => setVoiding(i)} aria-label={`Void ${i.number}`}>
                Void
              </Button>
            </>
          )}
        </Group>
      ),
    },
  ]
  const unpaid = data?.invoices.filter((i) => i.status === 'sent') ?? []
  const overdue = unpaid.filter((i) => data && i.due_on < data.as_at)
  const thisMonth = data?.invoices.filter((i) => i.status !== 'void' && i.period.slice(0, 7) === data.as_at.slice(0, 7)) ?? []
  const paidThisMonth = thisMonth.filter((i) => i.status === 'paid')
  return (
    <>
      {isError && <EmptyState title="Could not load invoices" description="Refresh the page to try again." />}
      {isLoading && <TableSkeleton cols={6} />}
      {data && (
        <Stack gap="md">
          <SimpleGrid cols={{ base: 1, xs: 3 }} spacing="md">
            <StatCard label="Unpaid" value={<Money value={sum(unpaid.map((i) => i.total))} />} tone={unpaid.length ? 'debit' : 'default'} hint={unpaid.length ? `${plural(unpaid.length, 'invoice')}, ${overdue.length} overdue` : 'Nothing outstanding'} />
            <StatCard label={`Invoiced for ${formatMonth(data.as_at)}`} value={<Money value={sum(thisMonth.map((i) => i.total))} />} hint={plural(thisMonth.length, 'invoice')} />
            <StatCard label={`Paid for ${formatMonth(data.as_at)}`} value={<Money value={sum(paidThisMonth.map((i) => i.total))} />} hint={`${paidThisMonth.length} of ${plural(thisMonth.length, 'invoice')}`} />
          </SimpleGrid>
          <SectionCard flush>
            {data.invoices.length === 0 ? (
              <EmptyState title="No invoices yet" description="They are sent on each company's invoice day." />
            ) : (
              <DataTable caption="Platform invoices" minWidth={1280} rows={data.invoices} rowKey={(i) => i.id} columns={columns} />
            )}
          </SectionCard>
        </Stack>
      )}
      {paying && <PayModal invoice={paying} onClose={() => setPaying(null)} />}
      {voiding && <VoidModal invoice={voiding} onClose={() => setVoiding(null)} />}
      {email && (
        <InvoiceEmailModal
          invoice={email}
          onClose={() => setEmail(null)}
          onViewInvoice={() => {
            setViewing(email)
            setEmail(null)
          }}
        />
      )}
      {receipt && <PdfPreviewModal opened onClose={() => setReceipt(null)} title={`Receipt for ${receipt.number}`} path={`/platform/billing/invoices/${receipt.id}/receipt`} filename={`Receipt-${receipt.number}.pdf`} />}
      {viewing && <PdfPreviewModal opened onClose={() => setViewing(null)} title={`Invoice ${viewing.number}`} path={`/platform/billing/invoices/${viewing.id}/pdf`} filename={`Invoice-${viewing.number}.pdf`} />}
    </>
  )
}

const TABS = ['charges', 'invoices'] as const

/** Platform -> Billing: what each company is charged (Charges) and the invoices sent (Invoices). */
export function PlatformBillingPage() {
  const refresh = useRefresh()
  const [params, setParams] = useSearchParams()
  const tab = TABS.find((t) => t === params.get('tab')) ?? 'charges'
  const run = useMutation({
    mutationFn: () => api<{ raised: number }>('/platform/billing/run', { method: 'POST' }),
    onSuccess: ({ raised }) => {
      refresh()
      notifyOk(raised ? `${plural(raised, 'invoice')} sent` : 'No invoices are due today')
    },
    onError: notifyError,
  })
  return (
    <div className="tenms-dense">
      <PageHeader
        title="Billing"
        description="What each company pays for TenMS. Invoices go out by email, with the PDF attached, on each company's invoice day."
        actions={
          <Button leftSection={<IconFileInvoice size={16} stroke={1.75} aria-hidden />} loading={run.isPending} onClick={() => confirmAction({ title: 'Send the invoices that are due?', message: 'Every active company whose invoice day has come this month, and that has no invoice yet, gets one by email and in its inbox.', confirm: 'Send invoices', onConfirm: () => run.mutate() })}>
            Send due invoices
          </Button>
        }
      />
      <Tabs value={tab} onChange={(v) => v && setParams(v === 'charges' ? {} : { tab: v }, { replace: true })} keepMounted={false}>
        <Tabs.List mb="md">
          <Tabs.Tab value="charges" leftSection={<IconReceipt2 size={15} stroke={1.75} aria-hidden />}>
            Charges
          </Tabs.Tab>
          <Tabs.Tab value="invoices" leftSection={<IconFileInvoice size={15} stroke={1.75} aria-hidden />}>
            Invoices
          </Tabs.Tab>
        </Tabs.List>
        <Tabs.Panel value="charges">
          <ChargesTab />
        </Tabs.Panel>
        <Tabs.Panel value="invoices">
          <InvoicesTab />
        </Tabs.Panel>
      </Tabs>
    </div>
  )
}
