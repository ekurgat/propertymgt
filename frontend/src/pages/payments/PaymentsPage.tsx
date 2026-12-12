import { Alert, Anchor, Button, Group, Select, Stack, Tabs, Text, TextInput } from '@mantine/core'
import { useDebouncedValue } from '@mantine/hooks'
import { IconCash, IconInbox, IconSearch, IconUpload } from '@tabler/icons-react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useEffect, useState, type ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../../api/client'
import type { PaymentRow, PaymentStatus } from '../../api/types'
import { formatDate } from '../../dates'
import { Dash, DataTable, EmptyState, Money, PageHeader, RowKey, SectionCard, StatusBadge, SuggestedMatch, TableSkeleton, type DataColumn } from '../../ui'
import { AssignModal, RecordPaymentModal, ReverseModal, UploadStatementModal } from './PaymentModals'
import { SOURCE_LABELS, methodLabel } from './payments'
import { usePermissions } from '../../auth/permissions'

const STATUS_OPTIONS: { value: PaymentStatus; label: string }[] = [
  { value: 'matched', label: 'Matched' },
  { value: 'unmatched', label: 'Unmatched' },
  { value: 'reversed', label: 'Reversed' },
]

const reference = (p: PaymentRow) => <RowKey>{p.reference ?? methodLabel(p.method)}</RowKey>

function TenantCell({ p }: { p: PaymentRow }) {
  if (p.tenant_id === null) return <span>{p.payer_name ?? <Dash />}</span>
  return (
    <Anchor component={Link} to={`/tenants/${p.tenant_id}`} inherit>
      {p.tenant_name}
    </Anchor>
  )
}

/** The tenant's account; for a payment not yet assigned, what the payer typed. */
function AccountCell({ p }: { p: PaymentRow }) {
  if (p.tenant_id !== null) return <>{p.account_number ?? <Dash />}</>
  return p.account_ref ? (
    <Text span c="dimmed" inherit>
      Typed {p.account_ref}
    </Text>
  ) : (
    <Dash />
  )
}

export function InvoiceLink({ p }: { p: PaymentRow }) {
  return p.invoice_id ? (
    <Anchor component={Link} to={`/invoices/${p.invoice_id}`} inherit>
      {p.invoice_number ?? 'Invoice'}
    </Anchor>
  ) : (
    <Dash />
  )
}

function usePayments(status: PaymentStatus | null, q: string) {
  return useQuery({
    queryKey: ['payments', { status, q }],
    queryFn: () => {
      const params = new URLSearchParams()
      if (status) params.set('status', status)
      if (q) params.set('q', q)
      const qs = params.toString()
      return api<PaymentRow[]>(`/payments${qs ? `?${qs}` : ''}`)
    },
    placeholderData: keepPreviousData,
  })
}

function SearchBar({ q, setQ, children }: { q: string; setQ: (v: string) => void; children?: ReactNode }) {
  return (
    <Group className="tenms-section-head" gap="sm" wrap="wrap" px="md" py="sm" role="search">
      <TextInput
        aria-label="Search payments"
        placeholder="Reference, payer, tenant, account or unit"
        leftSection={<IconSearch size={16} stroke={1.75} />}
        value={q}
        onChange={(e) => setQ(e.currentTarget.value)}
        style={{ flex: '1 1 220px', maxWidth: 380 }}
      />
      {children}
    </Group>
  )
}

function AllPayments({ onReverse }: { onReverse: (p: PaymentRow) => void }) {
  const { can } = usePermissions()
  const [q, setQ] = useState('')
  const [status, setStatus] = useState<string | null>(null)
  const [debounced] = useDebouncedValue(q.trim(), 250)
  const { data, isLoading, isError, isPlaceholderData } = usePayments(status as PaymentStatus | null, debounced)
  const filtered = Boolean(debounced || status)
  const columns: DataColumn<PaymentRow>[] = [
    { key: 'reference', label: 'Reference', render: reference },
    { key: 'date', label: 'Paid', render: (p) => formatDate(p.paid_at) },
    { key: 'tenant', label: 'Tenant', render: (p) => <TenantCell p={p} /> },
    { key: 'account', label: 'Account', render: (p) => <AccountCell p={p} /> },
    { key: 'unit', label: 'Unit', render: (p) => (p.tenant_id !== null && p.unit_label ? p.unit_label : <Dash />) },
    { key: 'invoice', label: 'Invoice', hideOnMobile: true, render: (p) => <InvoiceLink p={p} /> },
    { key: 'method', label: 'Method', hideOnMobile: true, render: (p) => `${methodLabel(p.method)} · ${SOURCE_LABELS[p.source] ?? p.source}` },
    {
      key: 'status',
      label: 'Status',
      render: (p) => (
        <Stack gap={2} align="flex-start">
          <StatusBadge status={p.status} />
          {p.reversal_reason && (
            <Text size="xs" c="dimmed">
              {p.reversal_reason}
            </Text>
          )}
        </Stack>
      ),
    },
    { key: 'amount', label: 'Amount', numeric: true, render: (p) => <Money value={p.amount} /> },
    {
      key: 'actions',
      label: 'Actions',
      hideLabel: true,
      render: (p) =>
        p.status === 'matched' && can('payments.reverse') ? (
          <Button size="xs" variant="subtle" color="gray" c="dimmed" onClick={() => onReverse(p)} aria-label={`Reverse ${p.reference ?? 'payment'}`}>
            Reverse
          </Button>
        ) : null,
    },
  ]
  return (
    <SectionCard flush>
      <SearchBar q={q} setQ={setQ}>
        <Select aria-label="Status" placeholder="Any status" data={STATUS_OPTIONS} value={status} onChange={setStatus} clearable w={160} />
      </SearchBar>
      {isLoading && <TableSkeleton cols={7} />}
      {isError && (
        <Alert color="red" variant="light" m="md">
          Could not load payments.
        </Alert>
      )}
      {data && data.length === 0 && !filtered && (
        <EmptyState
          icon={<IconCash size={20} stroke={1.75} />}
          title="No payments yet"
          description="Record a payment by hand, or upload an M-Pesa statement to import a month of payments at once."
        />
      )}
      {data && data.length === 0 && filtered && <EmptyState title="No payments match" description="Try a different search, or clear the status filter." />}
      {data && data.length > 0 && (
        <div style={{ opacity: isPlaceholderData ? 0.6 : 1, transition: 'opacity 150ms ease-out' }}>
          <DataTable
            caption="Payments"
            minWidth={960}
            rows={data}
            rowKey={(p) => p.id}
            columns={columns}
            rowTint={(p) => (p.status === 'unmatched' ? 'orange' : undefined)}
          />
        </div>
      )}
    </SectionCard>
  )
}

function SuspenseTab({ onAssign }: { onAssign: (p: PaymentRow) => void }) {
  const { can } = usePermissions()
  const [q, setQ] = useState('')
  const [debounced] = useDebouncedValue(q.trim(), 250)
  const { data, isLoading, isError, isPlaceholderData } = usePayments('unmatched', debounced)
  const columns: DataColumn<PaymentRow>[] = [
    { key: 'reference', label: 'Reference', render: reference },
    { key: 'date', label: 'Paid', render: (p) => formatDate(p.paid_at) },
    { key: 'payer', label: 'Payer', render: (p) => p.payer_name ?? <Dash /> },
    { key: 'phone', label: 'Phone', render: (p) => p.payer_phone ?? <Dash /> },
    {
      key: 'account',
      label: 'Account typed',
      render: (p) => (
        <Stack gap={4} align="flex-start">
          <span>{p.account_ref ?? <Dash />}</span>
          {p.suggested_match && <SuggestedMatch match={p.suggested_match} />}
        </Stack>
      ),
    },
    { key: 'amount', label: 'Amount', numeric: true, render: (p) => <Money value={p.amount} /> },
    {
      key: 'actions',
      label: 'Actions',
      hideLabel: true,
      render: (p) =>
        can('payments.record') && (
        <Button size="xs" variant="default" onClick={() => onAssign(p)} aria-label={`Assign ${p.reference ?? 'payment'}`}>
          Assign
        </Button>
      ),
    },
  ]
  return (
    <SectionCard flush>
      <SearchBar q={q} setQ={setQ} />
      {isLoading && <TableSkeleton cols={6} />}
      {isError && (
        <Alert color="red" variant="light" m="md">
          Could not load suspense payments.
        </Alert>
      )}
      {data && data.length === 0 && (
        <EmptyState
          icon={<IconInbox size={20} stroke={1.75} />}
          title={debounced ? 'No suspense payments match' : 'Suspense is clear'}
          description={debounced ? 'Try a different search.' : 'Statement payments whose account number matched no tenant wait here until you assign them.'}
        />
      )}
      {data && data.length > 0 && (
        <div style={{ opacity: isPlaceholderData ? 0.6 : 1, transition: 'opacity 150ms ease-out' }}>
          <DataTable caption="Suspense payments" minWidth={760} rows={data} rowKey={(p) => p.id} columns={columns} />
        </div>
      )}
    </SectionCard>
  )
}

type Dialog = { kind: 'record' } | { kind: 'upload' } | { kind: 'assign'; payment: PaymentRow } | { kind: 'reverse'; payment: PaymentRow } | null

export function PaymentsPage() {
  const { can } = usePermissions()
  const [params, setParams] = useSearchParams()
  const tab = params.get('tab') === 'suspense' ? 'suspense' : 'all'
  // ?record=1 (the dashboard's "Record payment") opens the record dialog on arrival.
  const [dialog, setDialog] = useState<Dialog>(() => (params.get('record') === '1' ? { kind: 'record' } : null))
  const close = () => setDialog(null)
  useEffect(() => {
    if (params.get('record') === null) return
    const next = new URLSearchParams(params)
    next.delete('record')
    setParams(next, { replace: true })
  }, [params, setParams])
  const suspenseCount = useQuery({ queryKey: ['payments', { status: 'unmatched', q: '' }], queryFn: () => api<PaymentRow[]>('/payments?status=unmatched') }).data?.length

  return (
    <>
      <PageHeader
        title="Payments"
        actions={
          can('payments.record') && (
          <>
            <Button variant="default" leftSection={<IconUpload size={16} stroke={2} />} onClick={() => setDialog({ kind: 'upload' })}>
              Upload statement
            </Button>
            <Button leftSection={<IconCash size={16} stroke={2} />} onClick={() => setDialog({ kind: 'record' })}>
              Record payment
            </Button>
          </>
          )
        }
      />
      <Tabs value={tab} onChange={(v) => setParams(v === 'suspense' ? { tab: 'suspense' } : {}, { replace: true })} keepMounted={false}>
        <Tabs.List mb="sm">
          <Tabs.Tab value="all">All payments</Tabs.Tab>
          <Tabs.Tab value="suspense">
            Suspense
            {suspenseCount ? (
              <Text span c="dimmed" inherit style={{ fontVariantNumeric: 'tabular-nums' }}>
                {' '}
                ({suspenseCount})
              </Text>
            ) : null}
          </Tabs.Tab>
        </Tabs.List>
        <Tabs.Panel value="all">
          <AllPayments onReverse={(payment) => setDialog({ kind: 'reverse', payment })} />
        </Tabs.Panel>
        <Tabs.Panel value="suspense">
          <SuspenseTab onAssign={(payment) => setDialog({ kind: 'assign', payment })} />
        </Tabs.Panel>
      </Tabs>
      {dialog?.kind === 'record' && <RecordPaymentModal onClose={close} />}
      {dialog?.kind === 'upload' && <UploadStatementModal onClose={close} />}
      {dialog?.kind === 'assign' && <AssignModal payment={dialog.payment} onClose={close} />}
      {dialog?.kind === 'reverse' && <ReverseModal payment={dialog.payment} onClose={close} />}
    </>
  )
}
